"""ModelRouter: which model JARVIS uses, whether Ollama is up, and a queue so only a limited
number of generations run at once (a 7B model on an 8 GB GPU handles one at a time well).

Every generation goes through `chat()`, which waits its turn, reports THINKING to presence
while it runs, and never invents output when the model is unavailable (it raises instead).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any

from jarvis.core.actors import Actor
from jarvis.core.approvals import NotAllowed
from jarvis.core.event_bus import Event, EventBus
from jarvis.core.prefs import Prefs
from jarvis.core.presence import Presence, PresenceState
from jarvis.models.cloud import Cloud, is_cloud
from jarvis.models.ollama import (
    ChatChunk,
    ModelInfo,
    OllamaClient,
    OllamaError,
    OllamaUnavailable,
    PullProgress,
)
from jarvis.security.audit import AuditLog

log = logging.getLogger(__name__)
PREF_MODEL = "model.active"
PREF_FUN = "model.fun"
KEEP_ALIVE = "30m"  # keep the brain loaded between messages (default 5 min caused reloads)


@dataclass(frozen=True)
class ModelStatus:
    online: bool
    model: str
    installed: bool
    version: str = ""
    error: str = ""

    @property
    def ready(self) -> bool:
        return self.online and self.installed


@dataclass(frozen=True, kw_only=True)
class ModelStatusChanged(Event):
    status: ModelStatus


@dataclass(frozen=True)
class TestResult:
    model: str
    reply: str
    first_token_s: float
    total_s: float
    tokens_per_s: float | None


class ModelRouter:
    def __init__(self, client: OllamaClient, bus: EventBus, prefs: Prefs, audit: AuditLog,
                 default_model: str, presence: Presence | None = None,
                 max_concurrent: int = 1, health_interval: float = 15.0) -> None:
        self.keep_alive = KEEP_ALIVE  # shortened in game mode
        self.client, self.bus, self.prefs, self.audit = client, bus, prefs, audit
        self.presence = presence
        self.model = default_model
        self.fun_model: str | None = None  # optional second brain for Unfiltered/Funny chat
        self.models: list[ModelInfo] = []
        self.status = ModelStatus(False, default_model, False, error="not checked yet")
        self._slots = asyncio.Semaphore(max_concurrent)
        self.waiting = 0
        self.running = 0
        self._health_interval = health_interval
        self._task: asyncio.Task[None] | None = None
        self.cloud: Cloud | None = None  # set by services: cloud brains (own API keys)
        self._thinks: dict[str, bool] = {}  # model -> can it think first (Ollama's word)
        # starts the user's installed Ollama when it's down and they talk to him (set by
        # services; never stops it). At most once a minute.
        self.starter: Callable[[], bool] | None = None
        self._started_at = -1e9
        self.start_wait_s = 20.0
        self.wake_task: asyncio.Task[bool] | None = None

    async def load(self) -> None:
        self.model = str(await self.prefs.get(PREF_MODEL, self.model))
        fun = await self.prefs.get(PREF_FUN, None)
        self.fun_model = str(fun) if fun else None
        await self.refresh()

    async def wake(self) -> bool:
        """Ollama is down: start the installed one and wait for it (up to start_wait_s)."""
        now = time.monotonic()
        if self.starter is None or now - self._started_at < 60:
            return self.status.online
        self._started_at = now
        try:
            if not await asyncio.to_thread(self.starter):
                return False
        except OSError:
            log.exception("couldn't start Ollama")
            return False
        log.info("Ollama was down: started it")
        end = now + self.start_wait_s
        while time.monotonic() < end:
            await asyncio.sleep(1.0)
            if (await self.refresh()).online:
                return True
        return False

    async def refresh(self) -> ModelStatus:
        try:
            version = await self.client.version()
            self.models = await self.client.list_models()
            names = {m.name for m in self.models}
            status = ModelStatus(True, self.model, self.model in names, version,
                                 "" if self.model in names else
                                 f"model {self.model} is not installed in Ollama")
        except OllamaUnavailable:
            status = ModelStatus(False, self.model, False, error="Ollama is not running")
        except OllamaError as e:
            status = ModelStatus(False, self.model, False, error=str(e)[:200])
        if is_cloud(self.model):  # a cloud brain doesn't need Ollama, only its key
            ok = self.installed(self.model)
            status = ModelStatus(ok, self.model, ok, "cloud",
                                 "" if ok else "add your API key in Settings > Cloud brains")
        if status != self.status:
            self.status = status
            await self.bus.publish(ModelStatusChanged(status=status))
        return status

    async def set_model(self, actor: Actor, name: str) -> ModelStatus:
        """Switch the active model. Only models Ollama actually has can be chosen."""
        await self.refresh()
        if not self.installed(name):
            raise ValueError(f"{name!r} is not an installed model (or its cloud key is missing)")
        old, self.model = self.model, name
        await self.prefs.set(PREF_MODEL, name)
        await self.audit.record(actor, "model.switch", "ok", {"from": old, "to": name})
        return await self.refresh()

    async def set_fun_model(self, actor: Actor, name: str | None) -> None:
        """Choose (or clear, with None) the second brain used for Unfiltered/Funny chat."""
        if name is not None:
            await self.refresh()
            if not self.installed(name):
                raise ValueError(f"{name!r} is not an installed model (or its cloud key is "
                                 "missing)")
        old, self.fun_model = self.fun_model, name
        await self.prefs.set(PREF_FUN, name)
        await self.audit.record(actor, "model.set_fun", "ok", {"from": old, "to": name})

    async def pull(self, actor: Actor, name: str) -> AsyncIterator[PullProgress]:
        """Download a model. Only the user can start a download (big files, disk space)."""
        if not actor.is_user:
            await self.audit.record(actor, "model.pull", "denied",
                                    {"model": name, "reason": "only the user downloads models"})
            raise NotAllowed("only the user can download models")
        await self.audit.record(actor, "model.pull", "pending", {"model": name})
        outcome = "stopped"
        try:
            async for p in self.client.pull_stream(name):
                yield p
            outcome = "ok"
        except OllamaError:
            outcome = "error"
            raise
        finally:
            await self.audit.record(actor, "model.pull", outcome, {"model": name})
            await self.refresh()

    async def can_think(self, model: str) -> bool:
        """Whether this model can think before answering. A model that can't refuses the
        switch (HTTP 400), so it isn't sent: one wasted request less on every message. Unknown
        (an older Ollama, or it can't be asked): True, and the chat finds out itself."""
        if is_cloud(model):
            return True
        if model not in self._thinks:
            try:
                caps = await self.client.capabilities(model)
            except OllamaError:
                return True
            self._thinks[model] = "thinking" in caps if caps else True
        return self._thinks[model]

    def installed(self, name: str) -> bool:
        if is_cloud(name):
            return self.cloud is not None and self.cloud.available(name)
        return name in {m.name for m in self.models}

    async def chat(self, messages: list[dict[str, Any]], *,
                   tools: list[dict[str, Any]] | None = None,
                   options: dict[str, Any] | None = None,
                   source: str = "chat", model: str | None = None,
                   think: bool | None = False,
                   ) -> AsyncIterator[ChatChunk]:
        """Stream a reply (from `model`, default the main model), waiting for a free slot."""
        use = model or self.model
        if is_cloud(use):
            async for chunk in self._cloud_chat(use, messages, tools, source, think):
                yield chunk
            return
        if not self.status.online or not self.installed(use):
            await self.refresh()
            if not self.status.online:
                await self.wake()
            if not self.status.online:
                raise OllamaUnavailable(self.status.error or "Ollama is not running")
            if not self.installed(use):
                raise OllamaError(f"model {use} is not installed in Ollama")
        self.waiting += 1
        try:
            await self._slots.acquire()
        finally:
            self.waiting -= 1
        self.running += 1
        try:
            if self.presence is not None:
                await self.presence.report(f"model:{source}", PresenceState.THINKING,
                                           f"thinking with {use}")
            async for chunk in self.client.chat_stream(use, messages, tools=tools,
                                                       options=options, think=think,
                                                       keep_alive=self.keep_alive):
                yield chunk
        except OllamaUnavailable:
            await self.refresh()
            raise
        finally:
            self.running -= 1
            self._slots.release()
            if self.presence is not None:
                await self.presence.report(f"model:{source}", None)

    async def _cloud_chat(self, use: str, messages: list[dict[str, Any]],
                          tools: list[dict[str, Any]] | None, source: str,
                          think: bool | None) -> AsyncIterator[ChatChunk]:
        """A cloud brain: no GPU queue; the chat goes to the company the user picked."""
        if self.cloud is None:
            raise OllamaError("cloud brains aren't available")
        self.running += 1
        try:
            if self.presence is not None:
                await self.presence.report(f"model:{source}", PresenceState.THINKING,
                                           f"thinking with {use}")
            async for chunk in self.cloud.chat(use, messages, tools, think):
                yield chunk
        finally:
            self.running -= 1
            if self.presence is not None:
                await self.presence.report(f"model:{source}", None)

    async def warm(self, model: str | None = None, num_ctx: int | None = None) -> bool:
        """Preloads a brain (only one fits in 8 GB of VRAM; loading takes 5-20 s)."""
        use = model or self.model
        if is_cloud(use) or not self.status.online or not self.installed(use):
            return False
        try:
            await self.client.load(use, self.keep_alive, num_ctx)
            return True
        except OllamaError as e:
            log.warning("could not preload %s: %s", use, e)
            return False

    async def unload(self, only: set[str] | None = None) -> None:
        """Frees the GPU now (game mode, closing): loaded models get keep_alive 0. only: just
        these models (JARVIS's own), so other apps' models in Ollama stay loaded."""
        try:
            for m in await self.client.loaded():
                if only is None or m.name in only:
                    await self.client.load(m.name, "0")
        except OllamaError as e:
            log.info("unload skipped: %s", e)

    async def test(self, prompt: str = "Reply with exactly: JARVIS online.") -> TestResult:
        start = time.perf_counter()
        first: float | None = None
        parts: list[str] = []
        tps: float | None = None
        async for c in self.chat([{"role": "user", "content": prompt}], source="test",
                                 options={"num_predict": 32}):
            if c.content and first is None:
                first = time.perf_counter() - start
            parts.append(c.content)
            if c.done:
                tps = c.tokens_per_second
        total = time.perf_counter() - start
        return TestResult(self.model, "".join(parts).strip(), first or total, total, tps)

    async def _health(self) -> None:
        while True:
            await asyncio.sleep(self._health_interval)
            try:
                await self.refresh()
            except Exception:
                log.exception("model health check failed")

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.get_running_loop().create_task(self._health())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        await self.client.close()

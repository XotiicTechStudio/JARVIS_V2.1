"""Async client for the local Ollama HTTP API (https://github.com/ollama/ollama/blob/main/docs/api.md).

Only talks to the URL from settings (validated: http(s), no credentials). Ollama keeps no chat
state: callers send the whole message history each time.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx

log = logging.getLogger(__name__)


class OllamaError(Exception):
    """Ollama answered with an error (bad model name, model failed to load, ...)."""


class OllamaUnavailable(OllamaError):
    """Ollama is not running or not reachable."""


@dataclass(frozen=True)
class ModelInfo:
    name: str
    size: int
    family: str = ""
    parameters: str = ""
    quantization: str = ""


@dataclass(frozen=True)
class LoadedModel:
    name: str
    size: int
    size_vram: int


MODEL_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-/]{0,100}(:[A-Za-z0-9_.\-]{1,60})?$")


@dataclass(frozen=True)
class PullProgress:
    status: str
    completed: int = 0
    total: int = 0

    @property
    def fraction(self) -> float | None:
        return self.completed / self.total if self.total else None


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ChatChunk:
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    done: bool = False
    done_reason: str = ""
    prompt_tokens: int = 0
    eval_tokens: int = 0
    eval_seconds: float = 0.0
    load_seconds: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def tokens_per_second(self) -> float | None:
        return self.eval_tokens / self.eval_seconds if self.eval_seconds > 0 else None


def _tool_calls(message: dict[str, Any]) -> tuple[ToolCall, ...]:
    out = []
    for tc in message.get("tool_calls") or []:
        fn = tc.get("function") or {}
        args = fn.get("arguments") or {}
        if isinstance(args, str):  # some models return a JSON string
            try:
                args = json.loads(args)
            except ValueError:
                args = {"_raw": args}
        if fn.get("name"):
            out.append(ToolCall(str(fn["name"]), args if isinstance(args, dict) else {}))
    return tuple(out)


def parse_chunk(data: dict[str, Any]) -> ChatChunk:
    if "error" in data:
        raise OllamaError(str(data["error"]))
    msg = data.get("message") or {}
    return ChatChunk(
        content=str(msg.get("content") or ""),
        tool_calls=_tool_calls(msg),
        done=bool(data.get("done")),
        done_reason=str(data.get("done_reason") or ""),
        prompt_tokens=int(data.get("prompt_eval_count") or 0),
        eval_tokens=int(data.get("eval_count") or 0),
        eval_seconds=(data.get("eval_duration") or 0) / 1e9,
        load_seconds=(data.get("load_duration") or 0) / 1e9,
    )


class OllamaClient:
    def __init__(self, base_url: str, timeout: float = 300.0,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self._http = httpx.AsyncClient(
            base_url=self.base_url, transport=transport,
            timeout=httpx.Timeout(timeout, connect=3.0),
        )

    async def _get(self, path: str) -> dict[str, Any]:
        try:
            r = await self._http.get(path)
        except httpx.TransportError as e:
            raise OllamaUnavailable(f"Ollama not reachable at {self.base_url}") from e
        return self._json(r)

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            r = await self._http.post(path, json=body)
        except httpx.TransportError as e:
            raise OllamaUnavailable(f"Ollama not reachable at {self.base_url}") from e
        return self._json(r)

    @staticmethod
    def _json(r: httpx.Response) -> dict[str, Any]:
        try:
            data = r.json()
        except ValueError as e:
            raise OllamaError(f"bad response from Ollama (HTTP {r.status_code})") from e
        if r.status_code >= 400 or (isinstance(data, dict) and "error" in data):
            raise OllamaError(str(data.get("error") if isinstance(data, dict) else data))
        return data if isinstance(data, dict) else {}

    async def capabilities(self, model: str) -> list[str]:
        """What a model can do, as Ollama reports it ("completion", "tools", "thinking" ...);
        empty when this Ollama doesn't say."""
        caps = (await self._post("/api/show", {"model": model})).get("capabilities")
        return [str(c) for c in caps] if isinstance(caps, list) else []

    async def version(self) -> str:
        return str((await self._get("/api/version")).get("version", ""))

    async def list_models(self) -> list[ModelInfo]:
        out = []
        for m in (await self._get("/api/tags")).get("models", []):
            d = m.get("details") or {}
            out.append(ModelInfo(str(m.get("name")), int(m.get("size") or 0),
                                 str(d.get("family") or ""), str(d.get("parameter_size") or ""),
                                 str(d.get("quantization_level") or "")))
        return sorted(out, key=lambda m: m.name)

    async def loaded(self) -> list[LoadedModel]:
        return [LoadedModel(str(m.get("name")), int(m.get("size") or 0),
                            int(m.get("size_vram") or 0))
                for m in (await self._get("/api/ps")).get("models", [])]

    async def chat_stream(
        self, model: str, messages: list[dict[str, Any]], *,
        tools: list[dict[str, Any]] | None = None, options: dict[str, Any] | None = None,
        keep_alive: str | None = None, think: bool | None = False,
    ) -> AsyncIterator[ChatChunk]:
        body: dict[str, Any] = {"model": model, "messages": messages, "stream": True}
        if think is not None:  # thinking models (qwen3...) otherwise reason silently for seconds
            body["think"] = think
        if tools:
            body["tools"] = tools
        if options:
            body["options"] = options
        if keep_alive is not None:
            body["keep_alive"] = keep_alive
        try:
            async with self._http.stream("POST", "/api/chat", json=body) as r:
                if r.status_code >= 400:
                    raw = await r.aread()
                    try:
                        msg = json.loads(raw).get("error", raw.decode(errors="replace"))
                    except ValueError:
                        msg = raw.decode(errors="replace")
                    raise OllamaError(str(msg)[:500])
                async for line in r.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except ValueError:
                        log.warning("skipping bad stream line from Ollama")
                        continue
                    yield parse_chunk(data)
        except httpx.TransportError as e:
            raise OllamaUnavailable(f"Ollama not reachable at {self.base_url}") from e

    async def load(self, model: str, keep_alive: str = "30m", num_ctx: int | None = None) -> None:
        """Loads a model into memory now (no reply), so the next answer starts at once. Use the
        same num_ctx as the chats will, or Ollama reloads the model on the first message."""
        body: dict[str, Any] = {"model": model, "keep_alive": keep_alive}
        if num_ctx:
            body["options"] = {"num_ctx": num_ctx}
        try:
            r = await self._http.post("/api/generate", json=body)
        except httpx.TransportError as e:
            raise OllamaUnavailable(f"Ollama not reachable at {self.base_url}") from e
        if r.status_code >= 400:
            raise OllamaError(r.text[:300])

    async def pull_stream(self, name: str) -> AsyncIterator[PullProgress]:
        """Download a model, yielding progress. The caller must have the user's OK first."""
        if not MODEL_NAME.match(name):
            raise ValueError(f"bad model name {name!r}")
        try:
            async with self._http.stream("POST", "/api/pull",
                                         json={"model": name, "stream": True},
                                         timeout=httpx.Timeout(None, connect=3.0)) as r:
                async for line in r.aiter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    if "error" in data:
                        raise OllamaError(str(data["error"])[:300])
                    yield PullProgress(str(data.get("status", "")),
                                       int(data.get("completed") or 0),
                                       int(data.get("total") or 0))
        except httpx.TransportError as e:
            raise OllamaUnavailable(f"Ollama not reachable at {self.base_url}") from e

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        data = await self._post("/api/embed", {"model": model, "input": texts})
        return [list(map(float, v)) for v in data.get("embeddings", [])]

    async def close(self) -> None:
        await self._http.aclose()

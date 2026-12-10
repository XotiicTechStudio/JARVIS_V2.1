"""The native app's link to the JARVIS engine.

The engine (services, voice, Discord bot, brain) runs on its own asyncio thread, exactly as the
Windows app and the web command center use it: JSON requests in, JSON replies and events out.
Replies and events come back to the Qt thread as signals, so pages never touch the engine's
objects directly. Every request goes through the engine's normal checks and approvals.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import json
import logging
import threading
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Signal

log = logging.getLogger(__name__)

Done = Callable[[Any, str | None], None]  # (result, error message or None)


class _Out:
    """The engine writes events here (from its thread): forwarded as Qt signals."""

    def __init__(self, bridge: EngineBridge) -> None:
        self.bridge = bridge

    def write(self, text: str) -> int:
        for line in text.splitlines():
            if line.strip():
                self.bridge._line.emit(line)
        return len(text)

    def flush(self) -> None:
        return None


class EngineBridge(QObject):
    got = Signal(str, object)        # an engine event: (name, data) on the Qt thread
    ready = Signal()                 # the engine finished booting
    failed = Signal(str)             # the engine couldn't start
    _line = Signal(str)              # internal: one JSON line from the engine thread

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.engine: Any = None
        self._ids = itertools.count(1)
        self._waiting: dict[int, Done] = {}
        self._thread: threading.Thread | None = None
        self._stop: asyncio.Event | None = None
        self._line.connect(self._on_line)

    # --- lifecycle --------------------------------------------------------------------------
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="jarvis-engine", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        async def main() -> None:
            from jarvis.engine import start_engine, stop_engine

            self.loop = asyncio.get_running_loop()
            self._stop = asyncio.Event()
            try:
                self.engine = await start_engine(_Out(self))  # type: ignore[arg-type]
            except Exception as exc:  # shown by the app
                log.exception("engine failed to start")
                self._line.emit(json.dumps({"event": "_failed", "data": str(exc)}))
                return
            self._line.emit(json.dumps({"event": "_ready", "data": None}))
            await self._stop.wait()
            with contextlib.suppress(Exception):
                await stop_engine(self.engine)

        asyncio.run(main())

    def stop(self, timeout: float = 20.0) -> None:
        if self.loop is not None and self._stop is not None:
            self.loop.call_soon_threadsafe(self._stop.set)
        if self._thread is not None:
            self._thread.join(timeout)

    # --- requests ---------------------------------------------------------------------------
    def call(self, method: str, params: dict[str, Any] | None = None,
             done: Done | None = None) -> int:
        """Sends one request; `done(result, error)` runs on the Qt thread with the reply.
        Returns the request id (streamed events like chat.chunk carry it as "request")."""
        if self.engine is None or self.loop is None:
            if done is not None:
                done(None, "JARVIS is still starting")
            return 0
        rid = next(self._ids)
        if done is not None:
            self._waiting[rid] = done
        line = json.dumps({"id": rid, "method": method, "params": params or {}})

        def reply(text: str) -> None:  # from the engine thread
            self._line.emit(text)

        asyncio.run_coroutine_threadsafe(self.engine.handle_line(line, reply), self.loop)
        return rid

    def _on_line(self, line: str) -> None:
        try:
            msg = json.loads(line)
        except ValueError:
            return
        if "event" in msg:
            name, data = msg["event"], msg.get("data")
            if name == "_ready":
                self.ready.emit()
            elif name == "_failed":
                self.failed.emit(str(data))
            else:
                self.got.emit(name, data)
            return
        done = self._waiting.pop(msg.get("id", -1), None)
        if done is None:
            return
        err = msg.get("error")
        done(msg.get("result"), (err or {}).get("message", "failed") if err else None)

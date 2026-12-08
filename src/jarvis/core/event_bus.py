"""In-process async publish/subscribe. Services emit events; the UI and other services listen.

Subscribing to a base class receives its subclasses too (subscribe to `Event` for everything).
A failing handler is logged and never stops the other handlers.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, TypeVar

from jarvis.core.clock import utcnow

log = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class Event:
    ts: datetime = field(default_factory=utcnow)


E = TypeVar("E", bound=Event)
Handler = Callable[[Any], Awaitable[None] | None]


class EventBus:
    def __init__(self) -> None:
        self._subs: dict[type[Event], list[Handler]] = defaultdict(list)
        self._tasks: set[asyncio.Task[None]] = set()

    def subscribe(
        self, event_type: type[E], handler: Callable[[E], Awaitable[None] | None]
    ) -> Callable[[], None]:
        self._subs[event_type].append(handler)

        def unsubscribe() -> None:
            handlers = self._subs.get(event_type, [])
            if handler in handlers:
                handlers.remove(handler)

        return unsubscribe

    def _handlers_for(self, event: Event) -> list[Handler]:
        out: list[Handler] = []
        for cls in type(event).__mro__:
            out.extend(self._subs.get(cls, ()))  # type: ignore[arg-type]
        return out

    async def publish(self, event: Event) -> None:
        for handler in self._handlers_for(event):
            try:
                result = handler(event)
                if inspect.isawaitable(result):
                    await result
            except Exception:
                log.exception("event handler %r failed for %s", handler, type(event).__name__)

    def publish_nowait(self, event: Event) -> None:
        """Fire and forget from inside the running loop."""
        task = asyncio.get_running_loop().create_task(self.publish(event))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def publish_threadsafe(self, event: Event, loop: asyncio.AbstractEventLoop) -> None:
        """Publish from a worker thread onto the app's loop."""
        asyncio.run_coroutine_threadsafe(self.publish(event), loop)

"""Run a coroutine from Qt code on the running qasync loop."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

log = logging.getLogger(__name__)
_tasks: set[asyncio.Task[Any]] = set()


def schedule(coro: Coroutine[Any, Any, Any]) -> asyncio.Task[Any] | None:
    """Start `coro` as a task on the running loop (kept referenced until done, errors
    logged). The app builds its UI inside the running loop (app.run_ui), so pages can start
    loading in their constructors. Without a running loop (plain widget tests) the
    coroutine is closed and nothing runs."""
    try:
        task = asyncio.get_running_loop().create_task(coro)
    except RuntimeError:
        coro.close()
        return None
    _tasks.add(task)

    def _done(t: asyncio.Task[Any]) -> None:
        _tasks.discard(t)
        if not t.cancelled() and t.exception() is not None:
            log.error("UI task failed", exc_info=t.exception())

    task.add_done_callback(_done)
    return task

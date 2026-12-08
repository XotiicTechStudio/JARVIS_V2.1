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


async def cancel_all() -> None:
    """Cancel UI tasks still running at shutdown and wait for them, so none touches the
    HTTP client or database after services stop."""
    pending = [t for t in _tasks if not t.done()]
    for t in pending:
        t.cancel()
    if pending:
        _, still = await asyncio.wait(pending, timeout=2.0)
        if still:
            log.warning("%d UI task(s) did not stop at shutdown", len(still))

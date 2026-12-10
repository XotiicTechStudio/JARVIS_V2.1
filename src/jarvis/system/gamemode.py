"""Game mode: notices when a full-screen app (a game, usually) is in front, so JARVIS can free
the GPU for it and load the brain again afterwards. Reads window positions only; never
touches the game."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys
from collections.abc import Awaitable, Callable

log = logging.getLogger(__name__)

SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Windows.UI.Core.CoreWindow"}


def fullscreen_app(ignore_pids: frozenset[int] = frozenset()) -> str | None:
    """Name of the process whose window fills its whole monitor, or None."""
    if sys.platform == "darwin":
        from jarvis.tools.desk_unix import mac_fullscreen_app
        return mac_fullscreen_app(ignore_pids)
    if sys.platform.startswith("linux"):
        from jarvis.tools.desk_unix import linux_fullscreen_app
        return linux_fullscreen_app(ignore_pids)
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    if cls.value in SHELL_CLASSES:
        return None
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    mon = user32.MonitorFromWindow(hwnd, 2)  # nearest
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(info)):
        return None
    m = info.rcMonitor
    if not (rect.left <= m.left and rect.top <= m.top and rect.right >= m.right
            and rect.bottom >= m.bottom):
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value in ignore_pids:
        return None
    try:
        import psutil
        return str(psutil.Process(pid.value).name())
    except Exception:
        return "a full-screen app"


Probe = Callable[[], str | None]
OnChange = Callable[[bool, str], Awaitable[None]]


class GameWatch:
    """Checks every few seconds; needs two readings in a row before switching (no flapping)."""

    def __init__(self, on_change: OnChange, probe: Probe | None = None,
                 interval: float = 5.0) -> None:
        own = {os.getpid(), os.getppid()}
        self.probe = probe or (lambda: fullscreen_app(frozenset(own)))
        self.on_change, self.interval = on_change, interval
        self.active, self.app = False, ""
        self.enabled = True
        self._last: str | None = None
        self._task: asyncio.Task[None] | None = None

    async def check(self) -> None:
        try:
            now = await asyncio.to_thread(self.probe) if self.enabled else None
        except Exception as e:
            log.debug("game probe failed: %s", e)
            now = None
        stable = now == self._last
        self._last = now
        if not stable:
            return
        if now and not self.active:
            self.active, self.app = True, now
            await self.on_change(True, now)
        elif not now and self.active:
            self.active, self.app = False, ""
            await self.on_change(False, "")

    async def _run(self) -> None:
        while True:
            await self.check()
            await asyncio.sleep(self.interval)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.get_running_loop().create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

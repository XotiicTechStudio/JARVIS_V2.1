"""Focus mode: a timed block of work (after Roamies' focus.mjs, AGPL-3.0, see
THIRD_PARTY_NOTICES.md). Only while a block the user started runs, JARVIS glances at the window in
front (app and title) every 20 s and nudges once they've stayed on a distraction for two looks in
a row, at most every 3 minutes. Nothing is saved or sent anywhere; the block ends by itself.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

CHECK_S = 20.0
DRIFT_CHECKS = 2
NUDGE_GAP_S = 180.0
MIN_MINUTES, MAX_MINUTES = 5, 240
DISTRACTIONS = ("YouTube", "Reddit", "Twitter", "TikTok", "Instagram", "Facebook", "Netflix",
                "Twitch", "Steam", "Epic Games", "Roblox", "Minecraft", "League of Legends",
                "Fortnite", "Valorant", "Counter-Strike", "Battle.net", "Disney+", "Prime Video",
                "9GAG")
Front = tuple[str, str]   # (app, window title)


def distraction(front: Front | None, names: tuple[str, ...] = DISTRACTIONS) -> str | None:
    """Which listed distraction the front window is, by its app or a whole word in its title."""
    if not front:
        return None
    app, title = front[0].lower(), front[1]
    if app.startswith("jarvis"):
        return None
    for n in names:
        if n.lower().replace(" ", "") in app.replace(" ", ""):
            return n
        if re.search(rf"(^|[^\w]){re.escape(n)}($|[^\w])", title, re.I):
            return n
    return None


@dataclass
class Block:
    started: float
    until: float
    minutes: int
    task: str = ""
    streak: int = 0
    drifts: int = 0
    nudged_at: float = float("-inf")   # never nudged yet
    on: str | None = None
    hits: list[str] = field(default_factory=list)


def start_block(minutes: float | None, task: str, now: float) -> Block:
    m = round(min(MAX_MINUTES, max(MIN_MINUTES, float(minutes or 25))))
    return Block(now, now + m * 60, m, " ".join(str(task or "").split())[:120])


def check(b: Block, front: Front | None, now: float) -> str:
    """One look. 'end' when time is up, 'nudge:<name>' to nudge, '' otherwise."""
    if now >= b.until:
        return "end"
    hit = distraction(front)
    if hit is None:
        b.streak, b.on = 0, None
        return ""
    if b.on != hit:
        b.drifts += 1
        b.hits.append(hit)
    b.on = hit
    b.streak += 1
    if b.streak >= DRIFT_CHECKS and now - b.nudged_at >= NUDGE_GAP_S:
        b.nudged_at = now
        return f"nudge:{hit}"
    return ""


def front_window() -> Front | None:
    """The app name and title of the window in front (Windows; None elsewhere)."""
    if sys.platform != "win32":
        return None
    import ctypes

    import psutil

    u = ctypes.windll.user32  # type: ignore[attr-defined]
    h = u.GetForegroundWindow()
    if not h:
        return None
    buf = ctypes.create_unicode_buffer(512)
    u.GetWindowTextW(h, buf, 512)
    pid = ctypes.c_ulong()
    u.GetWindowThreadProcessId(h, ctypes.byref(pid))
    try:
        app = psutil.Process(pid.value).name().removesuffix(".exe")
    except (psutil.Error, OSError):
        app = ""
    return app, buf.value


Say = Callable[[str], Awaitable[None]]


class Focus:
    def __init__(self, say: Say, front: Callable[[], Front | None] = front_window,
                 clock: Callable[[], float] = time.time, every: float = CHECK_S) -> None:
        self.say, self.front, self.clock, self.every = say, front, clock, every
        self.block: Block | None = None
        self._task: asyncio.Task[None] | None = None

    def start(self, minutes: float | None, task: str = "") -> Block:
        self.stop(quiet=True)
        b = start_block(minutes, task, self.clock())
        self.block = b
        self._task = asyncio.ensure_future(self._run(b))
        return b

    def stop(self, quiet: bool = False) -> Block | None:
        b, self.block = self.block, None
        if self._task is not None:
            self._task.cancel()
            self._task = None
        return b

    async def _run(self, b: Block) -> None:
        with contextlib.suppress(asyncio.CancelledError):
            while True:
                await asyncio.sleep(self.every)
                try:
                    front = await asyncio.to_thread(self.front)
                except Exception:  # noqa: BLE001 - a look that fails is just skipped
                    front = None
                what = check(b, front, self.clock())
                if what == "end":
                    self.block = None
                    off = (f" You drifted to {', '.join(dict.fromkeys(b.hits))} "
                           f"{b.drifts} time{'s' if b.drifts != 1 else ''}." if b.drifts
                           else " Not a single detour.")
                    await self.say(f"Focus block done: {b.minutes} minutes"
                                   f"{' on ' + b.task if b.task else ''}.{off}")
                    return
                if what.startswith("nudge:"):
                    await self.say(f"Sir, that looks like {what[6:]}. "
                                   f"{('Back to ' + b.task) if b.task else 'Back to work'}?")

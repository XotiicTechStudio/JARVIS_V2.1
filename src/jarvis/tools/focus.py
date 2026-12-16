"""Focus mode tools: focus_start / focus_stop, only when the talk is about focusing."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from jarvis.core.focus import MAX_MINUTES, MIN_MINUTES, Focus
from jarvis.core.permissions import Risk
from jarvis.tools.base import Param, Tool, ToolBox

PREFIX = "focus_"
TOPIC = re.compile(r"\b(focus|focusing|pomodoro|concentrate|deep work|work block|distract\w*|"
                   r"keep me on track|stop me (from )?procrastinat\w*)\b", re.I)


def install(box: ToolBox, focus: Focus) -> None:
    async def start(a: dict[str, Any]) -> str:
        b = focus.start(a.get("minutes"), str(a.get("task") or ""))
        return (f"Focus block started: {b.minutes} minutes{' on ' + b.task if b.task else ''}, "
                f"until {datetime.fromtimestamp(b.until):%H:%M}. JARVIS glances at the window in "
                "front every 20 s and nudges on YouTube, games and the like. Say 'stop focus' to "
                "end it.")

    async def stop(a: dict[str, Any]) -> str:
        b = focus.stop()
        if b is None:
            return "No focus block is running."
        return f"Focus block ended early ({b.drifts} detours)."

    box.add(Tool("focus_start", "Start a focus block when the user asks (pomodoro, 'keep me "
                 "focused'): minutes 5-240 (default 25), task if they named it.", Risk.SAFE,
                 start,
                 {"minutes": Param("integer", "How long", minimum=MIN_MINUTES,
                                   maximum=MAX_MINUTES),
                  "task": Param("string", "What they're focusing on", max_len=120)},
                 (), summary=lambda a: f"Focus {a.get('minutes') or 25} min"))
    box.add(Tool("focus_stop", "End the running focus block early.", Risk.SAFE, stop, {}, (),
                 summary=lambda a: "Stop focus"))

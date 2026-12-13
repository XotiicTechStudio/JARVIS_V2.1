"""The pointing tools JARVIS calls: screen_point, screen_guide and screen_clear.

Behind the same switch as look_at_screen (Settings > PC control): they read the screen. They
never click or type.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from typing import Any

from jarvis.core.permissions import Risk
from jarvis.screen.pointing import Pointer, Rect, grid_to_screen, parse_box
from jarvis.tools.base import Param, Tool, ToolBox

PREFIX = "screen_"
# offered only when the talk is about finding or clicking something on screen (keeps the small
# model's tool list short)
TOPIC = re.compile(r"\b(where('s| is| are| do)|point|show me|how (do|can) i|click|button|find|"
                   r"guide|walk me|menu|icon|setting|tab|mark|circle|highlight|screen)\b", re.I)

Describe = Callable[[bytes, str], Awaitable[str]]
OFF = "Not done: screen access is off. The user can turn it on in Settings > PC control."
SHAPES = ("ring", "arrow", "box")


def install(toolbox: ToolBox, pointer: Pointer, enabled: Callable[[], Awaitable[bool]],
            describe: Describe | None = None, desk: Any = None) -> None:

    async def vision(what: str) -> Rect | None:
        """The vision model marks the thing on a screenshot (0-1000 grid)."""
        if describe is None or desk is None:
            return None
        from jarvis.tools.control import png_bytes, shrink

        w, h, raw = await asyncio.to_thread(desk.screenshot)
        sw, sh, small = await asyncio.to_thread(shrink, w, h, raw)
        png = await asyncio.to_thread(png_bytes, sw, sh, small)
        reply = await describe(png, (
            f"Find this on the screenshot: {what}. Answer with only JSON "
            '{"x": .., "y": .., "w": .., "h": ..} giving its box on a 0-1000 grid over the whole '
            "image (0,0 top left, 1000,1000 bottom right). If it isn't visible answer "
            '{"x": -1, "y": -1, "w": 0, "h": 0}.'))
        box = parse_box(reply)
        return grid_to_screen(box, (w, h)) if box else None

    async def point(a: dict[str, Any]) -> str:
        if not await enabled():
            return OFF
        what = str(a["target"]).strip()
        found = await pointer.locate(what, vision)
        if found is None:
            return (f"Not done: couldn't find '{what}' on the screen (not in the window in "
                    "front, and the vision model didn't see it). Say where it usually is instead.")
        rect, how = found
        shape = str(a.get("shape")) if a.get("shape") in SHAPES else "ring"
        secs = max(3, min(60, int(a.get("seconds") or 12)))
        await pointer.mark(rect, str(a.get("label") or what)[:60], shape, secs, follow=what)
        x, y, w, h = rect
        return (f"Pointed at it on the screen with a {shape} for {secs} s, found from {how} at "
                f"({x}, {y}) size {w}x{h}. It follows the control if the window moves. Tell the "
                "user it's marked; don't describe coordinates.")

    async def guide(a: dict[str, Any]) -> str:
        if not await enabled():
            return OFF
        raw = [str(s) for s in (a.get("steps") or []) if str(s).strip()][:12]
        if not raw:
            return "Not done: give the steps, each the name of the thing to click."
        steps = []
        for s in raw:
            target, _, label = s.partition("|")
            steps.append({"target": target.strip(), "label": (label or target).strip()[:60]})
        done = await pointer.guide(steps, vision)
        return "Guide: " + "; ".join(done)

    async def clear(a: dict[str, Any]) -> str:
        await pointer.clear()
        return "Took the marks off the screen."

    toolbox.add(Tool(
        "screen_point", "Point at something on the user's real screen: draws a ring (or arrow/box) "
        "round it that follows it. Use when they ask where something is or what to click. "
        "target = its visible name, e.g. 'Save' or 'Settings'.",
        Risk.MONITOR, point,
        {"target": Param("string", "The thing's visible name or a short description",
                         max_len=120),
         "label": Param("string", "A short label next to it (optional)", max_len=60),
         "shape": Param("string", "ring, arrow or box", enum=SHAPES),
         "seconds": Param("integer", "How long it stays, 3-60", minimum=3, maximum=60)},
        ("target",), summary=lambda a: f"Point at {a.get('target', '')}"))
    toolbox.add(Tool(
        "screen_guide", "Walk the user through clicks on their real screen: rings each step's "
        "control in turn and waits for their click before the next. Use for 'how do I...' in "
        "an app that's open. Each step: 'Thing to click|what to tell them'.",
        Risk.MONITOR, guide,
        {"steps": Param("array", "The steps in order, each 'target|label'", max_len=2000,
                        extra={"items": {"type": "string"}})},
        ("steps",), summary=lambda a: f"Guide: {len(a.get('steps') or [])} steps"))
    toolbox.add(Tool(
        "screen_clear", "Take JARVIS's marks off the screen.", Risk.SAFE, clear, {}, (),
        summary=lambda a: "Clear the marks"))

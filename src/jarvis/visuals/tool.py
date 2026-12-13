"""The draw tool: JARVIS draws cards beside his reply (a timeline, a chart, a flow ...).

Ported from Roamies' draw tool (https://github.com/KenKaiii/Roamies, Ken Kai, AGPL-3.0): the
beats-and-marks call and its checks (visuals/draw.py), the glass cards (visuals/ink.py). Each card
is published as a VisualDrawn event; the engine sends it to every window as `visual.card`.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from typing import Any

from jarvis.core.events import VisualDrawn
from jarvis.core.permissions import Risk
from jarvis.tools.base import Param, Tool, ToolBox
from jarvis.visuals import draw as D
from jarvis.visuals import ink

PREFIX = "draw"
# Offered only when the talk could use a picture (keeps the small model's prompt short).
TOPIC = re.compile(
    r"\b(draw|show me|visual(ly|i[sz]e)?|picture|diagram|chart|graph|plot|timeline|history|"
    r"histor(y|ical)|table|compare|comparison|versus|vs\.?|flow ?chart|steps?|process|"
    r"how (does|do|did|is|are)|mind ?map|map (it )?out|overview|break ?down|explain|percent|"
    r"stat(s|istics)|over time|evolution|pros and cons|difference between|ranking|top \d+)\b",
    re.I)

DESCRIPTION = (
    "Draw cards beside your reply so the user can SEE the answer: timelines, bar charts, tables, "
    "flow charts, mind maps, line graphs, lists, notes, quotes and sources. Use it when a picture "
    "explains better than words: dates and history (timeline), comparing amounts (bars), options "
    "side by side (table), steps or a process (flow), ideas around a topic (mindmap), numbers "
    "over time (graph). Usually one card, at most three. Then still answer in words, briefly. "
    "Only real facts: never make up numbers (search the web first when you need them). "
    "beats: [{say: one short line, marks: [card, ...]}]. A card is {kind, title, ...}: "
    "card {heading, text, items: [text], sources: [{name, url}]}; note {text}; "
    "list {title, items: [text]}; clip {title, text}; sources {sources: [{name, url}]}; "
    "timeline {events: [{when, text}] (2 to 10, when under 16 characters)}; "
    "bars {bars: [{label, value (0 or more), tone}], unit}; "
    "table {columns: [2 to 6 headings], rows: [[one cell per column]]} (cells 'yes'/'no' show "
    "as a tick or a cross); "
    "flow {nodes: [{id, text, shape: box|round|diamond}], links: [{from, to, label}], "
    "dir: down|right}; mindmap {title, branches: [{text, items: [text]}] (2 to 8)}; "
    "graph {plots: [{points: [[x, y], ...], label}], dots: [{x, y, label}], x_range, y_range}; "
    "legend {keys: [{tone, text}]}. "
    "tone: accent, amber, coral, lilac, sky, lime, red or white."
)

Publish = Callable[[VisualDrawn], Awaitable[None]]
# What the model sees of a beat: its cards only as objects (their fields are in DESCRIPTION).
BEAT_SCHEMA = {"type": "object", "properties": {
    "say": {"type": "string"},
    "marks": {"type": "array", "items": {"type": "object", "additionalProperties": True}}}}


def _summary(a: dict[str, Any]) -> str:
    drawing, _ = D.validate({"beats": a.get("beats")})
    if drawing is None:
        return "Draw cards beside the reply"
    return "Draw " + ", ".join(m["kind"] for m in drawing.marks())


async def draw(a: dict[str, Any], publish: Publish) -> str:
    """Check, render and publish one draw call; the text the model gets back."""
    drawing, problems = D.validate({"beats": a.get("beats"), "keep": a.get("keep") == "yes"})
    if drawing is None:
        return "Not drawn. Fix these and call draw again:\n- " + "\n- ".join(problems[:12])
    marks = [(b["say"], m) for b in drawing.beats for m in b["marks"]][: D.LIMITS["cards_shown"]]
    if not marks:
        return "Nothing drawn: put at least one card in a beat's marks."
    pics = await asyncio.to_thread(lambda: [ink.render(m) for _, m in marks])
    for i, ((say, m), p) in enumerate(zip(marks, pics, strict=True)):
        await publish(VisualDrawn(kind=p.kind, title=p.title, image=p.data_url(), w=p.w, h=p.h,
                                  say=say, secs=D.read_secs([m]), index=i, count=len(pics),
                                  keep=drawing.keep))
    shown = ", ".join(f"{p.kind} '{p.title}'" for p in pics)
    return (f"Shown to the user beside your reply: {shown}. Now answer in words too, briefly; "
            "don't read the card out.")


def install(toolbox: ToolBox, publish: Publish) -> None:
    async def run(a: dict[str, Any]) -> str:
        return await draw(a, publish)

    toolbox.add(Tool(
        "draw", DESCRIPTION, Risk.SAFE, run,
        {"beats": Param("array", "What to draw: [{say, marks: [card, ...]}]", max_len=40_000,
                        extra={"items": BEAT_SCHEMA}),
         "keep": Param("string", "yes to keep the cards up until the user closes them",
                       enum=("yes", "no"), max_len=3)},
        ("beats",), summary=_summary))

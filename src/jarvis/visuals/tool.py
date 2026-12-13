"""The draw tool: JARVIS draws a card beside his reply (a timeline, a chart, a flow ...).

Ported from Roamies' draw tool (https://github.com/KenKaiii/Roamies, Ken Kai, AGPL-3.0): its
checks (visuals/draw.py) and glass cards (visuals/ink.py). Changed for small local models: Roamies
takes nested beats of JSON cards, which a 7B model often writes as broken JSON (unquoted keys),
and Ollama then drops the whole call. Here a card is a kind, a title and plain lines such as
"1956 | Dartmouth workshop" or "Idea -> Research", turned into the same card here and checked by
the same rules. Each card is published as a VisualDrawn event; the engine sends it to every
window as `visual.card`.
"""

from __future__ import annotations

import asyncio
import base64
import re
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlparse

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

KINDS = ("timeline", "bars", "table", "flow", "mindmap", "graph", "list", "note", "sources")
# How each kind's lines look: in the description, and sent back with a problem.
FORMAT = {
    "timeline": "one event per line, '1956 | Dartmouth workshop names the field'",
    "bars": "one bar per line, 'Earth | 12756' (put the unit in unit)",
    "table": "first line the headings, 'Planet | Diameter | Moons', then one line per row, "
             "'Earth | 12756 km | 1'",
    "flow": "one step per line in order, or 'A -> B' lines (and 'A -> B | yes' for a labelled "
            "branch); a step ending in ? is a decision",
    "mindmap": "one branch per line with its points, 'Basics | syntax, loops, functions'",
    "graph": "one point per line, 'x | y', in order",
    "list": "one item per line",
    "note": "the note's text",
    "sources": "one per line, 'name | https://address'",
}
DESCRIPTION = (
    "Show a card beside your reply when a picture explains it better than words: timeline "
    "(dates, history), bars (compare amounts), table (things side by side), flow (steps, a "
    "process), mindmap (ideas around a topic), graph (numbers over time), list, note or "
    "sources. One card per call. Then still answer in words, briefly; don't read the card "
    "out. Only facts you are sure of: never invent a date or number (search the web first if "
    "you need one). Keep each line short. lines: "
    + "; ".join(f"{k}: {v}" for k, v in FORMAT.items() if k not in ("list", "note")) + "."
)

Publish = Callable[[VisualDrawn], Awaitable[None]]
BULLET = re.compile(r"^\s*(?:[-*•·]|\d{1,2}[.)])\s+")
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
URL = re.compile(r"https?://\S+")
YEAR = re.compile(r"^((?:c\.\s*)?\d{3,4}s?(?:\s*(?:BC|BCE|AD|CE))?)\b[\s:,.\-–—]*(.+)$", re.I)


def _lines(v: Any) -> list[str]:
    """The model's lines: a list, JSON text or plain text (one per line, or split by ;)."""
    v = D.unjson(v) if isinstance(v, str) else v
    if isinstance(v, str):
        v = v.splitlines() if "\n" in v.strip() else v.split(";")
    if not isinstance(v, list):
        v = [v]
    out = []
    for x in v:
        if isinstance(x, dict):  # it sent objects anyway: their values, in order
            x = " | ".join(str(y) for y in x.values() if y not in (None, ""))
        elif isinstance(x, list):
            x = " | ".join(str(y) for y in x)
        for part in str(x).splitlines():  # several lines in one entry
            part = BULLET.sub("", part).strip()
            if part:
                out.append(part)
    return out


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _pair(line: str) -> list[str]:
    """'a | b', or 'a: b' / 'a - b' when the line has no bar."""
    if "|" in line:
        return _cells(line)
    m = re.match(r"^(.{1,40}?)\s*(?::\s|\s[-–—]\s)\s*(.+)$", line)
    return [m[1].strip(), m[2].strip()] if m else [line.strip()]


def _number(text: str) -> float | str:
    """The first number in the text ("12,756 km" -> 12756.0), or the text when there's none."""
    m = NUMBER.search(text)
    n = D._num(m[0]) if m else None
    return text if n is None else n


def _timeline(lines: list[str]) -> dict[str, Any]:
    events = []
    for line in lines[: D.LIMITS["events"]]:
        p = _pair(line)
        if len(p) < 2 and (m := YEAR.match(line)):
            p = [m[1], m[2]]
        events.append({"when": p[0], "text": " ".join(p[1:]) if len(p) > 1 else ""})
    return {"events": events}


def _bars(lines: list[str]) -> dict[str, Any]:
    bars = []
    for line in lines[: D.LIMITS["bars"]]:
        p = _pair(line)
        bars.append({"label": p[0], "value": _number(p[-1]) if len(p) > 1 else ""})
    return {"bars": bars}


def _table(lines: list[str]) -> dict[str, Any]:
    rows = [_cells(x) for x in lines if not re.fullmatch(r"[\s|:\-–—=+]+", x)]  # no ---|---
    if not rows:
        return {"columns": [], "rows": []}
    cols = rows[0][: D.LIMITS["columns"]]
    body = []
    for r in rows[1 : D.LIMITS["rows"] + 1]:  # one cell per column: pad, or fold extras in
        if len(r) > len(cols):
            r = r[: len(cols) - 1] + [" ".join(r[len(cols) - 1 :])]
        body.append(r + [""] * (len(cols) - len(r)))
    return {"columns": cols, "rows": body}


def _flow(lines: list[str]) -> dict[str, Any]:
    ids: dict[str, str] = {}
    nodes: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []

    def node(text: str) -> str:
        key = text.strip().lower()
        if key not in ids:
            ids[key] = f"n{len(ids) + 1}"
            shape = "diamond" if text.strip().endswith("?") else "box"
            nodes.append({"id": ids[key], "text": D.shorten(text.strip(), 60), "shape": shape})
        return ids[key]

    if any(re.search(r"\S\s*(?:->|→)\s*\S", x) for x in lines):  # "A -> B" somewhere
        prev = ""
        for line in lines:
            body, _, label = line.partition("|")
            label = label.strip() if len(label.strip()) <= 24 else ""  # long: a detail, dropped
            steps = [s for s in re.split(r"\s*(?:->|→)\s*", body) if s.strip()]
            if not steps:
                continue
            names = [node(x) for x in steps]
            if prev and re.match(r"\s*(?:->|→)", body):  # "-> C" goes on from the line before
                names.insert(0, prev)
            for a, b in zip(names, names[1:], strict=False):
                links.append({"from": a, "to": b} | ({"label": label} if label else {}))
            prev = names[-1]
    else:  # steps in order ("Name | what happens": the name is the step)
        names = [node(_cells(x)[0].strip(" ->→") or x) for x in lines]
        links = [{"from": a, "to": b} for a, b in zip(names, names[1:], strict=False)]
    if nodes:  # where it starts and ends: rounded
        for n in (nodes[0], nodes[-1]):
            if n["shape"] == "box":
                n["shape"] = "round"
    kept = nodes[: D.LIMITS["nodes"]]
    known = {n["id"] for n in kept}
    links = [ln for ln in links if ln["from"] in known and ln["to"] in known]
    return {"nodes": kept, "links": links[: D.LIMITS["links"]]}


def _mindmap(lines: list[str]) -> dict[str, Any]:
    branches = []
    for line in lines[: D.LIMITS["branches"]]:
        p = _pair(line)
        items = [i.strip() for i in re.split(r"[,;]", " ".join(p[1:])) if i.strip()]
        branches.append({"text": p[0], "items": [D.shorten(i, 60) for i in items[:6]]})
    return {"branches": branches}


def _graph(lines: list[str], label: str) -> dict[str, Any]:
    points: list[list[Any]] = []
    for i, line in enumerate(lines[: D.LIMITS["points"]]):
        p = _pair(line)
        x: float | str = _number(p[0]) if len(p) > 1 else i + 1
        points.append([x if isinstance(x, float | int) else i + 1, _number(p[-1])])
    return {"plots": [{"points": points, "label": D.shorten(label, 30)}]}


def _sources(lines: list[str]) -> dict[str, Any]:
    out = []
    for line in lines[: D.LIMITS["sources"]]:
        m = URL.search(line)
        url = m[0].rstrip(").,") if m else ""
        name = _cells(URL.sub("", line))[0].strip(" -–:") if m else line
        out.append({"name": D.shorten(name or urlparse(url).netloc or url, 40), "url": url})
    return {"sources": out}


def mark_from(kind: str, title: str, lines: list[str], unit: str = "") -> dict[str, Any]:
    """The Roamies card these lines describe."""
    mark: dict[str, Any] = {"kind": kind}
    if title:
        mark["title"] = title
    if kind == "timeline":
        mark |= _timeline(lines)
    elif kind == "bars":
        mark |= _bars(lines)
        if unit:
            mark["unit"] = unit
    elif kind == "table":
        mark |= _table(lines)
    elif kind == "flow":
        mark |= _flow(lines)
    elif kind == "mindmap":
        mark |= _mindmap(lines)
    elif kind == "graph":
        mark |= _graph(lines, unit or title)
    elif kind == "list":
        mark["items"] = [D.shorten(x, 120) for x in lines[: D.LIMITS["items"]]]
    elif kind == "note":
        mark["text"] = D.shorten(" ".join(lines), 600)
    elif kind == "sources":
        mark |= _sources(lines)
    return mark


def _friendly(problem: str) -> str:
    """A check's problem without the internal path ("beats.0.marks.0.")."""
    problem = re.sub(r"^beats\.0\.marks\.0\.?", "", problem)
    return re.sub(r"^beat 1 mark 1 \(\w+\):\s*", "", problem)


def _summary(a: dict[str, Any]) -> str:
    kind = str(a.get("kind") or "card")
    title = str(a.get("title") or "").strip()
    return f"Draw a {kind}" + (f": {title}" if title else "")


async def draw(a: dict[str, Any], publish: Publish) -> str:
    """Build, check, render and publish one card; the text the model gets back."""
    kind = str(a.get("kind") or "").strip().lower()
    if kind not in KINDS:
        return f"Not drawn: kind must be one of {', '.join(KINDS)}."
    lines = _lines(a.get("lines"))
    if not lines:
        return f"Not drawn: give lines. For a {kind}: {FORMAT[kind]}."
    title = str(a.get("title") or "").strip()
    say = str(a.get("say") or "").strip()
    mark = mark_from(kind, title, lines, str(a.get("unit") or "").strip())
    drawing, problems = D.validate({"beats": [{"say": say, "marks": [mark]}],
                                    "keep": a.get("keep") is True})
    if drawing is None:
        shown = "\n- ".join(dict.fromkeys(_friendly(p) for p in problems[:8]))
        return (f"Not drawn:\n- {shown}\nlines for a {kind}: {FORMAT[kind]}. "
                "Fix them and call draw again. (The user doesn't see this note: don't mention "
                "it.)")
    m = drawing.marks()[0]
    pic = await asyncio.to_thread(ink.render, m)
    await publish(VisualDrawn(kind=pic.kind, title=pic.title, image=pic.data_url(), w=pic.w,
                              h=pic.h, say=say, secs=D.read_secs([m]), index=0, count=1,
                              keep=drawing.keep,
                              base="data:image/png;base64," + base64.b64encode(pic.base).decode(),
                              strokes=pic.strokes))
    return (f"Shown to the user beside your reply: {pic.kind} '{pic.title}'. Now answer in words "
            "too, briefly; don't read the card out.")


def install(toolbox: ToolBox, publish: Publish) -> None:
    async def run(a: dict[str, Any]) -> str:
        return await draw(a, publish)

    toolbox.add(Tool(
        "draw", DESCRIPTION, Risk.SAFE, run,
        {"kind": Param("string", "What to draw", enum=KINDS, max_len=10),
         "title": Param("string", "A short title", max_len=80),
         "lines": Param("array", "The card's content, one entry per line (see the description)",
                        max_len=8000, extra={"items": {"type": "string"}}),
         "unit": Param("string", "Unit of the numbers, e.g. km or $ (bars)", max_len=12),
         "say": Param("string", "One short line to say with it (optional)", max_len=200)},
        ("kind", "title", "lines"), summary=_summary))

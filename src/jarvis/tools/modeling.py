"""3D model tools: make a model from a description (built in Blender), list saved models.

JARVIS fills in a model spec (data, never code: see making/spec.py); Blender builds it into an
STL for printing, a .blend to edit and a preview picture shown as a card in every window.
Models are saved under JARVIS Files/3D Models/<date name>/.
"""

from __future__ import annotations

import base64
import re
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from jarvis.core.events import VisualDrawn
from jarvis.core.permissions import Risk
from jarvis.making import blender
from jarvis.making.spec import SCHEMA_HELP, BadModel, check, fits_bed
from jarvis.tools.base import Param, Tool, ToolBox

PREFIX = "model_"
TOPIC = re.compile(r"\b(3d|3-d|model|models|stl|cad|print|prints|printer|printing|design|"
                   r"blender|bracket|stand|holder|mount|enclosure|case|box|figurine|"
                   r"anker|m5|filament|slice|slicer)\b", re.I)
GUIDE = Path(__file__).parent.parent / "making" / "printing_guide.md"


def guide_sections() -> dict[str, str]:
    text = GUIDE.read_text(encoding="utf-8")
    out: dict[str, str] = {}
    for block in text.split("\n# ")[0:]:
        head, _, body = block.lstrip("# ").partition("\n")
        out[head.strip()] = body.strip()
    return out


PART = {"type": "object", "properties": {
    "shape": {"type": "string", "enum": ["box", "cylinder", "sphere", "cone", "torus", "text"]},
    "op": {"type": "string", "enum": ["add", "cut"]},
    "x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"},
    "radius": {"type": "number"}, "top_radius": {"type": "number"},
    "height": {"type": "number"}, "tube": {"type": "number"},
    "size": {"type": "number"}, "depth": {"type": "number"}, "text": {"type": "string"},
    "at": {"type": "array", "items": {"type": "number"}},
    "rotate": {"type": "array", "items": {"type": "number"}}},
    "required": ["shape"]}

Publish = Callable[[VisualDrawn], Awaitable[None]]


def install(box: ToolBox, folder: Path, publish: Publish) -> None:
    async def make(a: dict[str, Any]) -> str:
        try:
            spec = check(a)
        except BadModel as e:
            return f"Not built: {e}. Fix the spec and try again."
        out = folder / f"{datetime.now():%Y-%m-%d %H-%M} {spec['slug']}"
        try:
            stats = await blender.build(spec, out)
        except blender.BuildFailed as e:
            return f"Not built: {e}."
        png = out / "preview.png"
        if png.is_file():
            await publish(VisualDrawn(
                kind="image", title=spec["name"], image="data:image/png;base64,"
                + base64.b64encode(png.read_bytes()).decode(), w=300, h=300, say="",
                secs=30, index=0, count=1, keep=True))
        size = stats["size"]
        ok, bed = fits_bed(size)
        tight = ("watertight (printable)" if stats["watertight"]
                 else "NOT watertight: parts may only touch; overlap them a little")
        return (f"Built '{spec['name']}' and showed the preview. Size "
                f"{size[0]:g} x {size[1]:g} x {size[2]:g} mm, {stats['volume_cm3']:g} cm3, "
                f"{tight}, {bed}. Saved in {out} (model.stl to print, model.blend to edit "
                "in Blender). Tell the user briefly; offer changes.")

    async def listing(a: dict[str, Any]) -> str:
        if not folder.is_dir():
            return "No models saved yet."
        rows = sorted((p for p in folder.iterdir() if (p / "model.stl").is_file()),
                      reverse=True)[:15]
        return "\n".join(f"- {p.name}" for p in rows) or "No models saved yet."

    box.add(Tool(
        "model_make", "Make a 3D model the user asked for (to print or keep), built from "
        "simple parts. " + SCHEMA_HELP, Risk.SAFE, make,
        {"name": Param("string", "Short name of the object", max_len=60),
         "parts": Param("array", "The parts, added and cut in order", max_len=12000,
                        extra={"items": PART, "maxItems": 60}),
         "bevel": Param("number", "Edge rounding in mm (0-5)", minimum=0, maximum=5),
         "color": Param("string", "Preview colour #rrggbb", max_len=7)},
        ("name", "parts"), summary=lambda a: f"Build 3D model: {a.get('name', '')}"))
    async def guide(a: dict[str, Any]) -> str:
        sections = guide_sections()
        topic = str(a.get("topic") or "").lower()
        return sections.get(topic) or ("Topics: " + ", ".join(sections))

    box.add(Tool(
        "model_print_help", "Look up 3D printing know-how before advising: the AnkerMake M5's "
        "specs, materials (temperatures), designing for printing, orientation, slicer "
        "settings, troubleshooting a failed print, calibration, maintenance, safety.",
        Risk.SAFE, guide,
        {"topic": Param("string", "Which part of the guide", enum=(
            "m5", "materials", "design", "orientation", "settings", "troubleshooting",
            "calibration", "maintenance", "safety"))},
        ("topic",), summary=lambda a: f"3D printing guide: {a.get('topic')}"))
    box.add(Tool("model_list", "List the 3D models JARVIS made (newest first).", Risk.SAFE,
                 listing, {}, (), summary=lambda a: "List 3D models"))

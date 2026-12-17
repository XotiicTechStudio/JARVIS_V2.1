"""3D model tools: make a model from a description (built in Blender), list saved models.

JARVIS fills in a model spec (data, never code: see making/spec.py); Blender builds it into an
STL for printing, a .blend to edit and a preview picture shown as a card in every window.
Models are saved under JARVIS Files/3D Models/<date name>/.
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from jarvis.core.events import VisualDrawn
from jarvis.core.permissions import Risk
from jarvis.making import blender, eufyapp, printer, slicer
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


def saved_path(folder: Path) -> Path:
    """The user's own slicer overrides (Printer page > Slicer settings), beside the models."""
    return folder.parent / "Slicer" / "my settings.json"


def slice_words(name: str, r: dict[str, Any], gcode: Path) -> str:
    """What slicing did, in words: presets, time, what the model check chose and why, and
    every warning the slicer gave."""
    p, c = r["presets"], r.get("check") or {}
    out = (f"Sliced '{name}' with {r['engine']} using printer '{p['printer']}', print "
           f"'{p['print']}', filament '{p['filament']}': about {r['time'] or '?'}, "
           f"{r['grams'] or '?'} g, {r['layers']} layers.")
    if c:
        size = c.get("size_mm")
        out += (f" Fits the bed ({size[0]:g} x {size[1]:g} x {size[2]:g} mm)." if size else "")
        out += f" Supports {'on' if c.get('supports') else 'off'}, brim " \
               f"{'on' if c.get('brim') else 'off'}"
        why = c.get("why") or []
        out += (f" ({'; '.join(why)})." if why else ".")
        if c.get("supports") or c.get("brim"):
            out += " Supports and brim are set to come off by hand."
    warns = r.get("warnings") or []
    if warns:
        out += " The slicer warned: " + " ".join(f"- {w}" for w in warns)
    return out + f" G-code: {gcode}. Ask before printing."


async def _ankerctl_ready() -> bool:
    if not printer.installed():
        return False
    try:
        return (await printer.status()).startswith("Printer set up")
    except (TimeoutError, OSError, printer.PrinterError):
        return False


def install(box: ToolBox, folder: Path, publish: Publish, desk: Any = None) -> None:
    async def make(a: dict[str, Any]) -> str:
        a = dict(a)
        if isinstance(a.get("parts"), str):   # some models send the list as JSON text
            try:
                a["parts"] = json.loads(a["parts"])
            except ValueError:
                return "Not built: parts must be a JSON list of part objects."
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
        contact = float(stats.get("bed_contact_mm2") or 0)
        if contact < max(30.0, 0.15 * size[0] * size[1]):
            tight += (f"; WARNING only {contact:g} mm2 rests flat on the bed (something pokes "
                      "below the base or the bottom isn't flat): fix it before printing")
        return (f"Built '{spec['name']}' and showed the preview. Size "
                f"{size[0]:g} x {size[1]:g} x {size[2]:g} mm, {stats['volume_cm3']:g} cm3, "
                f"{tight}, {bed}. Saved in {out} (model.stl to print, model.blend to edit "
                "in Blender). Tell the user briefly; offer changes.")

    def pick(name: str) -> Path | None:
        """A saved model folder by (part of) its name; newest first; '' = the newest."""
        if not folder.is_dir():
            return None
        rows = sorted((p for p in folder.iterdir() if (p / "model.stl").is_file()),
                      reverse=True)
        want = name.strip().lower()
        return next((p for p in rows if want in p.name.lower()), None)

    async def slice_model(a: dict[str, Any]) -> str:
        m = pick(str(a.get("model") or ""))
        if m is None:
            return "No such model. Use model_list to see the saved ones."
        settings = a.get("settings")
        if isinstance(settings, str):
            try:
                settings = json.loads(settings) if settings.strip() else None
            except ValueError:
                return "Not sliced: settings must be a JSON object of slicer settings."
        try:
            r = await slicer.slice_stl(
                m / "model.stl", m / "model.gcode", printer=a.get("printer") or None,
                print_=a.get("print") or None, filament=a.get("filament") or None,
                supports={"true": True, "false": False}.get(str(a.get("supports"))),
                infill=a.get("infill"),
                brim={"true": True, "false": False}.get(str(a.get("brim"))),
                settings=settings if isinstance(settings, dict) else None,
                saved=await asyncio.to_thread(slicer.load_saved, saved_path(folder)))
        except slicer.SliceFailed as e:
            return f"Not sliced: {e}."
        return slice_words(m.name, r, m / "model.gcode")

    async def print_model(a: dict[str, Any]) -> str:
        m = pick(str(a.get("model") or ""))
        g = m / "model.gcode" if m else None
        if g is None or not g.is_file():
            return "Slice the model first (model_slice)."
        if desk is not None and eufyapp.gui_exe() is not None and not await _ankerctl_ready():
            try:   # the user's own eufyMake app, signed in there: JARVIS presses its Print
                return await eufyapp.print_gcode(desk, g, press=a.get("start") != "false")
            except eufyapp.AppError as e:
                return f"Not sent: {e}."
        try:
            return await printer.send(g, start=a.get("start") != "false")
        except printer.PrinterError as e:
            return f"Not sent: {e}."

    async def printer_info(a: dict[str, Any]) -> str:
        try:
            if a.get("connect") == "true":
                return await printer.connect()
            return await printer.status()
        except printer.PrinterError as e:
            return f"Printer: {e}."

    async def printing_now(a: dict[str, Any]) -> str:
        try:
            return await printer.live_status()
        except printer.PrinterError as e:
            return f"Couldn't reach the M5: {e}. If it isn't connected yet, use model_printer."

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
    box.add(Tool(
        "model_slice", "Slice a saved model into G-code for the AnkerMake M5 with the user's "
        "own eufyMake Studio presets (their selected ones unless they name others, e.g. "
        "print 'reliable', filament 'petg'). settings: any other slicer setting by its "
        "PrusaSlicer key, e.g. {\"perimeters\": \"3\"}.", Risk.SAFE, slice_model,
        {"model": Param("string", "Saved model name or part of it ('' = newest)", max_len=120),
         "printer": Param("string", "Printer preset name or words in it", max_len=120),
         "print": Param("string", "Print preset name or words in it", max_len=120),
         "filament": Param("string", "Filament preset name or words in it", max_len=120),
         "supports": Param("string", "true/false (default: on only if the model has overhangs)",
                           enum=("true", "false")),
         "infill": Param("integer", "Infill percent", minimum=0, maximum=100),
         "brim": Param("string", "true/false (default: decided from the model)",
                       enum=("true", "false")),
         "settings": Param("object", "Other settings {key: value}", max_len=2000)},
        (), summary=lambda a: f"Slice {a.get('model') or 'newest model'}"))
    box.add(Tool(
        "model_print", "Send a sliced model to the AnkerMake M5 and start printing. Only when "
        "the user asks to print it; they approve it. The printer keeps one file: this "
        "replaces the last upload.", Risk.ASK, print_model,
        {"model": Param("string", "Saved model name or part of it ('' = newest)", max_len=120),
         "start": Param("string", "false = upload only", enum=("true", "false"))},
        (), summary=lambda a: f"PRINT on the M5: {a.get('model') or 'newest model'}"))
    box.add(Tool(
        "model_printer", "Check whether the AnkerMake M5 is set up; connect=true imports the "
        "AnkerMake sign-in after the user signed in to the AnkerMake app on this PC.",
        Risk.SAFE, printer_info,
        {"connect": Param("string", "true to connect", enum=("true", "false"))},
        (), summary=lambda a: "Printer setup"))
    box.add(Tool("printer_now",
                 "What the AnkerMake M5 is printing right now: file name, percent done, time "
                 "left and when it will finish, filament used, nozzle and bed temperatures "
                 "(read live from the printer, takes up to 15 s). Use for 'what's printing?', "
                 "'how long is left?', 'is my print done?'.", Risk.SAFE, printing_now,
                 summary=lambda a: "Check the 3D printer"))
    box.add(Tool("model_list", "List the 3D models JARVIS made (newest first).", Risk.SAFE,
                 listing, {}, (), summary=lambda a: "List 3D models"))

"""A 3D model as data: parts (box, cylinder, sphere, cone, torus, text), each added or cut away.

JARVIS (the language model) never writes code for a model: it fills in this spec, which is
checked here and then built by a fixed Blender script (blender_build.py). Units are millimetres.
The AnkerMake M5 prints up to 235 x 235 x 250 mm.
"""

from __future__ import annotations

import math
import re
from typing import Any

BED = (235.0, 235.0, 250.0)          # AnkerMake M5 build volume, mm
MAX_PARTS = 60
SHAPES = {
    # shape: the size fields it needs (mm)
    "box": ("x", "y", "z"),
    "cylinder": ("radius", "height"),
    "sphere": ("radius",),
    "cone": ("radius", "top_radius", "height"),
    "torus": ("radius", "tube"),
    "text": ("size", "depth"),
}
MIN_MM, MAX_MM = 0.0, 400.0


class BadModel(ValueError):
    pass


def _num(v: Any, what: str, lo: float = MIN_MM, hi: float = MAX_MM) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise BadModel(f"{what} must be a number") from None
    if not math.isfinite(f) or f < lo or f > hi:
        raise BadModel(f"{what} must be between {lo:g} and {hi:g}")
    return round(f, 3)


def _vec(v: Any, what: str, lim: float) -> list[float]:
    if v is None:
        return [0.0, 0.0, 0.0]
    if not isinstance(v, (list, tuple)) or len(v) != 3:
        raise BadModel(f"{what} must be [x, y, z]")
    return [_num(x, what, -lim, lim) for x in v]


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "model"


def check(spec: Any) -> dict[str, Any]:
    """The cleaned spec, or BadModel with a plain reason the model can fix."""
    if not isinstance(spec, dict):
        raise BadModel("the model must be an object with name and parts")
    name = " ".join(str(spec.get("name") or "").split())[:60]
    if len(name) < 2:
        raise BadModel("give the model a name")
    parts = spec.get("parts")
    if not isinstance(parts, list) or not parts:
        raise BadModel("parts must be a non-empty list")
    if len(parts) > MAX_PARTS:
        raise BadModel(f"at most {MAX_PARTS} parts")
    out: list[dict[str, Any]] = []
    for i, p in enumerate(parts, 1):
        if not isinstance(p, dict):
            raise BadModel(f"part {i} must be an object")
        shape = str(p.get("shape") or "").lower()
        if shape not in SHAPES:
            raise BadModel(f"part {i}: shape must be one of {', '.join(SHAPES)}")
        q: dict[str, Any] = {"shape": shape, "op": "cut" if p.get("op") == "cut" else "add"}
        for f in SHAPES[shape]:
            if shape == "cone" and f == "top_radius":
                q[f] = _num(p.get(f, 0), f"part {i} {f}")
            else:
                q[f] = _num(p.get(f), f"part {i} {f}", 0.05)
        if shape == "text":
            t = " ".join(str(p.get("text") or "").split())[:40]
            if not t:
                raise BadModel(f"part {i}: text needs the words to write")
            q["text"] = t
        q["at"] = _vec(p.get("at"), f"part {i} at", MAX_MM)
        q["rotate"] = _vec(p.get("rotate"), f"part {i} rotate", 360)
        if shape in ("cylinder", "cone", "torus", "sphere"):
            q["segments"] = int(_num(p.get("segments", 64), f"part {i} segments", 8, 256))
        out.append(q)
    if all(q["op"] == "cut" for q in out):
        raise BadModel("at least one part must be added (op 'add')")
    bevel = _num(spec.get("bevel", 0), "bevel", 0, 5)
    return {"name": name, "slug": slug(name), "parts": out, "bevel": bevel,
            "color": _color(spec.get("color"))}


def _color(c: Any) -> str:
    s = str(c or "").strip()
    return s if re.fullmatch(r"#[0-9a-fA-F]{6}", s) else "#d23a4f"


def fits_bed(dims: list[float]) -> tuple[bool, str]:
    """Whether the finished size fits the M5, laid flat as built."""
    over = [f"{a} {d:g} > {b:g} mm" for a, d, b in zip("XYZ", dims, BED, strict=True) if d > b]
    return (not over, "fits the M5 bed" if not over else "too big for the M5: " + ", ".join(over))


SCHEMA_HELP = (
    "Units are mm; Z is up and the model is set on the bed (z=0) for you. parts: list of "
    "{shape, op, size fields, at:[x,y,z] centre, rotate:[x,y,z] degrees}. Shapes and their "
    "sizes: box x,y,z; cylinder radius,height (along Z); sphere radius; cone radius,"
    "top_radius,height; torus radius,tube; text text,size,depth (lying flat, reads from "
    "above). op 'add' (default) joins, 'cut' removes (holes, slots, engraving). Optional: "
    "bevel (mm, rounds edges), color '#rrggbb'. Design for printing: walls at least 1.2 mm, "
    "holes for a fit 0.3 mm bigger, flat bottom, overhangs under 45 degrees."
)

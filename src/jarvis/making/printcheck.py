"""Checks a model before slicing, the way a careful person would: does it fit the printer, does
it need supports, does it need a brim. Reads the STL itself (numpy only).

- Fits: the model's size against the bed (235 x 235 on the M5) and the height limit. Too big ->
  it isn't sliced, and he says by how much (and whether lying it down would fit).
- Supports: downward-facing surfaces steeper than the slicer's overhang angle that are not on
  the bed. Small ones are ignored (the slicer bridges them); a real overhang turns supports on.
- Brim: a small or narrow footprint, or a part that is tall for its base, gets a brim; a big
  flat base doesn't need one.
- Easy removal: supports leave a bigger gap to the part and a brim a small gap, so both come
  off by hand. Settings the user sets themselves always win."""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

OVERHANG_DEG = 45.0          # from vertical: steeper than this needs support
MIN_OVERHANG_MM2 = 40.0      # smaller overhangs bridge fine
MIN_OVERHANG_SHARE = 0.01    # ... or under 1 % of the surface
SMALL_BASE_MM2 = 400.0       # under ~20 x 20 mm on the bed: brim
TALL_RATIO = 2.5             # height over base width: brim
NARROW_MM = 10.0             # a base thinner than this: brim
EDGE_MM = 0.0                # the whole bed can be used (M5: 235 x 235 mm)
BRIM_MM = 5.0                # brim width when one is needed (narrower near the bed edge)
MAX_TRIANGLES = 3_000_000

# supports and brim that come off by hand (the user's own settings still win)
EASY_REMOVAL = {
    "support_material_contact_distance": "0.25",        # gap above supports (was 0.2)
    "support_material_bottom_contact_distance": "0.25",  # gap where supports stand on the part
    "support_material_xy_spacing": "1",                  # gap beside the part (mm)
    "support_material_interface_layers": "2",            # a smooth roof, easy to peel
    "support_material_interface_spacing": "0.4",
    "support_remove_small_overhang": "1",
    "brim_separation": "0.2",                            # brim gap to the part (was 0.1)
}


@dataclass
class Check:
    size: tuple[float, float, float]
    fits: bool
    why_not: str = ""
    supports: bool = False
    overhang_mm2: float = 0.0
    brim: bool = False
    brim_mm: float = 0.0
    base_mm2: float = 0.0
    notes: list[str] = field(default_factory=list)

    def settings(self) -> dict[str, str]:
        """Slicer settings this check chooses (the user's choices are applied after)."""
        out = dict(EASY_REMOVAL)
        out["support_material"] = "1" if self.supports else "0"
        out["support_material_auto"] = "1"
        out["brim_width"] = f"{self.brim_mm:g}" if self.brim else "0"
        return out


def read_stl(path: Path) -> np.ndarray:
    """Triangles as an (n, 3, 3) float array, from a binary or text STL."""
    data = path.read_bytes()
    if len(data) >= 84:
        n = struct.unpack_from("<I", data, 80)[0]
        if 0 < n <= MAX_TRIANGLES and len(data) == 84 + n * 50:
            rec = np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)),
                                                      ("a", "<u2")]), count=n, offset=84)
            return rec["v"].astype(np.float64)
    text = data.decode("utf-8", "replace")
    nums = re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", text)
    if not nums or len(nums) % 3 or len(nums) // 3 > MAX_TRIANGLES:
        raise ValueError("not a readable STL file")
    return np.array(nums, dtype=np.float64).reshape(-1, 3, 3)


def write_stl(tris: np.ndarray, path: Path) -> None:
    """A binary STL (for tests and made shapes)."""
    tris = np.asarray(tris, dtype=np.float32)
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(nrm, axis=1, keepdims=True)
    nrm = np.divide(nrm, ln, out=np.zeros_like(nrm), where=ln > 0)
    rec = np.zeros(len(tris), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)),
                                              ("a", "<u2")]))
    rec["n"], rec["v"] = nrm, tris
    path.write_bytes(b"\0" * 80 + struct.pack("<I", len(tris)) + rec.tobytes())


def box(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float) -> np.ndarray:
    """A closed box as 12 triangles (outward faces)."""
    p = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]])
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
         (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return np.array([[p[a], p[b], p[c]] for a, b, c in f])


def bed_of(cfg: dict[str, Any]) -> tuple[float, float, float]:
    """(width, depth, height) from the slicer's bed_shape and max_print_height."""
    pts = [tuple(float(v) for v in p.split("x")) for p in
           str(cfg.get("bed_shape") or "0x0,235x0,235x235,0x235").split(",") if "x" in p]
    xs, ys = [p[0] for p in pts] or [235.0], [p[1] for p in pts] or [235.0]
    try:
        h = float(cfg.get("max_print_height") or 250)
    except ValueError:
        h = 250.0
    return max(xs) - min(xs), max(ys) - min(ys), h


def check(tris: np.ndarray, bed: tuple[float, float, float] = (235.0, 235.0, 250.0),
          overhang_deg: float = OVERHANG_DEG, scale: float = 1.0) -> Check:
    """What this model needs (the slicer drops it flat on the bed, lowest point at 0)."""
    t = np.asarray(tris, dtype=np.float64) * scale
    if t.size == 0:
        raise ValueError("the model is empty")
    lo, hi = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
    sx, sy, sz = (hi - lo).tolist()
    bw, bd, bh = bed
    room_x, room_y = bw - 2 * EDGE_MM, bd - 2 * EDGE_MM
    flat_fits = (sx <= room_x and sy <= room_y) or (sy <= room_x and sx <= room_y)
    why = ""
    if not flat_fits or sz > bh:
        parts = []
        if not flat_fits:
            over = max(sx - room_x, sy - room_y, 0.0)
            parts.append(f"{sx:.0f} x {sy:.0f} mm is wider than the {bw:.0f} x {bd:.0f} mm bed "
                         f"(by {over:.0f} mm)")
        if sz > bh:
            parts.append(f"{sz:.0f} mm is taller than the {bh:.0f} mm limit "
                         f"(by {sz - bh:.0f} mm)")
        dims = sorted([sx, sy, sz])
        lying = dims[2] <= max(room_x, room_y) and dims[1] <= min(room_x, room_y)
        why = "; ".join(parts) + (". Laid on its side it would fit." if lying else
                                  f". Scaled to {100 * _fit_scale(sx, sy, sz, bed):.0f} % it "
                                  "would fit.")

    v0, v1, v2 = t[:, 0] - lo, t[:, 1] - lo, t[:, 2] - lo
    cross = np.cross(v1 - v0, v2 - v0)
    area = np.linalg.norm(cross, axis=1) / 2
    with np.errstate(invalid="ignore", divide="ignore"):
        nz = np.where(area > 0, cross[:, 2] / (2 * area), 0.0)
    zmin = np.minimum(np.minimum(v0[:, 2], v1[:, 2]), v2[:, 2])
    zmax = np.maximum(np.maximum(v0[:, 2], v1[:, 2]), v2[:, 2])
    on_bed = (zmax < 0.05) & (nz < -0.99)
    base = float(area[on_bed].sum())
    steep = nz < -np.cos(np.radians(overhang_deg))
    hanging = steep & (zmin > 0.3)          # not resting on the bed
    share = _uncovered(v0, v1, v2, nz, hanging)   # a part sitting on another part is fine
    over = float((area * share)[hanging].sum())
    total = float(area.sum()) or 1.0
    supports = over >= MIN_OVERHANG_MM2 and over / total >= MIN_OVERHANG_SHARE

    notes: list[str] = []
    base_pts = np.concatenate([v0[on_bed], v1[on_bed], v2[on_bed]])[:, :2] if on_bed.any() \
        else np.zeros((0, 2))
    narrow = 0.0
    if len(base_pts):
        span = base_pts.max(0) - base_pts.min(0)
        narrow = float(span.min())
    width = max(narrow, (base ** 0.5) if base else 0.0)
    brim = (base < SMALL_BASE_MM2 or (narrow and narrow < NARROW_MM)
            or (width and sz / width > TALL_RATIO))
    if base == 0:
        notes.append("nothing sits flat on the bed: it rests on a point or edge")
        brim = True
    if supports:
        notes.append(f"overhangs of about {over:.0f} mm² need supports")
    brim_mm = 0.0
    if brim:   # the brim goes around the part: only as wide as the bed leaves room for
        spare = min(bw - max(sx, sy), bd - min(sx, sy)) if max(sx, sy) <= bw else \
            min(bw - sy, bd - sx)
        brim_mm = max(0.0, min(BRIM_MM, spare / 2))
        if brim_mm < 2:
            brim = False
            notes.append("no room on the bed for a brim around it")
        else:
            notes.append(f"small or tall base ({base:.0f} mm² on the bed): a "
                         f"{brim_mm:g} mm brim holds it")
    return Check((round(sx, 1), round(sy, 1), round(sz, 1)), not why, why, supports,
                 round(over, 1), bool(brim), round(brim_mm, 1), round(base, 1), notes)


def _uncovered(v0: np.ndarray, v1: np.ndarray, v2: np.ndarray, nz: np.ndarray,
               hanging: np.ndarray) -> np.ndarray:
    """For each flat hanging face, the share of it NOT resting on an upward face at the same
    height (models made of overlapping parts: a part sitting on another isn't an overhang).
    Checked at 4 points per face. Other faces: 1."""
    share = np.ones(len(nz))
    down = np.flatnonzero(hanging & (nz < -0.99))
    up = np.flatnonzero(nz > 0.99)
    if not len(down) or not len(up) or len(down) * len(up) > 40_000_000:
        return share
    a, b, c = v0[up], v1[up], v2[up]
    uz = (a[:, 2] + b[:, 2] + c[:, 2]) / 3
    for i in down:
        cen = (v0[i] + v1[i] + v2[i]) / 3
        near = np.abs(uz - cen[2]) < 0.3
        if not near.any():
            continue
        pa, pb, pc_ = a[near][:, :2], b[near][:, :2], c[near][:, :2]
        pts = [cen[:2]] + [((v[i] + cen) / 2)[:2] for v in (v0, v1, v2)]
        hit = 0
        for p in pts:
            d1 = _side(p, pa, pb)
            d2 = _side(p, pb, pc_)
            d3 = _side(p, pc_, pa)
            neg = (d1 < -1e-9) | (d2 < -1e-9) | (d3 < -1e-9)
            pos = (d1 > 1e-9) | (d2 > 1e-9) | (d3 > 1e-9)
            hit += bool((~(neg & pos)).any())
        share[i] = 1 - hit / len(pts)
    return share


def _side(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (p[0] - b[:, 0]) * (a[:, 1] - b[:, 1]) - (a[:, 0] - b[:, 0]) * (p[1] - b[:, 1])


def _fit_scale(sx: float, sy: float, sz: float, bed: tuple[float, float, float]) -> float:
    bw, bd, bh = bed[0] - 2 * EDGE_MM, bed[1] - 2 * EDGE_MM, bed[2]
    flat = max(min(bw / sx, bd / sy), min(bw / sy, bd / sx)) if sx and sy else 1.0
    return min(flat, bh / sz if sz else 1.0, 1.0)


# --- what the slicer says -------------------------------------------------------------------
_PROBLEM = re.compile(
    r"(error|warning|outside|taller than|maximum allowed|out of (?:the )?(?:print|bed)|"
    r"exceed|too (?:tall|high|large|big)|"
    r"empty layer|floating|not manifold|non[- ]manifold|open edges|collision|"
    r"stability|detached|thin|no extrusion|failed|cannot|can't|unable)", re.I)
_NOISE = re.compile(r"\[trace\]|plubgin|\[debug\]|\[info\]\s*$|Loading|Slicing done", re.I)


# eufyMake's console prints message keys instead of text
KEYS = {
    "stabilityissue": "Stability issue: the part may wobble or come loose while printing (tall, "
                      "thin, a small base or big overhangs). A brim and supports help.",
    "supportneeded": "Parts of the model need supports.",
    "supportsneeded": "Parts of the model need supports.",
    "floating": "Part of the model floats in the air: it needs supports.",
    "outofbed": "The model is outside the bed.",
}


def _plain(ln: str) -> str:
    m = re.search(r"common_slicepopup_(\w+)", ln)
    if m:
        key = m.group(1).lower()
        return KEYS.get(key, f"Slicer warning: {key.replace('_', ' ')}")
    m = re.search(r"Empty layer between (\d+(?:\.\d+)?) and (\d+(?:\.\d+)?)", ln)
    if m:
        return (f"Nothing is printed between {m.group(1)} and {m.group(2)} mm: part of the "
                "model floats in the air and needs supports.")
    return ln


def problems(log: str) -> list[str]:
    """The slicer's errors and warnings, in plain lines (no repeats, no noise)."""
    out: list[str] = []
    for ln in log.splitlines():
        warned = re.match(r"\s*print (?:warning|error):", ln, re.I) is not None
        if "common_slicepopup_" in ln and not warned:
            continue                    # a progress step ("70 => ..._slicing_genera2")
        ln = re.sub(r"^\s*print (?:warning|error):\s*", "", ln.strip(), flags=re.I) \
            if warned else ln
        if "common_slicepopup_" in ln or "Empty layer" in ln:
            ln = _plain(ln)
            if ln not in out:
                out.append(ln)
            continue
        ln = re.sub(r"^\s*\[[\d\-:. ]+\]\s*", "", ln).strip()   # drop time stamps
        ln = re.sub(r"\s*\[0x[0-9a-f]+\]\s*", " ", ln, flags=re.I)
        if not ln or _NOISE.search(ln) or not _PROBLEM.search(ln):
            continue
        ln = re.sub(r"^\[(?:error|warning)\]\s*:?\s*", "", ln, flags=re.I)[:240]
        if ln not in out:
            out.append(ln)
    return out[:8]

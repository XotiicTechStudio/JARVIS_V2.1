"""Procedural geometry for the holographic JARVIS (a male bust made of light strands).

Everything is generated from a few hand-placed contour points (right half, mirrored), so the
figure is original. Output is SVG path data grouped into buckets of equal width/alpha, which
QML draws as a handful of static Shapes (cheap on the GPU).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from functools import lru_cache

W, H = 760.0, 800.0  # canvas with room for glow
CX = W / 2
Y_OFF = 40.0  # figure drawn 40px below the canvas top
Pt = tuple[float, float]

# --- contours (x = offset from the centre line, y = absolute) ----------------------------
SILHOUETTE: list[Pt] = [
    (0, 44), (46, 48), (82, 66), (101, 98), (106, 138),          # hair top
    (99, 168), (100, 196), (95, 228), (87, 258), (77, 278),      # temple, cheekbone, jaw angle
    (60, 300), (63, 338), (68, 366),                             # neck
    (120, 390), (180, 410), (222, 428),                          # trapezius
    (252, 455), (266, 500), (268, 560), (262, 620), (246, 680),  # deltoid, arm (bust cut)
]
HEAD_OUTLINE: list[Pt] = [  # face sides and chin (the hair covers the top)
    (94, 150), (97, 172), (97, 200), (92, 230), (84, 258), (72, 280), (52, 302), (28, 318),
    (0, 324),
]
HAIRLINE: list[Pt] = [(0, 100), (30, 104), (60, 112), (84, 130), (96, 160)]
JAW_INNER: list[Pt] = [(88, 236), (78, 266), (58, 292), (30, 310), (0, 316)]
BROW: list[Pt] = [(10, 172), (34, 164), (60, 166), (80, 174)]
EYE: list[Pt] = [(22, 190), (38, 184), (56, 186), (68, 192)]
CHEEK: list[Pt] = [(86, 196), (70, 222), (52, 246)]
NOSE: list[Pt] = [(6, 180), (10, 214), (14, 240), (6, 250), (0, 252)]
LIPS: list[Pt] = [(0, 278), (14, 278), (24, 279)]
EAR: list[Pt] = [(98, 182), (110, 192), (110, 214), (100, 232)]
COLLAR: list[Pt] = [(12, 408), (60, 414), (120, 406), (186, 422)]
PEC: list[Pt] = [(10, 470), (40, 540), (100, 560), (170, 540), (226, 486)]
STERNUM: list[Pt] = [(0, 410), (2, 480), (4, 560), (6, 630), (8, 690)]
SCM: list[Pt] = [(84, 262), (62, 320), (36, 374), (14, 404)]  # neck muscle, ear to sternum
NECK_CENTRE: list[Pt] = [(0, 318), (2, 360), (4, 404)]
NECK_SIDE: list[Pt] = [(60, 300), (63, 338), (68, 368)]
TORSO_INNER: list[Pt] = [(6, 404), (8, 470), (10, 540), (12, 610), (14, 690)]
TORSO_OUTER: list[Pt] = [
    (68, 366), (150, 398), (215, 425), (250, 462), (262, 530), (256, 610), (240, 690),
]
PEC_FLOW: list[Pt] = [(16, 430), (60, 500), (120, 536), (190, 516), (240, 470)]
DELTOID: list[Pt] = [(196, 430), (238, 452), (258, 492), (262, 540)]


@dataclass(frozen=True)
class Stroke:
    points: tuple[Pt, ...]  # absolute coordinates
    width: float
    alpha: float
    kind: str  # outline | hair | face | fiber


# --- curve helpers --------------------------------------------------------------------------
def catmull_rom(points: list[Pt], per_segment: int = 10) -> list[Pt]:
    if len(points) < 2:
        return list(points)
    pts = [points[0], *points, points[-1]]
    out: list[Pt] = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for j in range(per_segment):
            t = j / per_segment
            t2, t3 = t * t, t * t * t
            out.append(tuple(  # type: ignore[arg-type]
                0.5 * (2 * p1[k] + (-p0[k] + p2[k]) * t
                       + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                       + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)
            ))
    out.append(points[-1])
    return out


def resample(poly: list[Pt], n: int) -> list[Pt]:
    """n points evenly spaced along the polyline."""
    seg = [math.dist(poly[i], poly[i + 1]) for i in range(len(poly) - 1)]
    total = sum(seg) or 1.0
    out, i, acc = [], 0, 0.0
    for k in range(n):
        target = total * k / (n - 1)
        while i < len(seg) - 1 and acc + seg[i] < target:
            acc += seg[i]
            i += 1
        t = 0.0 if seg[i] == 0 else (target - acc) / seg[i]
        t = min(max(t, 0.0), 1.0)
        a, b = poly[i], poly[i + 1]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def normals(poly: list[Pt]) -> list[Pt]:
    out = []
    for i in range(len(poly)):
        a, b = poly[max(i - 1, 0)], poly[min(i + 1, len(poly) - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy) or 1.0
        out.append((-dy / length, dx / length))
    return out


def smooth(points: list[Pt], n: int = 48) -> list[Pt]:
    return resample(catmull_rom(points), n)


# --- strand builders ------------------------------------------------------------------------
def _strands_along(
    rng: random.Random, contour: list[Pt], count: int, spread: float,
    trim: float = 0.15, wave: float = 1.5, n: int = 48,
) -> list[list[Pt]]:
    base = smooth(contour, n)
    norms = normals(base)
    strands = []
    for _ in range(count):
        off = rng.uniform(-spread, spread)
        freq, ph, amp = rng.uniform(2, 6), rng.uniform(0, math.tau), rng.uniform(0, wave)
        pts = []
        for i, ((x, y), (nx, ny)) in enumerate(zip(base, norms, strict=True)):
            d = off + amp * math.sin(freq * i / n * math.tau + ph)
            pts.append((x + nx * d, y + ny * d))
        a = int(rng.uniform(0, trim) * n)
        b = n - int(rng.uniform(0, trim) * n)
        strands.append(pts[a:max(b, a + 3)])
    return strands


def _strands_between(
    rng: random.Random, inner: list[Pt], outer: list[Pt], count: int, n: int = 56,
    u_range: tuple[float, float] = (0.04, 0.96), wave: float = 2.5,
) -> list[list[Pt]]:
    """Fibres that flow between two contours (muscle-like flow lines)."""
    a, b = smooth(inner, n), smooth(outer, n)
    strands = []
    for k in range(count):
        step = (k + rng.uniform(-0.3, 0.3)) / max(count - 1, 1)
        u = u_range[0] + (u_range[1] - u_range[0]) * step
        freq, ph, amp = rng.uniform(1, 3), rng.uniform(0, math.tau), rng.uniform(0, wave)
        pts = []
        for i in range(n):
            x = a[i][0] + (b[i][0] - a[i][0]) * u
            y = a[i][1] + (b[i][1] - a[i][1]) * u
            pts.append((x + amp * math.sin(freq * i / n * math.tau + ph), y))
        start = int(rng.uniform(0, 0.12) * n)
        strands.append(pts[start:])
    return strands


def _hair(rng: random.Random, count: int) -> list[list[Pt]]:
    line = smooth(HAIRLINE, 64)
    strands = []
    for k in range(count):
        sx, sy = line[int((k + rng.random()) / count * (len(line) - 1))]
        lift = rng.uniform(40, 72)
        back = rng.uniform(0.2, 0.65)
        flick = rng.uniform(-10, 14)  # textured, slightly spiky top
        ctrl = [
            (sx, sy),
            (sx * (1 - back * 0.3) + rng.uniform(-4, 4), sy - lift * 0.55),
            (sx * (1 - back) + flick, max(34.0, sy - lift)),
        ]
        strands.append(smooth(ctrl, 18))
    return strands


def _mirror(points: list[Pt], absolute: bool) -> list[Pt]:
    return [(CX - x if absolute else -x, y) for x, y in points]


def build_strokes(seed: int = 7) -> list[Stroke]:
    rng = random.Random(seed)  # noqa: S311 - artwork, not security
    right: list[tuple[list[Pt], float, float, str]] = []

    def add(
        strands: list[list[Pt]], kind: str, w: tuple[float, float], a: tuple[float, float]
    ) -> None:
        for s in strands:
            right.append((s, rng.uniform(*w), rng.uniform(*a), kind))

    add(_strands_along(rng, SILHOUETTE, 8, 5), "outline", (0.6, 1.8), (0.5, 1.0))
    add(_strands_along(rng, HEAD_OUTLINE, 4, 3), "outline", (0.5, 1.2), (0.3, 0.7))
    add(_hair(rng, 46), "hair", (0.5, 1.3), (0.35, 0.95))
    add(_strands_along(rng, HAIRLINE, 4, 3), "hair", (0.5, 1.0), (0.4, 0.8))
    for feature, count in ((BROW, 2), (CHEEK, 2), (NOSE, 2), (LIPS, 1), (EAR, 2),
                           (JAW_INNER, 2)):
        add(_strands_along(rng, feature, count, 1.5, trim=0.1, wave=0.6, n=24), "face",
            (0.4, 0.9), (0.2, 0.5))
    add(_strands_between(rng, NECK_CENTRE, NECK_SIDE, 6, u_range=(0.2, 0.9), wave=1.0),
        "fiber", (0.5, 1.1), (0.3, 0.7))
    add(_strands_along(rng, SCM, 3, 3), "fiber", (0.6, 1.2), (0.4, 0.8))
    add(_strands_between(rng, TORSO_INNER, TORSO_OUTER, 20, wave=6.0), "fiber", (0.4, 1.2),
        (0.2, 0.7))
    add(_strands_along(rng, PEC_FLOW, 9, 26, trim=0.25, wave=5.0), "fiber", (0.4, 1.1),
        (0.25, 0.75))
    for contour, count in ((COLLAR, 4), (PEC, 5), (DELTOID, 4), (STERNUM, 3)):
        add(_strands_along(rng, contour, count, 3), "fiber", (0.6, 1.4), (0.45, 0.95))

    strokes: list[Stroke] = []
    for pts, w, a, kind in right:
        strokes.append(Stroke(tuple((CX + x, y + Y_OFF) for x, y in pts), w, a, kind))
        # mirrored half, with a touch of jitter so it isn't perfectly symmetrical
        jit = rng.uniform(-0.8, 0.8)
        strokes.append(Stroke(tuple((CX - x + jit, y + Y_OFF) for x, y in pts), w, a, kind))
    return strokes


def silhouette_path() -> str:
    right = smooth(SILHOUETTE, 80)
    left = list(reversed(_mirror(right, absolute=False)))
    pts = [(CX + x, y + Y_OFF) for x, y in right] + [(CX + x, y + Y_OFF) for x, y in left]
    return "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts) + " Z"


_WIDTHS = (0.6, 1.0, 1.6)
_ALPHAS = (0.08, 0.18, 0.35, 0.6, 0.9)
FADE_START, FADE_END = 600.0, 745.0  # canvas y where the bust dissolves


def _fade(y: float) -> float:
    if y <= FADE_START:
        return 1.0
    return max(0.0, 1.0 - (y - FADE_START) / (FADE_END - FADE_START)) ** 1.5


def _pieces(stroke: Stroke) -> list[tuple[tuple[Pt, ...], float]]:
    """Split a stroke into runs of near-equal fade so the bottom dissolves smoothly."""
    out: list[tuple[tuple[Pt, ...], float]] = []
    pts = stroke.points
    run: list[Pt] = [pts[0]]
    level = _nearest(stroke.alpha * _fade(pts[0][1]), _ALPHAS)
    for pt in pts[1:]:
        lv = _nearest(stroke.alpha * _fade(pt[1]), _ALPHAS)
        run.append(pt)
        if lv != level:
            out.append((tuple(run), level))
            run, level = [pt], lv
    if len(run) > 1:
        out.append((tuple(run), level))
    return [(r, a) for r, a in out if stroke.alpha * _fade(r[0][1]) > 0.04]


def _nearest(value: float, levels: tuple[float, ...]) -> float:
    return min(levels, key=lambda v: abs(v - value))


@lru_cache(maxsize=1)
def avatar_buckets(seed: int = 7) -> tuple[dict[str, object], ...]:
    """Strokes grouped by (kind, width, alpha) into SVG path strings for QML."""
    groups: dict[tuple[str, float, float], list[str]] = {}
    for s in build_strokes(seed):
        for pts, alpha in _pieces(s):
            key = (s.kind, _nearest(s.width, _WIDTHS), alpha)
            d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
            groups.setdefault(key, []).append(d)
    return tuple(
        {"kind": k, "width": w, "alpha": a, "d": " ".join(ds)}
        for (k, w, a), ds in sorted(groups.items())
    )

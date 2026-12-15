"""The build plate: models placed on the M5's bed (235 x 235 x 250 mm by default), with move,
rotate, scale, mirror, duplicate, arrange, undo/redo and honest fit checks.

Bed coordinates in mm: x to the right, y to the back, z up; (0, 0) is the front-left corner.
Each item keeps its original triangles; rotation and scale are applied in world axes, then the
shape is re-centred on its footprint and dropped onto the bed (lowest point at z = 0).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

GAP_MM = 6.0          # space left between parts when arranging
UNDO_LIMIT = 100
MIN_SCALE, MAX_SCALE = 0.01, 100.0


@dataclass
class Item:
    id: int
    name: str
    source: str
    base: np.ndarray                     # (n, 3, 3) original triangles (shared, never changed)
    rot: np.ndarray = field(default_factory=lambda: np.eye(3))
    scale: np.ndarray = field(default_factory=lambda: np.ones(3))   # negative = mirrored
    x: float = 0.0                       # footprint centre on the bed
    y: float = 0.0
    _cache_key: tuple[float, ...] = ()
    _cache: np.ndarray | None = None

    def matrix(self) -> np.ndarray:
        return np.diag(self.scale) @ self.rot

    def shaped(self) -> np.ndarray:
        """Rotated and scaled, footprint centred on (0, 0), lowest point at z = 0."""
        key = tuple(self.rot.ravel()) + tuple(self.scale)
        if self._cache is None or key != self._cache_key:
            t = self.base @ self.matrix().T
            lo, hi = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
            t = t - np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
            self._cache, self._cache_key = t, key
        return self._cache

    def size(self) -> tuple[float, float, float]:
        s = self.shaped().reshape(-1, 3)
        d = s.max(0) - s.min(0)
        return float(d[0]), float(d[1]), float(d[2])

    def bounds(self) -> tuple[float, float, float, float, float]:
        """(x0, y0, x1, y1, height) on the bed."""
        w, d, h = self.size()
        return self.x - w / 2, self.y - d / 2, self.x + w / 2, self.y + d / 2, h

    def world(self) -> np.ndarray:
        return self.shaped() + np.array([self.x, self.y, 0.0])

    def mirrored(self) -> bool:
        return bool(np.prod(np.sign(self.scale)) < 0)


def _rotation(axis: str, deg: float) -> np.ndarray:
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    # snap tiny float noise so 90-degree turns stay exact
    c, s = (round(v) if abs(v - round(v)) < 1e-12 else v for v in (c, s))
    return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]),
            "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]),
            "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]


Snapshot = tuple[int, list[tuple[int, str, str, np.ndarray, np.ndarray, np.ndarray, float, float]]]


class Plate:
    def __init__(self, bed: tuple[float, float, float] = (235.0, 235.0, 250.0)) -> None:
        self.bed = bed
        self.items: list[Item] = []
        self._next = 1
        self._undo: list[Snapshot] = []
        self._redo: list[Snapshot] = []

    # ---- undo / redo ----
    def _snap(self) -> Snapshot:
        return self._next, [(i.id, i.name, i.source, i.base, i.rot.copy(), i.scale.copy(),
                             i.x, i.y) for i in self.items]

    def _restore(self, s: Snapshot) -> None:
        self._next = s[0]
        self.items = [Item(a, n, src, b, r.copy(), sc.copy(), x, y)
                      for a, n, src, b, r, sc, x, y in s[1]]

    def checkpoint(self) -> None:
        """Call before a change: it becomes one undo step."""
        self._undo.append(self._snap())
        del self._undo[:-UNDO_LIMIT]
        self._redo.clear()

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self._snap())
        self._restore(self._undo.pop())
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self._snap())
        self._restore(self._redo.pop())
        return True

    # ---- lookups ----
    def get(self, item_id: int) -> Item:
        for i in self.items:
            if i.id == item_id:
                return i
        raise KeyError(f"no model {item_id} on the plate")

    # ---- changes (each one is an undo step) ----
    def add(self, tris: np.ndarray, name: str, source: str = "") -> Item:
        self.checkpoint()
        it = Item(self._next, name, source, tris)
        self._next += 1
        it.x, it.y = self._free_spot(it)
        self.items.append(it)
        return it

    def move(self, item_id: int, x: float, y: float, record: bool = True) -> None:
        if not (np.isfinite(x) and np.isfinite(y)):
            raise ValueError("position must be a number")
        it = self.get(item_id)
        if record:
            self.checkpoint()
        w, d, _ = self.bed
        it.x = float(np.clip(x, -w, 2 * w))  # may hang off the bed (warned), not fly away
        it.y = float(np.clip(y, -d, 2 * d))

    def rotate(self, item_id: int, axis: str, deg: float) -> None:
        if axis not in ("x", "y", "z") or not np.isfinite(deg):
            raise ValueError("rotate needs axis x, y or z and a number of degrees")
        it = self.get(item_id)
        self.checkpoint()
        it.rot = _rotation(axis, deg) @ it.rot

    def set_scale(self, item_id: int, factors: tuple[float, float, float]) -> None:
        """Absolute scale per world axis (1 = original size), mirroring kept."""
        f = np.array(factors, dtype=float)
        bad = f.shape != (3,) or not np.isfinite(f).all()
        if bad or (f < MIN_SCALE).any() or (f > MAX_SCALE).any():
            raise ValueError(f"scale must be between {MIN_SCALE * 100:g} % and "
                             f"{MAX_SCALE * 100:g} %")
        it = self.get(item_id)
        self.checkpoint()
        it.scale = np.sign(it.scale) * f

    def mirror(self, item_id: int, axis: str) -> None:
        if axis not in ("x", "y", "z"):
            raise ValueError("mirror needs axis x, y or z")
        it = self.get(item_id)
        self.checkpoint()
        it.scale[" xyz".index(axis) - 1] *= -1

    def duplicate(self, item_id: int) -> Item:
        src = self.get(item_id)
        self.checkpoint()
        it = Item(self._next, src.name, src.source, src.base, src.rot.copy(), src.scale.copy())
        self._next += 1
        it.x, it.y = self._free_spot(it)
        self.items.append(it)
        return it

    def remove(self, item_id: int) -> None:
        it = self.get(item_id)
        self.checkpoint()
        self.items.remove(it)

    def clear(self) -> None:
        if self.items:
            self.checkpoint()
            self.items = []

    def arrange(self) -> bool:
        """Packs everything in rows from the front-left, biggest first. True if all fit."""
        if not self.items:
            return True
        self.checkpoint()
        return self._pack(self.items)

    # ---- checks ----
    def warnings(self) -> dict[int, list[str]]:
        w, d, h = self.bed
        out: dict[int, list[str]] = {}
        for it in self.items:
            x0, y0, x1, y1, ht = it.bounds()
            msgs = []
            if x0 < -1e-6 or y0 < -1e-6 or x1 > w + 1e-6 or y1 > d + 1e-6:
                sw, sd, _ = it.size()
                if sw > w + 1e-6 or sd > d + 1e-6:
                    msgs.append(f"bigger than the bed ({sw:.0f} x {sd:.0f} mm, "
                                f"bed {w:.0f} x {d:.0f})")
                else:
                    msgs.append("hangs off the bed - move it in or press Arrange")
            if ht > h + 1e-6:
                msgs.append(f"too tall: {ht:.0f} mm, the M5 prints up to {h:.0f} mm")
            for o in self.items:
                if o is not it and _overlap(it.bounds(), o.bounds()):
                    msgs.append(f"overlaps {o.name}")
                    break
            if msgs:
                out[it.id] = msgs
        return out

    # ---- helpers ----
    def _free_spot(self, it: Item) -> tuple[float, float]:
        w, d, _ = self.bed
        sw, sd, _ = it.size()
        others = [o.bounds() for o in self.items if o is not it]
        step = 5.0
        cands = [(w / 2, d / 2)]
        for yy in np.arange(sd / 2, d - sd / 2 + 1e-9, step):
            for xx in np.arange(sw / 2, w - sw / 2 + 1e-9, step):
                cands.append((float(xx), float(yy)))
        cands.sort(key=lambda p: (p[0] - w / 2) ** 2 + (p[1] - d / 2) ** 2)
        for cx, cy in cands:
            b = (cx - sw / 2 - GAP_MM / 2, cy - sd / 2 - GAP_MM / 2,
                 cx + sw / 2 + GAP_MM / 2, cy + sd / 2 + GAP_MM / 2, 0.0)
            if not any(_overlap(b, o) for o in others):
                return cx, cy
        return w / 2, d / 2   # nowhere free: centre it, the warning says it overlaps

    def _pack(self, items: list[Item]) -> bool:
        w, d, _ = self.bed
        order = sorted(items, key=lambda i: (-i.size()[1], -i.size()[0]))
        x = y = 0.0
        row = 0.0
        fits = True
        for it in order:
            sw, sd, _ = it.size()
            if x > 0 and x + sw > w:
                x, y = 0.0, y + row + GAP_MM
                row = 0.0
            it.x, it.y = x + sw / 2, y + sd / 2
            if x + sw > w + 1e-6 or y + sd > d + 1e-6:
                fits = False
            x += sw + GAP_MM
            row = max(row, sd)
        # centre the whole group on the bed
        xs = [i.bounds() for i in order]
        gx0, gy0 = min(b[0] for b in xs), min(b[1] for b in xs)
        gx1, gy1 = max(b[2] for b in xs), max(b[3] for b in xs)
        dx, dy = (w - (gx1 - gx0)) / 2 - gx0, (d - (gy1 - gy0)) / 2 - gy0
        if gx1 - gx0 <= w and gy1 - gy0 <= d:
            for it in order:
                it.x += dx
                it.y += dy
        return fits


def _overlap(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    e = 1e-6
    return a[0] < b[2] - e and b[0] < a[2] - e and a[1] < b[3] - e and b[1] < a[3] - e

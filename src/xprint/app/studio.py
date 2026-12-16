"""XPRINT Studio's Python side: the plate (core.plate) for QML, and the Qt Quick 3D geometry
that draws each model, the bed grid and the build volume.

Scene axes: Qt Quick 3D is Y-up, so bed (x, y, z) mm -> scene (x - w/2, z, d/2 - y): the bed's
centre is the scene origin and the front edge (bed y = 0) faces the camera.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import numpy as np
from PySide6.QtCore import Property, QByteArray, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QVector3D
from PySide6.QtQml import QmlElement
from PySide6.QtQuick3D import QQuick3DGeometry, QQuick3DObject

from xprint.core import meshio
from xprint.core.plate import Plate

QML_IMPORT_NAME = "XPrint.Studio"
QML_IMPORT_MAJOR_VERSION = 1

SEM = QQuick3DGeometry.Attribute.Semantic
F32 = QQuick3DGeometry.Attribute.ComponentType.F32Type

# the plate the geometries draw (one Studio per app)
_PLATE: Plate | None = None


def to_scene(v: np.ndarray) -> np.ndarray:
    """Bed-local (x, y, z) -> scene (x, z, -y), for points already centred on the item."""
    return np.stack([v[..., 0], v[..., 2], -v[..., 1]], axis=-1)


def mesh_bytes(tris: np.ndarray) -> tuple[bytes, np.ndarray, np.ndarray]:
    """Interleaved position + flat normal (float32) for triangles in scene space."""
    t = tris.astype(np.float32)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.divide(n, ln, out=np.zeros_like(n), where=ln > 0)
    out = np.empty((len(t), 3, 6), dtype=np.float32)
    out[:, :, :3] = t
    out[:, :, 3:] = n[:, None, :]
    flat = t.reshape(-1, 3)
    return out.tobytes(), flat.min(0), flat.max(0)


@QmlElement
class MeshGeometry(QQuick3DGeometry):
    """One plate item's shape (rotated/scaled, centred); QML positions it."""

    itemIdChanged = Signal()
    revisionChanged = Signal()

    def __init__(self, parent: QQuick3DObject | None = None) -> None:
        super().__init__(parent)
        self._id = 0
        self._rev = 0

    @Property(int, notify=itemIdChanged)
    def itemId(self) -> int:  # noqa: N802
        return self._id

    @itemId.setter  # type: ignore[no-redef]
    def itemId(self, v: int) -> None:  # noqa: N802
        if v != self._id:
            self._id = v
            self.itemIdChanged.emit()
            self._build()

    @Property(int, notify=revisionChanged)
    def revision(self) -> int:
        return self._rev

    @revision.setter  # type: ignore[no-redef]
    def revision(self, v: int) -> None:
        if v != self._rev:
            self._rev = v
            self.revisionChanged.emit()
            self._build()

    def _build(self) -> None:
        if _PLATE is None or not self._id:
            return
        try:
            it = _PLATE.get(self._id)
        except KeyError:
            return
        tris = to_scene(it.shaped())
        if it.mirrored():  # keep faces pointing outwards after a mirror
            tris = tris[:, ::-1]
        data, lo, hi = mesh_bytes(tris)
        self.clear()
        self.setStride(24)
        self.setVertexData(QByteArray(data))
        self.setPrimitiveType(QQuick3DGeometry.PrimitiveType.Triangles)
        self.addAttribute(SEM.PositionSemantic, 0,
                          F32)
        self.addAttribute(SEM.NormalSemantic, 12,
                          F32)
        self.setBounds(QVector3D(*map(float, lo)), QVector3D(*map(float, hi)))
        self.update()


@QmlElement
class BedGeometry(QQuick3DGeometry):
    """Lines: kind 'grid' = 10 mm grid on the bed, 'volume' = the build volume's edges."""

    kindChanged = Signal()
    bedChanged = Signal()

    def __init__(self, parent: QQuick3DObject | None = None) -> None:
        super().__init__(parent)
        self._kind = "grid"
        self._bed = [235.0, 235.0, 250.0]

    @Property(str, notify=kindChanged)
    def kind(self) -> str:
        return self._kind

    @kind.setter  # type: ignore[no-redef]
    def kind(self, v: str) -> None:
        self._kind = v
        self.kindChanged.emit()
        self._build()

    @Property(list, notify=bedChanged)
    def bed(self) -> list[float]:
        return self._bed

    @bed.setter  # type: ignore[no-redef]
    def bed(self, v: list[float]) -> None:
        self._bed = [float(x) for x in v][:3]
        self.bedChanged.emit()
        self._build()

    def _build(self) -> None:
        w, d, h = self._bed
        segs: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []
        if self._kind == "grid":
            for x in np.arange(0, w + 1e-6, 10.0):
                segs.append(((x, 0, 0), (x, d, 0)))
            for y in np.arange(0, d + 1e-6, 10.0):
                segs.append(((0, y, 0), (w, y, 0)))
        else:
            c = [(0, 0), (w, 0), (w, d), (0, d)]
            for i in range(4):
                a, b = c[i], c[(i + 1) % 4]
                segs.append(((a[0], a[1], h), (b[0], b[1], h)))
                segs.append(((a[0], a[1], 0), (a[0], a[1], h)))
        p = np.array(segs, dtype=np.float32).reshape(-1, 3)
        p = p - np.array([w / 2, d / 2, 0], dtype=np.float32)
        s = to_scene(p).astype(np.float32)
        self.clear()
        self.setStride(12)
        self.setVertexData(QByteArray(s.tobytes()))
        self.setPrimitiveType(QQuick3DGeometry.PrimitiveType.Lines)
        self.addAttribute(SEM.PositionSemantic, 0,
                          F32)
        self.setBounds(QVector3D(*map(float, s.min(0))), QVector3D(*map(float, s.max(0))))
        self.update()


class Studio(QObject):
    """What the Studio page sees and does."""

    changed = Signal()
    busyChanged = Signal()
    message = Signal(str)
    _loaded = Signal(object, object)

    def __init__(self, bed: tuple[float, float, float] = (235.0, 235.0, 250.0)) -> None:
        super().__init__()
        global _PLATE
        self.plate = Plate(bed)
        _PLATE = self.plate
        self._sel = 0
        self._busy = 0
        self._revs: dict[int, int] = {}
        self._dragging = False
        self._loaded.connect(self._add_loaded)

    # ---- properties ----
    @Property(list, notify=changed)
    def bed(self) -> list[float]:
        return list(self.plate.bed)

    @Property(list, notify=changed)
    def items(self) -> list[dict[str, Any]]:
        warn = self.plate.warnings()
        out = []
        for it in self.plate.items:
            w, d, h = it.size()
            out.append({"id": it.id, "name": it.name, "x": it.x, "y": it.y,
                        "w": w, "d": d, "h": h, "rev": self._revs.get(it.id, 0),
                        "tris": len(it.base), "warnings": warn.get(it.id, []),
                        "scale": [abs(float(s)) * 100 for s in it.scale]})
        return out

    @Property(int, notify=changed)
    def selected(self) -> int:
        return self._sel

    @Property(bool, notify=changed)
    def canUndo(self) -> bool:  # noqa: N802
        return self.plate.can_undo()

    @Property(bool, notify=changed)
    def canRedo(self) -> bool:  # noqa: N802
        return self.plate.can_redo()

    @Property(int, notify=changed)
    def warningCount(self) -> int:  # noqa: N802
        return len(self.plate.warnings())

    @Property(bool, notify=busyChanged)
    def busy(self) -> bool:
        return self._busy > 0

    # ---- import ----
    @Slot(list)
    def importUrls(self, urls: list[Any]) -> None:  # noqa: N802
        paths = []
        for u in urls:
            q = u if isinstance(u, QUrl) else QUrl(str(u))
            p = Path(q.toLocalFile() if q.isLocalFile() else str(u))
            paths.append(p)
        self.importPaths([str(p) for p in paths])

    @Slot(list)
    def importPaths(self, paths: list[str]) -> None:  # noqa: N802
        if not paths:
            return
        self._busy += 1
        self.busyChanged.emit()

        def work() -> None:
            ok: list[tuple[str, str, np.ndarray]] = []
            bad: list[str] = []
            for s in paths:
                p = Path(s)
                try:
                    ok.append((p.stem, str(p), meshio.load(p)))
                except meshio.MeshError as e:
                    bad.append(str(e))
            self._loaded.emit(ok, bad)

        threading.Thread(target=work, name="xprint-import", daemon=True).start()

    def _add_loaded(self, ok: list[tuple[str, str, np.ndarray]], bad: list[str]) -> None:
        for name, src, tris in ok:
            it = self.plate.add(tris, name, src)
            self._sel = it.id
        self._busy -= 1
        self.busyChanged.emit()
        self.changed.emit()
        if bad:
            self.message.emit("; ".join(bad))
        elif ok:
            self.message.emit(f"Added {', '.join(n for n, _, _ in ok)}")

    # ---- editing ----
    def _do(self, fn: Any, *args: Any, reshaped: bool = False) -> None:
        try:
            fn(*args)
        except (ValueError, KeyError) as e:
            self.message.emit(str(e))
            return
        if reshaped:
            for it in self.plate.items:
                self._revs[it.id] = self._revs.get(it.id, 0) + 1
        self.changed.emit()

    @Slot(int)
    def select(self, item_id: int) -> None:
        self._sel = item_id if any(i.id == item_id for i in self.plate.items) else 0
        self.changed.emit()

    @Slot()
    def beginDrag(self) -> None:  # noqa: N802
        if self._sel and not self._dragging:
            self.plate.checkpoint()
            self._dragging = True

    @Slot(float, float)
    def dragTo(self, x: float, y: float) -> None:  # noqa: N802
        if self._sel and self._dragging:
            self._do(self.plate.move, self._sel, x, y, False)

    @Slot()
    def endDrag(self) -> None:  # noqa: N802
        self._dragging = False
        self.changed.emit()

    @Slot(float, float)
    def moveTo(self, x: float, y: float) -> None:  # noqa: N802
        if self._sel:
            self._do(self.plate.move, self._sel, x, y)

    @Slot(str, float)
    def rotate(self, axis: str, deg: float) -> None:
        if self._sel:
            self._do(self.plate.rotate, self._sel, axis, deg, reshaped=True)

    @Slot(str)
    def mirror(self, axis: str) -> None:
        if self._sel:
            self._do(self.plate.mirror, self._sel, axis, reshaped=True)

    @Slot(float)
    def scaleAll(self, percent: float) -> None:  # noqa: N802
        if self._sel:
            f = percent / 100
            self._do(self.plate.set_scale, self._sel, (f, f, f), reshaped=True)

    @Slot(str, float)
    def scaleAxis(self, axis: str, percent: float) -> None:  # noqa: N802
        if self._sel and axis in ("x", "y", "z"):
            s = [abs(float(v)) for v in self.plate.get(self._sel).scale]
            s["xyz".index(axis)] = percent / 100
            self._do(self.plate.set_scale, self._sel, tuple(s), reshaped=True)

    @Slot()
    def duplicate(self) -> None:
        if self._sel:
            try:
                self._sel = self.plate.duplicate(self._sel).id
            except KeyError as e:
                self.message.emit(str(e))
            self.changed.emit()

    @Slot()
    def remove(self) -> None:
        if self._sel:
            self._do(self.plate.remove, self._sel)
            self._sel = 0
            self.changed.emit()

    @Slot()
    def arrange(self) -> None:
        if not self.plate.arrange():
            self.message.emit("Not everything fits on one plate - remove or shrink something")
        self.changed.emit()

    @Slot()
    def undo(self) -> None:
        if self.plate.undo():
            self._after_history()

    @Slot()
    def redo(self) -> None:
        if self.plate.redo():
            self._after_history()

    def _after_history(self) -> None:
        if not any(i.id == self._sel for i in self.plate.items):
            self._sel = 0
        for it in self.plate.items:
            self._revs[it.id] = self._revs.get(it.id, 0) + 1
        self.changed.emit()

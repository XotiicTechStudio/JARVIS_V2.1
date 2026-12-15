"""XPRINT phase 2: model import (STL / OBJ / 3MF) and the build plate."""

from __future__ import annotations

import zipfile
from pathlib import Path

import numpy as np
import pytest

from jarvis.making.printcheck import box, write_stl
from xprint.core import meshio
from xprint.core.plate import Plate

NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def cube(size: float = 20.0) -> np.ndarray:
    return box(0, 0, 0, size, size, size)


def three_mf(path: Path, body: str) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("3D/3dmodel.model", f'<?xml version="1.0"?><model xmlns="{NS}">{body}</model>')
    return path


TRI_OBJ = ('<resources><object id="1"><mesh><vertices><vertex x="0" y="0" z="0"/>'
           '<vertex x="10" y="0" z="0"/><vertex x="0" y="10" z="0"/></vertices>'
           '<triangles><triangle v1="0" v2="1" v3="2"/></triangles></mesh></object>')


# ---- import ----
def test_stl_round_trip(tmp_path: Path) -> None:
    write_stl(cube(), tmp_path / "c.stl")
    t = meshio.load(tmp_path / "c.stl")
    assert t.shape == (12, 3, 3) and t.max() == pytest.approx(20)


def test_obj_quads_and_negative_indices(tmp_path: Path) -> None:
    p = tmp_path / "q.obj"
    p.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1/1 2/2 3/3 4/4\nf -4 -3 -2\n")
    t = meshio.load(p)
    assert t.shape == (3, 3, 3)


def test_obj_bad_index(tmp_path: Path) -> None:
    p = tmp_path / "b.obj"
    p.write_text("v 0 0 0\nf 1 2 3\n")
    with pytest.raises(meshio.MeshError):
        meshio.load(p)


def test_3mf_with_build_transform(tmp_path: Path) -> None:
    p = three_mf(tmp_path / "t.3mf", TRI_OBJ + '</resources><build><item objectid="1" '
                 'transform="1 0 0 0 1 0 0 0 1 5 6 7"/></build>')
    t = meshio.load(p)
    assert t.shape == (1, 3, 3)
    assert t[0, 0].tolist() == [5, 6, 7]


def test_3mf_components(tmp_path: Path) -> None:
    body = (TRI_OBJ + '<object id="2"><components><component objectid="1" '
            'transform="2 0 0 0 2 0 0 0 2 0 0 0"/><component objectid="1"/></components></object>'
            '</resources><build><item objectid="2"/></build>')
    t = meshio.load(three_mf(tmp_path / "c.3mf", body))
    assert t.shape == (2, 3, 3) and t.max() == 20


def test_3mf_refuses_entities(tmp_path: Path) -> None:
    p = tmp_path / "e.3mf"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("3D/3dmodel.model", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]>'
                   f'<model xmlns="{NS}"/>')
    with pytest.raises(meshio.MeshError, match="entities"):
        meshio.load(p)


@pytest.mark.parametrize("name,data", [("x.txt", b"hello"), ("bad.stl", b"garbage"),
                                       ("bad.3mf", b"not a zip")])
def test_bad_files_are_refused(tmp_path: Path, name: str, data: bytes) -> None:
    p = tmp_path / name
    p.write_bytes(data)
    with pytest.raises(meshio.MeshError):
        meshio.load(p)


def test_nan_is_refused() -> None:
    t = cube()
    t[0, 0, 0] = np.nan
    with pytest.raises(meshio.MeshError):
        meshio.checked(t, "x")


# ---- plate ----
def test_add_centres_and_drops_to_bed() -> None:
    p = Plate()
    it = p.add(cube() + 50, "c")
    assert (it.x, it.y) == (117.5, 117.5)
    w = it.world().reshape(-1, 3)
    assert w[:, 2].min() == pytest.approx(0)
    assert w[:, 0].min() == pytest.approx(107.5)


def test_second_part_does_not_overlap() -> None:
    p = Plate()
    p.add(cube(), "a")
    p.add(cube(), "b")
    assert p.warnings() == {}


def test_rotate_keeps_it_on_the_bed() -> None:
    p = Plate()
    it = p.add(box(0, 0, 0, 40, 10, 5), "bar")
    p.rotate(it.id, "y", 90)
    w, d, h = it.size()
    assert (round(w), round(d), round(h)) == (5, 10, 40)
    assert it.world()[..., 2].min() == pytest.approx(0)


def test_scale_and_mirror() -> None:
    p = Plate()
    it = p.add(cube(), "c")
    p.set_scale(it.id, (2, 1, 0.5))
    assert [round(v) for v in it.size()] == [40, 20, 10]
    p.mirror(it.id, "x")
    assert it.mirrored() and [round(v) for v in it.size()] == [40, 20, 10]
    p.set_scale(it.id, (1, 1, 1))
    assert it.mirrored()  # mirroring survives a rescale
    with pytest.raises(ValueError):
        p.set_scale(it.id, (0, 1, 1))


def test_warnings_off_bed_too_tall_overlap() -> None:
    p = Plate()
    a = p.add(cube(), "a")
    p.move(a.id, 230, 100)
    assert "hangs off" in p.warnings()[a.id][0]
    tall = p.add(box(0, 0, 0, 10, 10, 300), "tall")
    assert any("too tall" in m for m in p.warnings()[tall.id])
    big = p.add(box(0, 0, 0, 300, 10, 10), "big")
    assert any("bigger than the bed" in m for m in p.warnings()[big.id])
    b = p.add(cube(), "b")
    p.move(b.id, a.x, a.y)
    assert any("overlaps" in m for m in p.warnings()[b.id])


def test_arrange_fits_many() -> None:
    p = Plate()
    for k in range(12):
        p.add(cube(30), f"c{k}")
    for it in p.items:
        p.move(it.id, 117.5, 117.5)
    assert p.arrange()
    assert p.warnings() == {}


def test_arrange_reports_too_many() -> None:
    p = Plate()
    for k in range(40):
        p.add(cube(50), f"c{k}")
    assert not p.arrange()


def test_undo_redo_and_duplicate() -> None:
    p = Plate()
    it = p.add(cube(), "c")
    p.move(it.id, 50, 60)
    d = p.duplicate(it.id)
    assert len(p.items) == 2 and d.id != it.id and d.name == "c"
    assert p.undo() and len(p.items) == 1
    assert (p.items[0].x, p.items[0].y) == (50, 60)
    assert p.undo() and (p.items[0].x, p.items[0].y) == (117.5, 117.5)
    assert p.redo() and (p.items[0].x, p.items[0].y) == (50, 60)
    p.remove(p.items[0].id)
    assert p.items == [] and not p.can_redo()
    assert p.undo() and len(p.items) == 1


def test_bad_inputs() -> None:
    p = Plate()
    it = p.add(cube(), "c")
    with pytest.raises(ValueError):
        p.rotate(it.id, "w", 90)
    with pytest.raises(ValueError):
        p.move(it.id, float("nan"), 0)
    with pytest.raises(KeyError):
        p.get(999)


# ---- the QML side ----
def test_studio_bridge(qtbot: object, tmp_path: Path) -> None:
    from xprint.app.studio import Studio, to_scene

    write_stl(cube(), tmp_path / "c.stl")
    (tmp_path / "bad.stl").write_bytes(b"nope")
    s = Studio()
    msgs: list[str] = []
    s.message.connect(msgs.append)
    s.importPaths([str(tmp_path / "c.stl"), str(tmp_path / "bad.stl")])
    qtbot.waitUntil(lambda: not s.busy, timeout=5000)  # type: ignore[attr-defined]
    assert len(s.items) == 1 and s.selected == s.items[0]["id"]
    assert "can't be read" in msgs[-1]
    s.rotate("z", 45)
    s.scaleAll(50)
    assert s.items[0]["scale"] == [50, 50, 50]
    s.beginDrag()
    s.dragTo(40, 40)
    s.dragTo(41, 42)
    s.endDrag()
    assert (s.items[0]["x"], s.items[0]["y"]) == (41, 42)
    s.undo()  # one step for the whole drag
    assert (s.items[0]["x"], s.items[0]["y"]) == (117.5, 117.5)
    assert to_scene(np.array([1.0, 2.0, 3.0])).tolist() == [1, 3, -2]

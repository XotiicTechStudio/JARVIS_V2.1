"""Before slicing: does it fit, does it need supports or a brim; easy-to-remove settings; the
slicer's warnings in plain words; the user's saved slicer settings."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from jarvis.making import printcheck as pc
from jarvis.making import slicer
from jarvis.tools.modeling import slice_words


def test_stl_round_trip_binary_and_text(tmp_path: Path):
    tris = pc.box(0, 0, 0, 10, 20, 30)
    pc.write_stl(tris, tmp_path / "b.stl")
    assert np.allclose(pc.read_stl(tmp_path / "b.stl"), tris)
    text = "solid x\n" + "".join(
        "facet normal 0 0 0\nouter loop\n" + "".join(f"vertex {a} {b} {c}\n" for a, b, c in t)
        + "endloop\nendfacet\n" for t in tris) + "endsolid x\n"
    (tmp_path / "t.stl").write_text(text)
    assert np.allclose(pc.read_stl(tmp_path / "t.stl"), tris)
    (tmp_path / "bad.stl").write_text("hello")
    with pytest.raises(ValueError):
        pc.read_stl(tmp_path / "bad.stl")


def test_what_each_shape_needs():
    plate = pc.check(pc.box(0, 0, 0, 80, 80, 4))
    assert plate.fits and not plate.supports and not plate.brim
    pillar = pc.check(pc.box(0, 0, 0, 6, 6, 60))
    assert pillar.fits and pillar.brim and not pillar.supports
    ledge = pc.check(np.concatenate([pc.box(0, 0, 0, 10, 10, 30), pc.box(0, 0, 30, 50, 10, 34)]))
    assert ledge.supports and 300 <= ledge.overhang_mm2 <= 400   # the part past the post
    nub = pc.check(np.concatenate([pc.box(0, 0, 0, 40, 40, 10), pc.box(0, 0, 10, 41, 40, 12)]))
    assert not nub.supports        # a 1 mm lip bridges fine
    s = ledge.settings()
    assert s["support_material"] == "1" and s["brim_width"] == "5"
    assert float(s["support_material_contact_distance"]) > 0.2   # comes off by hand
    assert float(s["brim_separation"]) > 0.1


def test_too_big_is_refused_with_how_much_and_what_would_fit():
    wide = pc.check(pc.box(0, 0, 0, 300, 40, 10))
    assert not wide.fits and "by 65 mm" in wide.why_not and "Scaled to 78 %" in wide.why_not
    tall = pc.check(pc.box(0, 0, 0, 20, 30, 220), bed=(235, 235, 200))
    assert not tall.fits and "taller" in tall.why_not and "on its side" in tall.why_not
    huge = pc.check(pc.box(0, 0, 0, 20, 30, 260))           # too tall even lying down
    assert "Scaled to" in huge.why_not
    assert pc.check(pc.box(0, 0, 0, 235, 235, 5)).fits     # the whole 235 x 235 bed
    assert not pc.check(pc.box(0, 0, 0, 236, 10, 5)).fits
    rail = pc.check(pc.box(0, 0, 0, 229, 4, 30))            # needs a brim, little room
    assert rail.brim and rail.brim_mm == 3 and rail.settings()["brim_width"] == "3"
    edge = pc.check(pc.box(0, 0, 0, 234, 4, 30))            # no room for one
    assert not edge.brim and "no room" in " ".join(edge.notes)
    assert pc.bed_of({"bed_shape": "0x0,220x0,220x220,0x220", "max_print_height": "250"}) == (
        220, 220, 250)


def test_slicer_warnings_in_plain_words_and_no_progress_noise():
    log = """70 => common_slicepopup_slicing_genera2
69 => Alert if supports needed
print warning: common_slicepopup_stabilityissue
print warning: Empty layer between 4.94 and 10.14.
[trace] plubgin noise
The print is taller than the maximum allowed height. You might want to reduce it."""
    said = pc.problems(log)
    assert said[0].startswith("Stability issue")
    assert "between 4.94 and 10.14 mm" in said[1] and "supports" in said[1]
    assert "taller than the maximum" in said[2] and len(said) == 3


class Prof:
    """Profiles stand-in: one flat preset."""

    engine = type("E", (), {"name": "eufyMake Studio 3D"})()

    def match(self, kind: str, want: str | None) -> str:
        return f"{kind} preset"

    def resolve(self, kind: str, name: str) -> dict[str, str]:
        return {"printer": {"bed_shape": "0x0,235x0,235x235,0x235"},
                "print": {"support_material": "0", "brim_width": "8", "fill_density": "15%",
                          "brim_separation": "0.1", "start_gcode": "G28"},
                "filament": {"temperature": "210"}}[kind]


def test_setting_order_preset_auto_saved_then_the_request():
    auto = {"support_material": "1", "brim_width": "0", "brim_separation": "0.2",
            "not_in_this_slicer": "1"}
    cfg, _ = slicer.config(Prof(), auto=auto)  # type: ignore[arg-type]
    assert cfg["support_material"] == "1" and cfg["brim_width"] == "0"
    assert "not_in_this_slicer" not in cfg
    cfg, _ = slicer.config(Prof(), auto=auto,  # type: ignore[arg-type]
                           saved={"brim_separation": "0.3", "fill_density": "20%"})
    assert cfg["brim_separation"] == "0.3" and cfg["fill_density"] == "20%"
    cfg, _ = slicer.config(Prof(), auto=auto, saved={"fill_density": "20%"},  # type: ignore
                           supports=False, infill=40)
    assert cfg["support_material"] == "0" and cfg["fill_density"] == "40%"
    with pytest.raises(slicer.SliceFailed):
        slicer.config(Prof(), saved={"start_gcode": "M112"})  # type: ignore[arg-type]


def test_saved_settings_are_checked_and_kept(tmp_path: Path):
    cfg = {"brim_separation": "0.1", "fill_density": "15%", "start_gcode": "G28"}
    path = tmp_path / "Slicer" / "my settings.json"
    kept = slicer.save_saved(path, {"brim_separation": " 0.25 ", "fill_density": ""}, cfg)
    assert kept == {"brim_separation": "0.25"} and slicer.load_saved(path) == kept
    for bad in ({"start_gcode": "M112"}, {"nope": "1"}, {"fill_density": "1\n2"}):
        with pytest.raises(slicer.SliceFailed):
            slicer.save_saved(path, bad, cfg)
    assert slicer.load_saved(tmp_path / "missing.json") == {}


def test_slice_reply_says_what_was_chosen_and_every_warning():
    r = {"presets": {"printer": "M5", "print": "Normal", "filament": "HS PLA"},
         "engine": "eufyMake Studio 3D", "time": "14m", "grams": 2.2, "layers": 300,
         "warnings": ["Stability issue: tall"],
         "check": {"supports": False, "brim": True, "size_mm": [6, 6, 60],
                   "why": ["small or tall base"]}}
    text = slice_words("pillar", r, Path("x.gcode"))
    assert "Fits the bed (6 x 6 x 60 mm)" in text and "Supports off, brim on" in text
    assert "come off by hand" in text and "warned: - Stability issue" in text


def test_settings_screen_groups():
    from jarvis.engine import _setting_group

    assert _setting_group("support_material_contact_distance") == "Supports"
    assert _setting_group("raft_layers") == "Supports"
    assert _setting_group("draft_shield") == "Brim & skirt"       # not "raft"
    assert _setting_group("brim_separation") == "Brim & skirt"
    assert _setting_group("bridge_angle") == "Layers & walls"
    assert _setting_group("fill_density") == "Infill"
    assert _setting_group("temperature") == "Temperature & cooling"


async def test_real_measurements_are_looked_up_before_modelling_a_real_thing():
    from jarvis.making.references import References, measurements, thing_to_fit

    assert thing_to_fit("make a case for a Raspberry Pi 4") == "Raspberry Pi 4"
    assert thing_to_fit("design a stand for my iPhone 15 so it sits upright") == "iPhone 15"
    for none in ("make me a box for my pens", "make a phone stand", "what is a raspberry pi"):
        assert thing_to_fit(none) is None, none
    res = ("1. Raspberry Pi 4 Dimensions: 85 × 56 mm\n   https://a.example/pi\n"
           "   The board is 85.6 mm x 56.5 mm. It is green.\n"
           "2. Other\n   https://b.example/x\n   No numbers here at all.\n")
    got = measurements(res)
    assert got == [("Raspberry Pi 4 Dimensions: 85 × 56 mm", "https://a.example/pi"),
                   ("The board is 85.6 mm x 56.5 mm.", "https://a.example/pi")]
    asked: list[str] = []

    async def search(q: str) -> str:
        asked.append(q)
        return res

    r = References(search)
    note = await r.note("make a case for a Raspberry Pi 4")
    assert "85.6 mm x 56.5 mm" in note and "clearance" in note and asked == [
        "Raspberry Pi 4 dimensions mm"]
    await r.note("make a case for a Raspberry Pi 4")   # cached: no second search
    assert len(asked) == 1
    assert await r.note("hello there") == ""

    async def down(q: str) -> str:
        raise OSError("offline")

    assert "Ask the user" in await References(down).note("make a mount for a GoPro Hero 12")

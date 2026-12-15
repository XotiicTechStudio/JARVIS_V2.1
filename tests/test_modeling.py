"""3D models: the spec checks, the printing guide, and a real Blender build when installed."""
import json

import pytest

from jarvis.making import blender
from jarvis.making.spec import BadModel, check, fits_bed
from jarvis.tools import modeling as M

STAND = {"name": "Test stand", "parts": [
    {"shape": "box", "x": 40, "y": 30, "z": 4},
    {"shape": "cylinder", "radius": 4, "height": 10, "op": "cut"},
    {"shape": "text", "text": "J", "size": 8, "depth": 1, "at": [12, 0, 2.4]}]}


def test_spec_is_checked_and_cleaned():
    s = check(STAND)
    assert s["slug"] == "test-stand" and s["parts"][1]["op"] == "cut"
    assert s["parts"][0]["at"] == [0.0, 0.0, 0.0] and s["color"] == "#d23a4f"
    for bad, why in [({"name": "x", "parts": []}, "name"),
                     ({"name": "ok", "parts": [{"shape": "blob"}]}, "shape"),
                     ({"name": "ok", "parts": [{"shape": "box", "x": 1, "y": 1, "z": 9999}]},
                      "between"),
                     ({"name": "ok", "parts": [{"shape": "box", "x": 1, "y": 1, "z": "nan"}]},
                      "between"),
                     ({"name": "ok", "parts": [{"shape": "sphere", "radius": 3, "op": "cut"}]},
                      "added"),
                     ({"name": "ok", "parts": [{"shape": "text", "size": 5, "depth": 1}]},
                      "words")]:
        with pytest.raises(BadModel, match=why):
            check(bad)


def test_bed_fit():
    assert fits_bed([200, 200, 240])[0]
    ok, why = fits_bed([300, 100, 260])
    assert not ok and "X 300" in why and "Z 260" in why


def test_printing_guide_has_every_topic():
    s = M.guide_sections()
    for t in ("m5", "materials", "design", "orientation", "settings", "troubleshooting",
              "calibration", "maintenance", "safety"):
        assert len(s[t]) > 100, t
    assert "235 x 235 x 250" in s["m5"]


@pytest.mark.skipif(blender.find_blender() is None, reason="Blender not installed")
async def test_a_real_blender_build(tmp_path):
    cards = []

    async def publish(e):
        cards.append(e)

    class Box:
        tools: dict = {}

        def add(self, t):
            self.tools[t.name] = t

    box = Box()
    M.install(box, tmp_path, publish)  # type: ignore[arg-type]
    out = await box.tools["model_make"].run(STAND)
    assert "Built 'Test stand'" in out and "watertight (printable)" in out, out
    assert "40 x 30 x" in out and "fits the M5 bed" in out
    made = next(tmp_path.iterdir())
    for f in ("model.stl", "model.blend", "preview.png", "spec.json"):
        assert (made / f).stat().st_size > 100, f
    assert json.loads((made / "result.json").read_text())["triangles"] > 50
    assert cards and cards[0].image.startswith("data:image/png;base64,")
    assert "Not built" in await box.tools["model_make"].run({"name": "x", "parts": []})
    assert "test-stand" in await box.tools["model_list"].run({})

"""Pointing on the real screen: finding the control, mapping, following it, guiding."""
import asyncio
import json
import sys

import pytest

from jarvis.core.events import ScreenCleared, ScreenMarked
from jarvis.screen import pointing as p
from jarvis.screen.pointing import Control, Pointer

C = [Control("Untitled - Notepad", "Window", "", (0, 0, 1920, 1040)),
     Control("File", "MenuItem", "", (10, 30, 40, 20)),
     Control("Save as", "MenuItem", "", (10, 90, 120, 22)),
     Control("Save", "Button", "", (300, 400, 80, 30)),
     Control("Settings", "Button", "", (1800, 10, 30, 30)),
     Control("", "Pane", "", (0, 0, 500, 500))]


def test_find_prefers_the_exact_clickable_match():
    assert p.find(C, "Save").rect == (300, 400, 80, 30)
    assert p.find(C, "the save as menu").name == "Save as"
    assert p.find(C, "settings icon").name == "Settings"
    assert p.find(C, "print") is None and p.find(C, "the button") is None


def test_parse_controls_skips_bad_entries_and_takes_one_item():
    raw = json.dumps({"title": "App", "controls": [
        {"n": "OK", "t": "Button", "a": "ok", "r": [1, 2, 30, 40]},
        {"n": "bad", "r": [1, 2]}, {"n": "zero", "r": [0, 0, 0, 5]}]})
    title, cs = p.parse_controls(raw)
    assert title == "App" and cs == [Control("OK", "Button", "ok", (1, 2, 30, 40))]
    _, one = p.parse_controls(json.dumps({"controls": {"n": "X", "r": [0, 0, 9, 9]}}))
    assert len(one) == 1


def test_vision_box_maps_to_screen_and_snaps_to_the_real_control():
    assert p.parse_box('Sure: {"x": 156, "y": 385, "w": 42, "h": 29}') == [156, 385, 42, 29]
    assert p.parse_box("nothing") is None
    r = p.grid_to_screen([156, 385, 42, 29], (1920, 1040))
    assert r == (300, 400, 81, 30)
    assert p.snap(r, C) == (300, 400, 80, 30)                      # onto the Save button
    assert p.snap((1000, 900, 50, 50), C) == (1000, 900, 50, 50)   # nothing there: as given
    assert p.grid_to_screen([-1, -1, 0, 0], (1920, 1040)) is None


async def test_a_mark_follows_its_control_and_clears():
    got: list = []

    async def publish(e):
        got.append(e)

    where = [(300, 400, 80, 30)]

    async def reader():
        return "App", [Control("Save", "Button", "", where[0])]

    ptr = Pointer(publish, reader, track_every=0.02)
    rect, how = await ptr.locate("Save")
    assert rect == (300, 400, 80, 30) and "Save" in how
    mid = await ptr.mark(rect, "Click Save", follow="Save", secs=5)
    where[0] = (500, 420, 80, 30)                  # the window moved
    for _ in range(50):
        await asyncio.sleep(0.02)
        if len(got) > 1:
            break
    moved = got[-1]
    assert isinstance(moved, ScreenMarked) and moved.id == mid and (moved.x, moved.y) == (500, 420)
    await ptr.clear()
    assert isinstance(got[-1], ScreenCleared) and not ptr.tracking


async def test_vision_is_only_the_fallback():
    async def reader():
        return "App", C

    async def vision(what):
        return (1000, 900, 50, 50)

    ptr = Pointer(lambda e: asyncio.sleep(0), reader)
    assert (await ptr.locate("Save", vision))[0] == (300, 400, 80, 30)
    rect, how = await ptr.locate("the red dot", vision)
    assert rect == (1000, 900, 50, 50) and "vision" in how
    assert await ptr.locate("the red dot") is None


async def test_guide_waits_for_the_click_inside_each_step():
    async def reader():
        return "App", C

    clicks = iter([(0, 0, False), (320, 410, True),            # step 1: click on Save
                   (0, 0, False), (5, 5, True), (1810, 20, False), (1810, 20, True)])
    marks: list = []

    async def publish(e):
        marks.append(e)

    ptr = Pointer(publish, reader, mouse=lambda: next(clicks, (0, 0, False)))
    done = await ptr.guide([{"target": "Save", "label": "1"},
                            {"target": "Settings", "label": "2"},
                            {"target": "Print", "label": "3"}], per_step=1.0)
    assert done[0].endswith("clicked") and done[1].endswith("clicked")
    assert "couldn't find" in done[2]
    steps = [m for m in marks if isinstance(m, ScreenMarked)]
    assert [(m.step, m.steps) for m in steps[:2]] == [(1, 3), (2, 3)]


@pytest.mark.skipif(sys.platform != "win32", reason="UI Automation is Windows only")
async def test_the_real_window_reader_answers():
    title, controls = await p.read_window()
    assert isinstance(title, str) and all(c.rect[2] > 1 for c in controls)

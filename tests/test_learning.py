"""Learn mode: a study round writes a note with sources; limits stop it; notes are found."""

import asyncio

import pytest

from jarvis.core.learning import Learner


async def think(system, prompt):
    if "search query" in system:
        return '"best wall thickness for 3D printed parts"'
    return ("# Wall thickness for FDM prints\n- Use at least 2 perimeters (0.8 mm with a "
            "0.4 mm nozzle).\n- 1.2 mm walls are stronger.\nSources: https://example.com/walls")


async def search(q):
    return "Results:\n1. Walls\n   https://example.com/walls\n   tips"


async def read(url):
    return "Wall thickness should be a multiple of the line width."


async def test_a_round_saves_a_note_and_it_can_be_found(tmp_path):
    lr = Learner(tmp_path, think, search, read, pause_s=0)
    note = await lr.round("3D modelling for 3D printing")
    assert note is not None and note.path.is_file() and lr.state.made == 1
    text = note.path.read_text(encoding="utf-8")
    assert "Sources:" in text and "Question: best wall thickness" in text
    found = lr.find("what wall thickness should I use")
    assert found and found[0][0].title == "Wall thickness for FDM prints"
    assert lr.delete(str(note.path)) and not note.path.exists()
    assert not lr.delete(str(tmp_path.parent / "outside.md"))   # only its own notes


async def test_runs_for_the_time_set_and_stops(tmp_path):
    now = [1000.0]
    lr = Learner(tmp_path, think, search, read, pause_s=0, clock=lambda: now[0])
    lr.start(5, ["3D printing"])
    with pytest.raises(ValueError):
        lr.start(5, ["again"])
    await asyncio.sleep(0.05)
    now[0] += 6 * 60
    for _ in range(50):
        await asyncio.sleep(0.01)
        if not lr.state.running:
            break
    assert not lr.state.running and lr.state.stopped_why == "time is up" and lr.state.made >= 1


async def test_storage_cap_and_stop_button(tmp_path):
    lr = Learner(tmp_path, think, search, read, pause_s=0, max_bytes=1)
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "old.md").write_text("# old\nfull", encoding="utf-8")
    lr.start(None, ["anything"])
    for _ in range(50):
        await asyncio.sleep(0.01)
        if not lr.state.running:
            break
    assert "storage limit" in lr.state.stopped_why and lr.state.made == 0

    lr2 = Learner(tmp_path / "b", think, search, read, pause_s=60)
    lr2.start(None, ["anything"])
    await asyncio.sleep(0.05)
    await lr2.stop()
    assert not lr2.state.running and lr2.state.stopped_why == "you stopped it"


async def test_errors_in_a_row_stop_it(tmp_path):
    async def offline(q):
        raise OSError("no internet")
    lr = Learner(tmp_path, think, offline, read, pause_s=0)
    lr.start(None, ["anything"])
    for _ in range(100):
        await asyncio.sleep(0.01)
        if not lr.state.running:
            break
    assert "too many errors" in lr.state.stopped_why

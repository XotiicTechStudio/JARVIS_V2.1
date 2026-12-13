"""The project factory: rows and stations, cards moved only by real agent runs (reviewer PASS) or
by the user, YOU stations wait for the user, failures leave the card stuck, crews per row,
JARVIS projects onto the floor, and the API."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import aiohttp
import pytest

from worlds.agents.factory import ROWS, Factory, guess_row, row_info
from worlds.agents.store import AgentStore
from worlds.agents.world import AgentWorld
from worlds.server import WorldsServer
from worlds.store import Store
from worlds.supervisor import Supervisor

TOKEN = "f" * 40
H = {"Authorization": f"Bearer {TOKEN}", "X-Worlds": "1"}


class CrewModel:
    verdict = "PASS: the file is there and fits."

    def __init__(self, name: str) -> None:
        self.name = name

    async def complete(self, messages):
        sys, user = messages[0]["content"], messages[-1]["content"]
        if "the manager" in sys:
            if "Split it into" in user:
                return json.dumps({"tasks": [{"title": "Write the station file",
                                              "role": "writer"}]})
            return "Report: wrote the file."
        if "the reviewer" in sys:
            return CrewModel.verdict
        if "Tool result" in user:
            return json.dumps({"answer": "Wrote out.md"})
        return json.dumps({"tool": "write_file", "args": {"path": "out.md", "text": "real work"}})


def make(tmp_path: Path) -> tuple[Store, AgentWorld, Factory]:
    st = Store(tmp_path / "w.db")

    async def listed() -> list[str]:
        return ["qwen:7b"]

    w = AgentWorld(AgentStore(st.db), tmp_path / "agents", st.get, st.set,
                   model_factory=CrewModel, list_models=listed)
    return st, w, Factory(st.db, w, tmp_path / "jarvis")


async def settle(f: Factory, cid: str, want: set[str]) -> dict:
    for _ in range(300):
        c = f.card(cid)
        if c["state"] in want:
            return c
        await asyncio.sleep(0.02)
    raise AssertionError(f"card stayed {f.card(cid)['state']}")


def test_rows_have_agent_and_you_stations() -> None:
    keys = {r["key"] for r in row_info()}
    assert {"video", "coding", "roblox", "modeling", "music", "general"} <= keys
    video = [s.label for s in ROWS["video"]["stations"]]
    assert video[:2] == ["Fresh idea", "Skeleton built"] and "Recorded" in video
    for r in ROWS.values():
        assert r["stations"][-1].who == "you"          # the user always gives the final OK
    assert guess_row("a tycoon game on roblox") == "roblox"
    assert guess_row("youtube video about tea") == "video"
    assert guess_row("fix the garden fence") == "general"


async def test_card_rides_the_conveyor_on_real_runs(tmp_path: Path) -> None:
    CrewModel.verdict = "PASS: ok"
    _st, w, f = make(tmp_path)
    c = f.add("coding", "Habit tracker", "simple CLI", auto=True)
    assert c["state"] == "waiting" and c["station_label"] == "Idea"
    await f.pump()
    c = await settle(f, c["id"], {"needs_you"})          # idea, plan, build, tested by agents
    assert c["station_label"] == "Reviewed"
    done = [e for e in c["history"] if e["by"] == "agents"]
    assert [e["station"] for e in done] == [0, 1, 2, 3] and all(e["ok"] for e in done)
    assert all(e["seconds"] is not None for e in done)
    crew = f.crew("coding")
    assert set(crew) == {"manager", "reviewer", "planner", "researcher", "writer"}
    assert f.usual("coding", 0)[1] == 1                 # measured, from 1 real run
    with pytest.raises(ValueError):
        await f.run(c["id"])                            # agents can't do a YOU station
    c = f.approve(c["id"], "ran it, works")
    c = f.approve(c["id"])
    assert c["state"] == "done" and c["station_label"] == "Finished"
    assert len(w.store.agents()) == 5                   # one crew, reused


async def test_failed_review_leaves_card_stuck_and_user_can_move_it(tmp_path: Path) -> None:
    CrewModel.verdict = "FAIL: the script is missing"
    _st, _w, f = make(tmp_path)
    c = f.add("video", "Tea video")
    await f.run(c["id"])
    c = await settle(f, c["id"], {"stuck"})
    assert c["station"] == 0 and "FAIL" in c["history"][-1]["review"]
    CrewModel.verdict = "PASS"
    await f.run(c["id"])                                # retry works
    c = await settle(f, c["id"], {"waiting"})
    assert c["station"] == 1
    c = f.move(c["id"], 4)
    assert c["state"] == "needs_you" and c["station_label"] == "Recorded"
    c = f.move(c["id"], 0)
    assert c["state"] == "waiting"
    with pytest.raises(ValueError):
        f.approve(c["id"])
    assert f.archive(c["id"])["state"] == "archived"
    assert all(x["id"] != c["id"] for x in f.cards())


async def test_busy_crew_queues_and_restart_marks_working_stuck(tmp_path: Path) -> None:
    CrewModel.verdict = "PASS"
    st, w, f = make(tmp_path)
    a = f.add("general", "One")
    b = f.add("general", "Two")
    await f.run(a["id"])
    assert (await f.run(b["id"]))["state"] == "queued"   # same row: one at a time
    other = f.add("music", "Song")
    assert (await f.run(other["id"]))["state"] == "working"  # other rows run alongside
    await settle(f, b["id"], {"waiting"})                # started by itself when free
    assert f.card(b["id"])["station"] == 1
    c = f.add("general", "Three")
    st.db.execute("UPDATE factory_cards SET state='working' WHERE id=?", (c["id"],))
    await asyncio.sleep(0.3)
    f2 = Factory(st.db, w)
    assert f2.card(c["id"])["state"] == "stuck"
    assert "stopped" in f2.card(c["id"])["history"][-1]["note"]


async def test_jarvis_projects_onto_the_floor(tmp_path: Path) -> None:
    _st, _w, f = make(tmp_path)
    (tmp_path / "jarvis").mkdir()
    (tmp_path / "jarvis" / "obby-1.json").write_text(json.dumps({
        "title": "Lava obby", "summary": "A Roblox obby with lava",
        "steps": [{"name": "Design levels"}, {"name": "Script checkpoints"}]}))
    (tmp_path / "jarvis" / "bad.json").write_text("{nope")
    listed = f.jarvis_list()
    assert [p["id"] for p in listed] == ["obby-1"] and listed[0]["row"] == "roblox"
    c = f.from_jarvis("obby-1")
    assert c["row"] == "roblox" and "Script checkpoints" in c["brief"]
    assert f.jarvis_list()[0]["on_floor"]
    with pytest.raises(ValueError):
        f.from_jarvis("../etc")


async def test_factory_api(tmp_path: Path) -> None:
    CrewModel.verdict = "PASS"
    st = Store(tmp_path / "w.db")

    async def listed() -> list[str]:
        return ["qwen:7b"]

    w = AgentWorld(AgentStore(st.db), tmp_path / "agents", st.get, st.set,
                   model_factory=CrewModel, list_models=listed)
    srv = WorldsServer(Supervisor(st), TOKEN, agents=w)
    await srv.start()
    try:
        o = srv.origin
        async with aiohttp.ClientSession() as s:
            rows = await (await s.get(f"{o}/api/factory/rows", headers=H)).json()
            assert len(rows) == 6
            r = await s.post(f"{o}/api/factory/cards", headers=H,
                             json={"row": "nope", "title": "x"})
            assert r.status == 400
            c = await (await s.post(f"{o}/api/factory/cards", headers=H,
                                    json={"row": "video", "title": "Tea"})).json()
            await (await s.post(f"{o}/api/factory/cards/{c['id']}/run", headers=H,
                                json={})).json()
            await settle(srv.factory, c["id"], {"waiting"})
            board = await (await s.get(f"{o}/api/factory", headers=H)).json()
            video = next(x for x in board["rows"] if x["key"] == "video")
            assert video["cards"][0]["station"] == 1 and set(video["crew"]) >= {"manager"}
            r = await s.post(f"{o}/api/factory/cards/{c['id']}/fly", headers=H, json={})
            assert r.status == 404
            r = await s.post(f"{o}/api/factory/cards/zzz/run", headers=H, json={})
            assert r.status == 404
            r = await s.get(f"{o}/api/factory")                 # no token
            assert r.status == 401
    finally:
        await srv.stop()


async def test_agent_hq_is_its_own_page_not_on_the_stock_page(tmp_path: Path) -> None:
    st = Store(tmp_path / "w.db")
    srv = WorldsServer(Supervisor(st), TOKEN)
    await srv.start()
    try:
        o = srv.origin
        async with aiohttp.ClientSession() as s:
            r = await s.get(f"{o}/open?key={TOKEN}&to=agents", allow_redirects=False)
            assert r.status == 302 and r.headers["Location"] == "/agents"
            r = await s.get(f"{o}/open?key={TOKEN}&to=https://evil.example", allow_redirects=False)
            assert r.headers["Location"] == "/"                 # only our own pages
            hq = await (await s.get(f"{o}/agents", headers=H)).text()
            assert "AGENT WORLD" in hq and "factory.js" in hq and "planet.js" in hq
            assert "pGuide" in hq and "pBed" in hq                 # the how-to guide and bedtime buttons
            r = await s.get(f"{o}/static/sleep.js", headers=H)
            assert r.status == 200 and "bedtimeHtml" in await r.text()
            r = await s.get(f"{o}/static/robot.js", headers=H)
            assert r.status == 200 and "animateRobot" in await r.text()
            r = await s.get(f"{o}/static/models/xtech-rigged.glb", headers=H)
            body = await r.read()
            assert r.status == 200 and body[:4] == b"glTF"
            assert r.headers["Content-Type"].startswith("model/gltf-binary")
            stock = await (await s.get(f"{o}/", headers=H)).text()
            assert "factory" not in stock.lower() and "Agent HQ" not in stock
            assert (await s.get(f"{o}/agents")).status in (401, 403)   # needs sign-in
    finally:
        await srv.stop()

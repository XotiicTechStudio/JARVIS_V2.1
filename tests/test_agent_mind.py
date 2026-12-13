"""Agent minds: memories come from real run events, agents talk through the model (lines saved,
streamed and cleaned), small talk obeys its setting, quiet hours and busy agents, and the API
serves one agent's mind and everyone's feed."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import aiohttp
import pytest

from worlds.agents.mind import Chatter, _clean_line
from worlds.agents.store import AgentStore
from worlds.agents.world import AgentWorld
from worlds.server import WorldsServer
from worlds.store import Store
from worlds.supervisor import Supervisor

TOKEN = "t" * 40
H = {"Authorization": f"Bearer {TOKEN}"}


class Model:
    """Team runs (manager/specialist) and chat lines (a 'Say ONE short line' prompt)."""

    def __init__(self, name: str) -> None:
        self.name = name

    async def complete(self, messages):
        sys, user = messages[0]["content"], messages[-1]["content"]
        if "Say ONE short line" in sys:
            me = sys.split("You are ")[1].split(",")[0]
            return f"{me}: Hey, I'm sorting my notes from the last job \U0001F600"
        if "the manager" in sys:
            if "Split it into" in user:
                return json.dumps({"tasks": [{"title": "Work out 6*7", "role": "specialist"}]})
            return "Report: 42."
        if "the reviewer" in sys:
            return "PASS"
        if "Tool result" in user:
            return json.dumps({"answer": "42"})
        return json.dumps({"thought": "I should multiply", "tool": "calc",
                           "args": {"expr": "6*7"}})


def make_world(tmp: Path, models: list[str] | None = None) -> AgentWorld:
    st = Store(tmp / "w.db")

    async def listed() -> list[str]:
        return ["m:1"] if models is None else models
    return AgentWorld(AgentStore(st.db), tmp / "a", st.get, st.set, model_factory=Model,
                      list_models=listed)


async def wait_done(w: AgentWorld, rid: str) -> None:
    for _ in range(300):
        if rid not in w.tasks:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("run never finished")


async def test_memories_come_from_a_real_run(tmp_path: Path):
    w = make_world(tmp_path)
    m = w.create_agent({"template": "manager"})
    sp = w.create_agent({"name": "Sam", "role": "specialist", "tools": ["calc"]})
    rv = w.create_agent({"template": "reviewer"})
    rid = await w.start_run("What is 6*7?", [m["id"], sp["id"], rv["id"]])
    await wait_done(w, rid)
    mind = w.mind_of(sp["id"])
    kinds = [x["kind"] for x in mind["memory"]]
    assert "job" in kinds and "thought" in kinds and "task" in kinds
    assert any("What is 6*7?" in x["text"] for x in mind["memory"] if x["kind"] == "job")
    assert mind["thinking"][0]["text"].startswith("I should multiply")
    assert any("Finished 'Work out 6*7': 42" in x["text"] for x in mind["memory"])
    assert mind["doing"] == "free time" and mind["live"]["status"] in ("idle", "completed")
    feed = w.feed()
    assert {x["name"] for x in feed} >= {"Sam", "Manager"}
    assert all(x["kind"] != "heard" for x in feed)          # the feed shows each line once
    w.delete_agent(sp["id"])
    assert w.mind.recent(sp["id"]) == []


async def test_two_agents_talk_and_remember_it(tmp_path: Path):
    w = make_world(tmp_path)
    a = w.create_agent({"name": "Ada", "role": "researcher"})
    b = w.create_agent({"name": "Bo", "role": "writer"})
    q = w.subscribe()
    convo = w.chatter.start(a["id"], b["id"], "the next job", 4)
    assert w.mind_of(a["id"])["doing"] == "talking with another agent"
    with pytest.raises(ValueError, match="already talking"):
        w.chatter.start(a["id"], b["id"])
    assert w.chatter.current is not None
    await w.chatter.current
    said = [e for e in [q.get_nowait() for _ in range(q.qsize())] if e["kind"] == "agent.say"]
    assert [e["name"] for e in said] == ["Ada", "Bo", "Ada", "Bo"]
    assert all(e["convo"] == convo for e in said)
    assert said[0]["text"] == "Hey, I'm sorting my notes from the last job"   # no name, no emoji
    ma = w.mind_of(a["id"])
    assert [x["kind"] for x in ma["saying"]].count("said") == 2
    assert any(x["kind"] == "heard" and x["otherName"] == "Bo" for x in ma["saying"])
    assert w.status[a["id"]]["status"] == "idle" and not w.chatter.talking


async def test_chat_rules(tmp_path: Path):
    w = make_world(tmp_path)
    a = w.create_agent({"name": "Ada"})
    b = w.create_agent({"name": "Bo"})
    with pytest.raises(ValueError, match="two different"):
        w.chatter.start(a["id"], a["id"])
    with pytest.raises(ValueError, match="lines"):
        w.chatter.start(a["id"], b["id"], "", 50)
    with pytest.raises(KeyError):
        w.chatter.start(a["id"], "nope1234")
    w.busy[b["id"]] = "run1"
    with pytest.raises(ValueError, match="Bo is busy"):
        w.chatter.start(a["id"], b["id"])
    del w.busy[b["id"]]
    with pytest.raises(ValueError, match="minutes"):
        w.chatter.set_settings({"minutes": 1})
    assert w.chatter.set_settings({"on": False, "minutes": 30})["minutes"] == 30
    assert await w.chatter.tick() is None                     # switched off
    w.chatter.set_settings({"on": True})
    w.chatter.now_hour = lambda: 2
    assert await w.chatter.tick() is None                     # quiet hours
    w.chatter.now_hour = lambda: 14
    w.busy["x"] = "run"
    assert await w.chatter.tick() is None                     # a job is running
    del w.busy["x"]
    assert await w.chatter.tick() is not None                 # small talk starts
    await w.chatter.current  # type: ignore[misc]
    w2 = make_world(tmp_path / "two", models=[])
    w2.create_agent({"name": "A"})
    w2.create_agent({"name": "B"})
    w2.chatter.now_hour = lambda: 14
    assert await w2.chatter.tick() is None                    # no local model: stay quiet


def test_clean_line():
    assert _clean_line('"Bo: <think>hm</think> Sounds good!"', "Bo") == "Sounds good!"
    assert len(_clean_line("x" * 900, "A")) == 300
    assert isinstance(Chatter, type)


async def test_mind_api(tmp_path: Path):
    st = Store(tmp_path / "w.db")

    async def listed() -> list[str]:
        return ["m:1"]
    w = AgentWorld(AgentStore(st.db), tmp_path / "a", st.get, st.set, model_factory=Model,
                   list_models=listed)
    s = WorldsServer(Supervisor(st), TOKEN, agents=w)
    await s.start()
    try:
        o = s.origin
        a = w.create_agent({"name": "Ada"})
        b = w.create_agent({"name": "Bo"})
        async with aiohttp.ClientSession() as c:
            r = await c.post(o + "/api/agents/chat", json={"a": a["id"], "b": b["id"],
                                                          "lines": 2}, headers=H)
            assert r.status == 200, await r.text()
            await w.chatter.current  # type: ignore[misc]
            mind = await (await c.get(f"{o}/api/agents/{a['id']}/mind", headers=H)).json()
            assert mind["agent"]["name"] == "Ada" and mind["saying"]
            feed = await (await c.get(o + "/api/agents/feed?kinds=said", headers=H)).json()
            assert [x["name"] for x in feed] == ["Bo", "Ada"]
            assert (await c.get(o + "/api/agents/feed?agent=BAD!", headers=H)).status == 400
            assert (await c.get(o + "/api/agents/nope1234/mind", headers=H)).status == 404
            cs = await (await c.get(o + "/api/agents/chatter", headers=H)).json()
            assert cs["on"] is True and cs["minutes"] == 15
            r = await c.post(o + "/api/agents/chatter", json={"on": False}, headers=H)
            assert (await r.json())["on"] is False
            bad = await c.post(o + "/api/agents/chat", json={"a": a["id"], "b": a["id"]},
                               headers=H)
            assert bad.status == 400
    finally:
        await s.stop()


async def test_premade_team(tmp_path: Path):
    w = make_world(tmp_path)
    w.create_agent({"name": "Scout"})                       # a name already taken is skipped
    hired = w.add_team()
    names = [a["name"] for a in hired]
    assert "Scout" not in names and {"Atlas", "Ticker", "Byte", "Echo", "Judge"} <= set(names)
    assert w.add_team() == []                                # adding again changes nothing
    roles = {a.role for a in w.store.agents()}
    assert {"manager", "reviewer", "researcher", "writer"} <= roles
    ticker = next(a for a in w.store.agents() if a.name == "Ticker")
    assert "web_search" in ticker.tools and "never claim" in ticker.instructions.lower()


async def test_welcome_premade_or_own(tmp_path: Path):
    st = Store(tmp_path / "w.db")

    async def listed() -> list[str]:
        return []
    w = AgentWorld(AgentStore(st.db), tmp_path / "a", st.get, st.set, model_factory=Model,
                   list_models=listed)
    s = WorldsServer(Supervisor(st), TOKEN, agents=w)
    await s.start()
    try:
        o = s.origin
        async with aiohttp.ClientSession() as c:
            got = await (await c.get(o + "/api/welcome", headers=H)).json()
            assert got["agents"]["ask"] and got["stocks"]["ask"]
            bad = await c.post(o + "/api/welcome", json={"world": "x", "choice": "own"}, headers=H)
            assert bad.status == 400
            async def pick(world: str, choice: str) -> dict:
                r = await c.post(o + "/api/welcome", json={"world": world, "choice": choice},
                                 headers=H)
                return await r.json()
            r = await pick("agents", "premade")
            assert "Atlas" in r["added"] and not r["agents"]["ask"] and r["agents"]["count"] == 8
            r = await pick("stocks", "own")
            assert r["added"] == [] and not r["stocks"]["ask"] and r["stocks"]["count"] == 0
            r = await pick("stocks", "premade")
            assert r["added"] and r["stocks"]["count"] == len(r["added"])
            bots = s.sup.state()["bots"]
            assert bots and not any(b.get("auto_trade") for b in bots)   # stopped until Start
    finally:
        await s.stop()

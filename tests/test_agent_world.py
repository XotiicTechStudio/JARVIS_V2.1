"""Agent World inside the Worlds server: agents API, team runs with live events, honest failure
when there is no model, cancelling, and runs cut off by a restart marked as interrupted."""

from __future__ import annotations

import asyncio
import contextlib
import json
from pathlib import Path

import aiohttp
import pytest

from worlds.agents.store import AgentStore
from worlds.agents.world import AgentWorld
from worlds.server import WorldsServer
from worlds.store import Store
from worlds.supervisor import Supervisor

TOKEN = "t" * 40
H = {"Authorization": f"Bearer {TOKEN}"}


class RoleModel:
    """Replies depending on who is asking (the system prompt names the role)."""

    gate: asyncio.Event | None = None

    def __init__(self, name: str) -> None:
        self.name = name

    async def complete(self, messages):
        if RoleModel.gate is not None:
            await RoleModel.gate.wait()
        sys, user = messages[0]["content"], messages[-1]["content"]
        if "the manager" in sys:
            if "Split it into" in user:
                return json.dumps({"tasks": [
                    {"title": "Work out 6*7", "role": "specialist"},
                    {"title": "Write it down", "role": "writer", "depends_on": [1]}]})
            return "Report: 6*7 is 42 and it is written in answer.md."
        if "the reviewer" in sys:
            return "PASS: correct."
        if "the specialist" in sys:
            if "Tool result" in user:
                return json.dumps({"answer": "42"})
            return json.dumps({"tool": "calc", "args": {"expr": "6*7"}})
        if "the writer" in sys:
            if "Tool result" in user:
                return json.dumps({"answer": "Wrote answer.md"})
            return json.dumps({"tool": "write_file",
                               "args": {"path": "answer.md", "text": "6*7 = 42"}})
        return json.dumps({"answer": "?"})


def world(store: Store, root: Path, models: list[str]) -> AgentWorld:
    async def listed() -> list[str]:
        return models
    return AgentWorld(AgentStore(store.db), root, store.get, store.set,
                      model_factory=RoleModel, list_models=listed)


@pytest.fixture
async def srv(tmp_path: Path):
    st = Store(tmp_path / "w.db")
    s = WorldsServer(Supervisor(st), TOKEN, agents=world(st, tmp_path / "agents", ["qwen:7b"]))
    await s.start()
    yield s
    await s.stop()


async def wait_run(s: aiohttp.ClientSession, origin: str, rid: str) -> dict:
    for _ in range(200):
        run = await (await s.get(f"{origin}/api/runs/{rid}", headers=H)).json()
        if run["state"] != "running":
            return run
        await asyncio.sleep(0.02)
    raise AssertionError("run never finished")


async def test_agents_api_and_a_team_run_end_to_end(srv: WorldsServer, tmp_path: Path):
    o = srv.origin
    async with aiohttp.ClientSession() as s:
        assert (await s.get(o + "/api/agents")).status == 401
        tpl = await (await s.get(o + "/api/agents/templates", headers=H)).json()
        assert {"manager", "writer", "reviewer"} <= set(tpl)
        ids = {}
        for t, extra in (("manager", {}), ("analyst", {"name": "Ana"}), ("writer", {}),
                         ("reviewer", {})):
            r = await s.post(o + "/api/agents", json={"template": t, **extra}, headers=H)
            assert r.status == 200, await r.text()
            ids[t] = (await r.json())["id"]
        bad = await s.post(o + "/api/agents", json={"name": "X", "tools": ["shell"]}, headers=H)
        assert bad.status == 400 and "tools" in (await bad.json())["error"]
        agents = await (await s.get(o + "/api/agents", headers=H)).json()
        assert [a["name"] for a in agents] == ["Manager", "Ana", "Writer", "Reviewer"]
        assert all(a["live"]["status"] == "idle" for a in agents)

        stream = await s.get(o + "/api/agents/stream", headers=H)
        r = await s.post(o + "/api/runs", json={"goal": "What is 6*7? Write it down.",
                                                "agents": list(ids.values())}, headers=H)
        assert r.status == 200, await r.text()
        rid = (await r.json())["id"]
        run = await wait_run(s, o, rid)
        assert run["state"] == "done" and run["ok"] and run["report"].startswith("Report")
        assert [t["state"] for t in run["tasks"]] == ["done", "done"]
        assert run["tasks"][0]["result"] == "42"
        files = await (await s.get(f"{o}/api/agents/{ids['writer']}/files", headers=H)).json()
        assert files == ["answer.md"]
        assert (tmp_path / "agents" / ids["writer"] / "answer.md").read_text() == "6*7 = 42"

        events = await (await s.get(f"{o}/api/runs/{rid}/events", headers=H)).json()
        kinds = [e["kind"] for e in events]
        assert kinds[0] == "team.started" and kinds[-1] == "run.finished"
        assert "agent.tool" in kinds and "task.state" in kinds
        line = (await asyncio.wait_for(stream.content.readline(), 2)).decode()
        assert line.startswith("data: ") and json.loads(line[6:])["run"] == rid
        stream.close()

        listed = await (await s.get(o + "/api/runs", headers=H)).json()
        assert listed[0]["id"] == rid
        agents = await (await s.get(o + "/api/agents", headers=H)).json()
        assert all(a["live"]["status"] == "idle" and a["live"]["run"] == "" for a in agents)
        assert (await s.delete(f"{o}/api/agents/{ids['analyst']}", headers=H)).status == 200
        assert (await s.delete(f"{o}/api/agents/{ids['analyst']}", headers=H)).status == 404


async def test_run_without_a_model_is_refused_plainly(tmp_path: Path):
    st = Store(tmp_path / "w.db")
    w = world(st, tmp_path / "a", [])
    m = w.create_agent({"template": "manager"})
    a = w.create_agent({"template": "writer"})
    with pytest.raises(ValueError, match="no local model"):
        await w.start_run("goal", [m["id"], a["id"]])
    w.set_default_model("llama3:8b")
    assert (await w.models())["default"] == "llama3:8b"
    with pytest.raises(ValueError):
        w.set_default_model("bad name; rm")
    rid = await w.start_run("goal", [a["id"]])   # no manager picked: the free one joins
    assert m["id"] in w.run_info[rid][0]
    w.tasks[rid].cancel()
    with contextlib.suppress(asyncio.CancelledError, Exception):
        await w.tasks[rid]
    with pytest.raises(KeyError):
        await w.start_run("goal", ["nosuchagent"])


async def test_cancel_a_run_and_restart_marks_unfinished_runs(tmp_path: Path):
    st = Store(tmp_path / "w.db")
    w = world(st, tmp_path / "a", ["m"])
    ids = [w.create_agent({"template": t})["id"] for t in ("manager", "writer", "reviewer")]
    RoleModel.gate = asyncio.Event()   # the model never answers until released
    try:
        rid = await w.start_run("goal", ids)
        await asyncio.sleep(0.05)
        with pytest.raises(ValueError, match="already working"):
            await w.start_run("goal 2", ids)
        with pytest.raises(ValueError, match="working"):
            w.delete_agent(ids[1])
        w.cancel(rid)
        await asyncio.sleep(0.05)
        run = w.store.run(rid)
        assert run["state"] == "cancelled" and not run["ok"] and not w.busy
        with pytest.raises(ValueError, match="isn't running"):
            w.cancel(rid)

        rid2 = await w.start_run("goal", ids)   # the World stops mid-run...
        await asyncio.sleep(0.05)
        st.db.execute("UPDATE agent_runs SET state='running' WHERE id=?", (rid2,))
    finally:
        RoleModel.gate = None
    for t in list(w.tasks.values()):
        t.cancel()
    await asyncio.sleep(0.05)
    st.db.execute("UPDATE agent_runs SET state='running' WHERE id=?", (rid2,))
    again = AgentStore(st.db)                   # ...and starts again
    assert again.run(rid2)["state"] == "interrupted"

    # the restarted World picks the cut-off job up once, with the same goal and team
    w2 = AgentWorld(again, tmp_path / "a", st.get, st.set, model_factory=RoleModel,
                    list_models=w.list_models)
    assert again.interrupted == [rid2]
    new = await w2.resume_interrupted()
    assert len(new) == 1 and w2.store.run(new[0])["goal"] == "goal"
    assert sorted(w2.run_info[new[0]][0]) == sorted(ids)
    await w2.tasks[new[0]]
    assert w2.store.run(new[0])["state"] == "done"
    assert await w2.resume_interrupted() == []    # never twice

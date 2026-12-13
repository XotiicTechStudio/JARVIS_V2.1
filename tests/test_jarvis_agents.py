"""JARVIS's agent tools against a real (test) Worlds server: who's on the team, one agent's mind
with a card and a preview link, a job, a chat, the premade team, and a stopped server."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from tests.test_agent_mind import TOKEN, Model

from jarvis import worlds_link as W
from jarvis.core.permissions import Risk
from jarvis.tools import agents as A
from worlds.agents.store import AgentStore
from worlds.agents.world import AgentWorld
from worlds.server import WorldsServer
from worlds.store import Store
from worlds.supervisor import Supervisor


class Box:
    def __init__(self) -> None:
        self.tools: dict[str, Any] = {}

    def add(self, t: Any) -> None:
        self.tools[t.name] = t


async def _world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> WorldsServer:
    st = Store(tmp_path / "w.db")

    async def listed() -> list[str]:
        return ["test-model"]
    w = AgentWorld(AgentStore(st.db), tmp_path / "a", st.get, st.set, model_factory=Model,
                   list_models=listed)
    s = WorldsServer(Supervisor(st), TOKEN, agents=w)
    await s.start()
    monkeypatch.setattr(W, "ORIGIN", s.origin)
    monkeypatch.setenv("WORLDS_TOKEN", TOKEN)
    return s


async def test_team_mind_job_chat(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    s = await _world(tmp_path, monkeypatch)
    cards: list[dict[str, Any]] = []
    opened: list[str] = []

    async def draw(a: dict[str, Any]) -> str:
        cards.append(a)
        return "shown"
    box = Box()
    A.install(box, draw, opened.append)
    t = box.tools
    try:
        assert "no agents yet" in (await t["agent_team"].run({})).lower()
        assert "Hired Atlas" in await t["agent_setup"].run({})
        assert "already there" in await t["agent_setup"].run({})
        team = await t["agent_team"].run({})
        assert "8 agents" in team and "Ticker (researcher)" in team

        out = await t["agent_mind"].run({"name": "scout"})      # any case, part of a name
        assert out.startswith("Scout (researcher) is free time")
        assert cards[-1]["kind"] == "table" and cards[-1]["lines"][0] == "What | Now"
        assert all(ln.count("|") == 1 for ln in cards[-1]["lines"])
        assert "agent=" in opened[-1] and opened[-1].startswith(s.origin + "/open?")
        await t["agent_mind"].run({"name": "Judge", "preview": "no"})
        assert len(opened) == 1
        assert "no agent called 'Zed'" in await t["agent_mind"].run({"name": "Zed"})

        started = await t["agent_job"].run({"goal": "Work out 6*7",
                                            "team": ["Atlas", "Byte", "Judge"]})
        assert started.startswith("Started the job with Atlas, Byte, Judge")
        for _ in range(100):
            if not s.agents.busy:
                break
            await asyncio.sleep(0.05)
        byte = await t["agent_mind"].run({"name": "Byte", "preview": "no"})
        assert "Remembers:" in byte and "Work out 6*7" in byte
        assert "No agent called Zed" in await t["agent_job"].run({"goal": "x", "team": "Zed"})

        talk = await t["agent_chat"].run({"first": "Nova", "second": "Echo", "topic": "hi"})
        assert "Nova and Echo are walking over" in talk
        for _ in range(100):
            if not s.agents.chatter.talking:
                break
            await asyncio.sleep(0.05)
    finally:
        await s.stop()
    # the server is gone: a plain answer, never an exception
    assert "can't reach the Agent World" in await t["agent_team"].run({})


def test_tools_are_gated_and_safe():
    assert A.TOPIC.search("what is Scout doing right now")
    assert A.TOPIC.search("what's my team up to")
    assert not A.TOPIC.search("what's the weather")
    box = Box()
    A.install(box)
    assert box.tools["agent_team"].risk == Risk.SAFE
    assert all(n.startswith(A.PREFIX) for n in box.tools)
    assert W.open_url(agent="../../x") is None or "agent=" not in (W.open_url(agent="../x") or "")

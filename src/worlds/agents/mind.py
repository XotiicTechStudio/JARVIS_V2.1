"""What the agents remember, think and say.

- Memory: every agent keeps a log in the Worlds database. It is filled from what really happens:
  the jobs it joins, the thought it gives with each tool step, its task results, and what it says
  and hears when it talks with another agent. Nothing here is made up.
- Talk: two idle agents chat for a few lines through the local model (Ollama), each in its own
  character, about their real recent work. Every line is saved and streamed live, so the planet
  can show speech bubbles and the Thoughts tab can list it. "Small talk" can also start on its
  own every few minutes (a setting; off during quiet hours and while any job is running, so it
  never steals the GPU from real work or from JARVIS).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import random
import re
import sqlite3
import time
import uuid
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from worlds.agents.llm import ModelError
from worlds.agents.models import AgentConfig, ConfigError

if TYPE_CHECKING:
    from worlds.agents.world import AgentWorld

log = logging.getLogger("worlds.agents.mind")
KINDS = ("job", "thought", "task", "said", "heard", "note")
KEEP_PER_AGENT = 400          # oldest memories past this are dropped
CHATTER_KEY = "agents.chatter"
QUIET = (23, 7)               # no small talk from 11 PM to 7 AM (this PC's clock)


class MindStore:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db
        db.executescript("""
        CREATE TABLE IF NOT EXISTS agent_memory(
            id INTEGER PRIMARY KEY, ts REAL NOT NULL, agent TEXT NOT NULL, kind TEXT NOT NULL,
            text TEXT NOT NULL, other TEXT NOT NULL DEFAULT '', ref TEXT NOT NULL DEFAULT '');
        CREATE INDEX IF NOT EXISTS agent_memory_agent ON agent_memory(agent, id);
        """)

    def add(self, agent: str, kind: str, text: str, other: str = "", ref: str = "") -> int:
        assert kind in KINDS
        text = re.sub(r"\s+", " ", str(text)).strip()[:1200]
        if not agent or not text:
            return 0
        cur = self.db.execute(
            "INSERT INTO agent_memory(ts, agent, kind, text, other, ref) VALUES(?,?,?,?,?,?)",
            (time.time(), agent, kind, text, other, ref))
        self.db.execute(
            "DELETE FROM agent_memory WHERE agent=? AND id NOT IN "
            "(SELECT id FROM agent_memory WHERE agent=? ORDER BY id DESC LIMIT ?)",
            (agent, agent, KEEP_PER_AGENT))
        return int(cur.lastrowid or 0)

    def recent(self, agent: str | None = None, kinds: tuple[str, ...] = KINDS, limit: int = 60,
               after: int = 0) -> list[dict[str, Any]]:
        kinds = tuple(k for k in kinds if k in KINDS) or KINDS
        q = ("SELECT id, ts, agent, kind, text, other, ref FROM agent_memory WHERE id>? "
             "AND kind IN (SELECT value FROM json_each(?))")
        args: list[Any] = [after, json.dumps(list(kinds))]
        if agent:
            q += " AND agent=?"
            args.append(agent)
        q += " ORDER BY id DESC LIMIT ?"
        args.append(max(1, min(int(limit), 500)))
        cols = ("id", "ts", "agent", "kind", "text", "other", "ref")
        return [dict(zip(cols, r, strict=True)) for r in self.db.execute(q, args).fetchall()]

    def forget(self, agent: str) -> None:
        self.db.execute("DELETE FROM agent_memory WHERE agent=?", (agent,))


def remember_event(mind: MindStore, run_id: str, kind: str, data: dict[str, Any],
                   team: list[str], goal: str) -> None:
    """Turn a real run event into memories (called for every event a run emits)."""
    if kind == "team.started":
        for aid in team:
            mind.add(aid, "job", f"Joined a job: {goal}", ref=run_id)
    elif kind == "agent.tool" and data.get("thought"):
        tool = data.get("tool", "")
        mind.add(str(data.get("agent", "")), "thought", f"{data['thought']} (then used {tool})",
                 ref=run_id)
    elif kind == "task.state" and data.get("state") in ("done", "failed") and data.get("agent"):
        res = str(data.get("result") or data.get("error") or "")
        verb = "Finished" if data["state"] == "done" else "Couldn't finish"
        mind.add(str(data["agent"]), "task", f"{verb} '{data.get('title', '')}'"
                 + (f": {res[:500]}" if res else ""), ref=run_id)


def _speaker_prompt(me: AgentConfig, other: AgentConfig, topic: str, memory: list[str]) -> str:
    mem = "\n".join(f"- {m}" for m in memory[:8]) or "- (nothing yet: you're new here)"
    return (
        f"You are {me.name}, a {me.role} agent living in JARVIS's Agent World. "
        f"{('Personality: ' + me.personality + '. ') if me.personality else ''}"
        f"Your job: {me.instructions or me.role}.\n"
        f"You're chatting in person with {other.name} (a {other.role}). "
        f"Topic: {topic}.\n"
        f"What you remember from your own work:\n{mem}\n\n"
        "Say ONE short line (under 35 words), natural and in character, replying to what was "
        "just said. Talk about your real work and ideas. Don't invent facts, numbers, news or "
        "results you don't have; if you don't know, say so. No emojis, no stage directions, "
        "no quotes, no name prefix.")


def _clean_line(text: str, name: str) -> str:
    t = text.strip().strip('"').strip()
    t = re.sub(rf"^\s*{re.escape(name)}\s*:\s*", "", t, flags=re.I)
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S).strip()
    t = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", "", t)   # no emojis
    return re.sub(r"\s+", " ", t).strip()[:300]


class Chatter:
    """Conversations between agents, one at a time."""

    def __init__(self, world: AgentWorld, mind: MindStore,
                 now_hour: Callable[[], int] = lambda: time.localtime().tm_hour) -> None:
        self.world, self.mind, self.now_hour = world, mind, now_hour
        self.talking: set[str] = set()
        self.current: asyncio.Task[None] | None = None
        self._loop: asyncio.Task[None] | None = None

    # settings: {"on": bool, "minutes": 5..240}
    def settings(self) -> dict[str, Any]:
        s = self.world.get_setting(CHATTER_KEY, None) or {}
        on = s.get("on", True) if isinstance(s, dict) else True
        mins = s.get("minutes", 15) if isinstance(s, dict) else 15
        return {"on": bool(on), "minutes": int(mins) if isinstance(mins, int) else 15,
                "quiet": f"{QUIET[0]}:00 to {QUIET[1]}:00"}

    def set_settings(self, data: Any) -> dict[str, Any]:
        if not isinstance(data, dict):
            raise ConfigError("settings must be an object")
        cur = self.settings()
        on = data.get("on", cur["on"])
        mins = data.get("minutes", cur["minutes"])
        if not isinstance(on, bool):
            raise ConfigError("on must be true or false")
        if isinstance(mins, bool) or not isinstance(mins, int) or not 5 <= mins <= 240:
            raise ConfigError("minutes must be a whole number from 5 to 240")
        self.world.set_setting(CHATTER_KEY, {"on": on, "minutes": mins})
        return self.settings()

    def free(self, aid: str) -> bool:
        return aid not in self.world.busy and aid not in self.talking

    def start(self, a_id: Any, b_id: Any, topic: Any = "", lines: Any = 6) -> str:
        if not isinstance(a_id, str) or not isinstance(b_id, str) or a_id == b_id:
            raise ConfigError("pick two different agents")
        if not isinstance(topic, str) or len(topic) > 300:
            raise ConfigError("topic: up to 300 characters")
        if isinstance(lines, bool) or not isinstance(lines, int) or not 2 <= lines <= 12:
            raise ConfigError("lines must be 2 to 12")
        a, b = self.world.store.agent(a_id), self.world.store.agent(b_id)
        if self.current is not None and not self.current.done():
            raise ConfigError("two agents are already talking: wait for them to finish")
        for x in (a, b):
            if not self.free(x.id):
                raise ConfigError(f"{x.name} is busy right now")
        convo = uuid.uuid4().hex[:8]
        self.talking |= {a.id, b.id}
        self.current = asyncio.create_task(self._talk(convo, a, b, topic.strip(), lines))
        return convo

    def _topic(self, a: AgentConfig, b: AgentConfig) -> str:
        jobs = self.mind.recent(a.id, ("job",), 1) + self.mind.recent(b.id, ("job",), 1)
        if jobs:
            return "how your last job went: " + jobs[0]["text"].removeprefix("Joined a job: ")
        return random.choice([  # noqa: S311 (picking a chat topic, not security)
            f"what each of you does, and how a {a.role} and a {b.role} could help each other",
            "a better way for the team to work on the next job",
            "what you'd like to learn or get better at",
        ])

    async def _talk(self, convo: str, a: AgentConfig, b: AgentConfig, topic: str,
                    lines: int) -> None:
        topic = topic or self._topic(a, b)
        pub = self.world._publish
        said: list[tuple[str, str]] = []
        try:
            names = await self.world._model_names([a.id, b.id])
            pub("chat", "agent.chat", {"convo": convo, "a": a.id, "b": b.id,
                                       "names": [a.name, b.name], "topic": topic,
                                       "state": "start"})
            for x in (a, b):
                self.world.status[x.id] = {"status": "communicating", "task": "", "tool": ""}
            for i in range(lines):
                me, other = (a, b) if i % 2 == 0 else (b, a)
                if me.id in self.world.busy or other.id in self.world.busy:
                    break   # a real job took one of them: work comes first
                memory = [m["text"] for m in self.mind.recent(me.id, limit=10)]
                msgs = [{"role": "system", "content": _speaker_prompt(me, other, topic, memory)}]
                for who, text in said[-8:]:
                    msgs.append({"role": "assistant" if who == me.id else "user", "content": text})
                if not said:
                    msgs.append({"role": "user", "content": f"(You walk up to {other.name}. "
                                                            "Start the conversation.)"})
                try:
                    reply = await self.world.model_factory(names[me.id]).complete(msgs)
                except ModelError as e:  # Ollama down or the model missing: say so, stop
                    pub("chat", "agent.chat", {"convo": convo, "state": "error", "error": str(e)})
                    break
                line = _clean_line(reply, me.name)
                if not line:
                    continue
                said.append((me.id, line))
                self.mind.add(me.id, "said", line, other=other.id, ref=convo)
                self.mind.add(other.id, "heard", f"{me.name}: {line}", other=me.id, ref=convo)
                pub("chat", "agent.say", {"convo": convo, "agent": me.id, "name": me.name,
                                          "to": other.id, "toName": other.name, "text": line})
        except (ConfigError, KeyError) as e:   # no model set up, or an agent was deleted
            pub("chat", "agent.chat", {"convo": convo, "state": "error", "error": str(e)})
        finally:
            self.talking -= {a.id, b.id}
            for x in (a, b):
                if x.id not in self.world.busy:
                    self.world.status[x.id] = {"status": "idle"}
            pub("chat", "agent.chat", {"convo": convo, "a": a.id, "b": b.id, "state": "end",
                                       "lines": len(said)})

    # --- small talk on its own --------------------------------------------------------------
    def quiet_now(self) -> bool:
        h = self.now_hour()
        return h >= QUIET[0] or h < QUIET[1]

    async def tick(self) -> str | None:
        """Start one small-talk chat if it's allowed now; returns the convo id or None."""
        s = self.settings()
        if not s["on"] or self.quiet_now() or self.world.busy:
            return None
        if self.current is not None and not self.current.done():
            return None
        idle = [a for a in self.world.store.agents() if self.free(a.id)]
        if len(idle) < 2 or not await self.world.list_models():
            return None
        a, b = random.sample(idle, 2)  # noqa: S311
        return self.start(a.id, b.id)

    def run_forever(self) -> None:
        async def loop() -> None:
            await asyncio.sleep(90)            # let the World settle first
            while True:
                try:
                    await self.tick()
                except Exception:              # small talk never takes the World down
                    log.exception("small talk failed")
                await asyncio.sleep(self.settings()["minutes"] * 60)
        self._loop = asyncio.create_task(loop())

    async def shutdown(self) -> None:
        for t in (self._loop, self.current):
            if t is not None and not t.done():
                t.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await t

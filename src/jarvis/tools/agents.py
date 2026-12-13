"""JARVIS and his team in the Agent World.

He knows who the agents are and what each is doing, thinking and saying (from the Worlds server's
real records, never guessed), shows a card about one agent beside his reply and opens a live 3D
preview of its robot, sends the team on jobs, makes two agents talk, and hires the premade team.
Everything goes to this computer's own Worlds server only.
"""

from __future__ import annotations

import asyncio
import re
import webbrowser
from collections.abc import Awaitable, Callable
from typing import Any

from jarvis import worlds_link as W
from jarvis.core.permissions import Risk
from jarvis.tools.base import Param, Tool, ToolBox

PREFIX = "agent_"
# Offered only when the talk is about the agents (keeps the small model's prompt short).
TOPIC = re.compile(
    r"\b(agents?|my team|the team|agent world|planet|atlas|nova|scout|ticker|byte|echo|ledger|"
    r"judge|premade|small talk|"
    r"what(?:'s| is| are)\s+[\w .'-]{1,40}?\s+(?:doing|thinking|saying|working on|up to)|"
    r"(?:doing|thinking|saying) right now|send (?:the|my) team|give (?:the|my) team)\b", re.I)

Draw = Callable[[dict[str, Any]], Awaitable[str]]
BUSY = {"thinking", "planning", "working", "researching", "executing", "communicating"}


async def _get(path: str) -> Any:
    return await asyncio.to_thread(W.get, path)


async def _post(path: str, body: dict[str, Any]) -> Any:
    return await asyncio.to_thread(W.post, path, body)


def _down(e: Exception) -> str:
    return (f"I can't reach the Agent World: {e}. Start the Worlds (JARVIS → Agent World → "
            "Start) and ask again.")


def find(agents: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    """The agent the user means: exact name, then a name that starts with or contains it."""
    n = name.strip().lower()
    if not n:
        return None
    for test in (lambda a: a["name"].lower() == n, lambda a: a["name"].lower().startswith(n),
                 lambda a: n in a["name"].lower(), lambda a: a["name"].lower() in n):
        hits = [a for a in agents if test(a)]
        if len(hits) == 1:
            return hits[0]
    return None


def _names(agents: list[dict[str, Any]]) -> str:
    return ", ".join(a["name"] for a in agents) or "nobody yet"


def team_text(agents: list[dict[str, Any]]) -> str:
    if not agents:
        return ("The Agent World has no agents yet. I can hire the premade team (Atlas, Nova, "
                "Scout, Ticker, Byte, Echo, Ledger and Judge) if you like.")
    lines = []
    for a in agents:
        st = (a.get("live") or {}).get("status", "idle")
        tool = (a.get("live") or {}).get("tool")
        lines.append(f"- {a['name']} ({a['role']}): {st}{f', using {tool}' if tool else ''}")
    busy = sum(1 for a in agents if (a.get("live") or {}).get("status") in BUSY)
    return f"{len(agents)} agents, {busy} busy right now:\n" + "\n".join(lines)


def mind_text(m: dict[str, Any]) -> str:
    a = m["agent"]
    out = [f"{a['name']} ({a['role']}) is {m['doing']}."]
    if m.get("thinking"):
        out.append("Latest thoughts: " + " | ".join(x["text"] for x in m["thinking"][:3]))
    said = [x for x in m.get("saying", []) if x["kind"] == "said"]
    if said:
        to = said[0].get("otherName")
        out.append(f"Last said{f' to {to}' if to else ''}: \"{said[0]['text']}\"")
    work = [x["text"] for x in m.get("memory", []) if x["kind"] in ("job", "task")][:3]
    if work:
        out.append("Remembers: " + " | ".join(work))
    if len(out) == 1:
        out.append("No thoughts or memories yet: it hasn't had a job.")
    return "\n".join(out)


def card_lines(m: dict[str, Any]) -> list[str]:
    def cut(s: str, n: int = 90) -> str:
        return s if len(s) <= n else s[: n - 1] + "…"
    rows = ["What | Now", f"Doing | {cut(m['doing'])}"]
    for x in m.get("thinking", [])[:2]:
        rows.append(f"Thinking | {cut(x['text'])}")
    for x in [y for y in m.get("saying", []) if y["kind"] == "said"][:2]:
        rows.append(f"Said | {cut(x['text'])}")
    for x in [y for y in m.get("memory", []) if y["kind"] in ("job", "task")][:2]:
        rows.append(f"Remembers | {cut(x['text'])}")
    return [r.replace("|", "/", r.count("|") - 1) if r.count("|") > 1 else r for r in rows]


def install(box: ToolBox, draw: Draw | None = None,
            open_page: Callable[[str], Any] = webbrowser.open) -> None:
    async def team(_: dict[str, Any]) -> str:
        try:
            return team_text(await _get("/api/agents"))
        except (W.WorldsDown, ValueError) as e:
            return _down(e)

    async def mind(a: dict[str, Any]) -> str:
        try:
            agents = await _get("/api/agents")
            ag = find(agents, str(a.get("name") or ""))
            if ag is None:
                return f"There's no agent called {a.get('name')!r}. The team: {_names(agents)}."
            m = await _get(f"/api/agents/{ag['id']}/mind")
        except (W.WorldsDown, ValueError) as e:
            return _down(e)
        text = mind_text(m)
        if draw is not None:
            await draw({"kind": "table", "title": f"{ag['name']}, {ag['role']}",
                        "lines": card_lines(m)})
        if a.get("preview") != "no":
            url = W.open_url(agent=ag["id"])
            if url:
                await asyncio.to_thread(open_page, url)
                text += "\n(Opened a live preview of its robot in the Agent World.)"
        return text

    async def job(a: dict[str, Any]) -> str:
        goal = str(a.get("goal") or "").strip()
        try:
            agents = await _get("/api/agents")
            wanted = a.get("team")
            if isinstance(wanted, str):
                wanted = [x for x in re.split(r"[,;]| and ", wanted) if x.strip()]
            if wanted:
                picked, missing = [], []
                for n in wanted:
                    hit = find(agents, str(n))
                    (picked.append(hit) if hit else missing.append(str(n)))
                if missing:
                    return f"No agent called {', '.join(missing)}. The team: {_names(agents)}."
            else:   # everyone who's free
                picked = [x for x in agents if not (x.get("live") or {}).get("run")]
            r = await _post("/api/runs", {"goal": goal, "agents": [x["id"] for x in picked]})
        except (W.WorldsDown, ValueError) as e:
            return f"The job didn't start: {e}"
        return (f"Started the job with {_names(picked)} (job {r['id']}). They're walking to work "
                "now; you can watch them in the Agent World or ask me what one is doing.")

    async def chat(a: dict[str, Any]) -> str:
        try:
            agents = await _get("/api/agents")
            x, y = find(agents, str(a.get("first") or "")), find(agents, str(a.get("second") or ""))
            if x is None or y is None:
                return f"I need two agents from the team: {_names(agents)}."
            await _post("/api/agents/chat", {"a": x["id"], "b": y["id"],
                                             "topic": str(a.get("topic") or "")[:300], "lines": 6})
        except (W.WorldsDown, ValueError) as e:
            return f"They can't talk right now: {e}"
        return (f"{x['name']} and {y['name']} are walking over to talk. Their words show over "
                "their heads in the Agent World and in the Thoughts tab.")

    async def setup(_: dict[str, Any]) -> str:
        try:
            r = await _post("/api/agents/team", {})
        except (W.WorldsDown, ValueError) as e:
            return _down(e)
        hired = [x["name"] for x in r.get("hired", [])]
        return (f"Hired {', '.join(hired)}. They're ready to work." if hired
                else "The whole premade team is already there.")

    box.add(Tool(
        "agent_team", "List the agents in the user's Agent World (your team): their names, roles "
        "and what each is doing right now. Use for 'who's on my team', 'what are my agents "
        "doing'.", Risk.SAFE, team, {}, ()))
    box.add(Tool(
        "agent_mind", "What one agent is doing, thinking and saying right now, and what it "
        "remembers, from its real records. Shows a card beside your reply and opens a live "
        "preview of its robot. Use for 'what is Scout doing', 'what's Ticker thinking'.",
        Risk.MONITOR, mind,
        {"name": Param("string", "The agent's name", max_len=40),
         "preview": Param("string", "Open the 3D preview: yes (default) or no",
                          enum=("yes", "no"), max_len=3)},
        ("name",), summary=lambda a: f"Look at {a.get('name')}'s mind"))
    box.add(Tool(
        "agent_job", "Send the agent team on a job (they plan, do and review it on this PC's "
        "local AI and save the results as files). Give the goal in the user's words; team is "
        "optional (names; leave it out to use everyone who's free). Any team works: a free "
        "manager or reviewer joins when one is missing. To run it later or on repeat, use "
        "reminder_save with kind=job.", Risk.MONITOR, job,
        {"goal": Param("string", "What the team should do", max_len=2000),
         "team": Param("array", "Agent names (optional)", max_len=600,
                       extra={"items": {"type": "string"}})},
        ("goal",), summary=lambda a: f"Agent job: {str(a.get('goal'))[:60]}"))
    box.add(Tool(
        "agent_chat", "Make two agents meet and talk about a topic (on the local AI).",
        Risk.MONITOR, chat,
        {"first": Param("string", "First agent's name", max_len=40),
         "second": Param("string", "Second agent's name", max_len=40),
         "topic": Param("string", "What to talk about (optional)", max_len=300)},
        ("first", "second"), summary=lambda a: f"{a.get('first')} talks with {a.get('second')}"))
    box.add(Tool(
        "agent_setup", "Hire the premade agent team (Atlas manager, Nova planner, Scout "
        "researcher, Ticker stock researcher, Byte coder, Echo content, Ledger numbers, Judge "
        "reviewer). Only adds the ones that are missing.", Risk.MONITOR, setup, {}, (),
        summary=lambda a: "Hire the premade agent team"))

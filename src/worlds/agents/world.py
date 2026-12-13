"""The Agent World inside `python -m worlds`: agents you create, team runs you start, what each
agent is doing right now, and a live event stream. Everything is saved in the Worlds database."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from worlds.agents.llm import Model, OllamaModel, local_models
from worlds.agents.mind import Chatter, MindStore, remember_event
from worlds.agents.models import TEAM, TEMPLATES, ConfigError, validate_agent
from worlds.agents.store import AgentStore
from worlds.agents.team import Team
from worlds.agents.tools import Workspace

log = logging.getLogger("worlds.agents")
MODEL_KEY = "agents.default_model"


class AgentWorld:
    def __init__(self, store: AgentStore, root: Path,
                 get_setting: Callable[[str, Any], Any], set_setting: Callable[[str, Any], None],
                 model_factory: Callable[[str], Model] = OllamaModel,
                 list_models: Callable[[], Awaitable[list[str]]] = local_models) -> None:
        self.store, self.root = store, root
        self.get_setting, self.set_setting = get_setting, set_setting
        self.model_factory, self.list_models = model_factory, list_models
        self.status: dict[str, dict[str, Any]] = {}     # agent id -> live status
        self.busy: dict[str, str] = {}                  # agent id -> run id
        self.tasks: dict[str, asyncio.Task[None]] = {}  # run id -> its asyncio task
        self.teams: dict[str, Team] = {}
        self.subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        # called when a run ends: (run id, state, ok, report, review); may return an awaitable
        self._hooks: set[asyncio.Future[Any]] = set()
        self.on_finish: list[Callable[[str, str, bool, str, str], Any]] = []
        self.run_info: dict[str, tuple[list[str], str]] = {}   # run id -> (team, goal)
        self.mind = MindStore(store.db)
        self.chatter = Chatter(self, self.mind)

    # --- agents -----------------------------------------------------------------------------
    def agents(self) -> list[dict[str, Any]]:
        out = []
        for a in self.store.agents():
            st = self.status.get(a.id, {"status": "idle"})
            out.append({**a.to_dict(), "live": {**st, "run": self.busy.get(a.id, "")}})
        return out

    def create_agent(self, data: dict[str, Any]) -> dict[str, Any]:
        tpl = data.get("template")
        if tpl is not None:
            if tpl not in TEMPLATES:
                raise ConfigError(f"template must be one of {', '.join(TEMPLATES)}")
            data = {**TEMPLATES[tpl], **{k: v for k, v in data.items() if k != "template"}}
        data = {k: v for k, v in data.items() if k != "id"}   # ids are made here
        a = validate_agent(data)
        self.store.save_agent(a)
        return a.to_dict()

    def add_team(self) -> list[dict[str, Any]]:
        """Hire the premade team: every member whose name isn't taken yet. Returns the new ones."""
        have = {a.name.lower() for a in self.store.agents()}
        return [self.create_agent(dict(m)) for m in TEAM if m["name"].lower() not in have]

    def update_agent(self, agent_id: str, data: dict[str, Any]) -> dict[str, Any]:
        old = self.store.agent(agent_id)
        if agent_id in self.busy:
            raise ConfigError("that agent is working: stop its run first")
        a = validate_agent({**old.to_dict(), **data, "id": agent_id})
        self.store.save_agent(a)
        return a.to_dict()

    def delete_agent(self, agent_id: str) -> None:
        if agent_id in self.busy:
            raise ConfigError("that agent is working: stop its run first")
        self.store.delete_agent(agent_id)
        self.status.pop(agent_id, None)
        self.mind.forget(agent_id)

    # --- minds: memory, thinking, saying, doing ---------------------------------------------
    def mind_of(self, agent_id: str) -> dict[str, Any]:
        """One agent's mind, all from real records: what it's doing now, its latest thoughts,
        what it said and heard, and its memory."""
        a = self.store.agent(agent_id)
        live = {**self.status.get(a.id, {"status": "idle"}), "run": self.busy.get(a.id, "")}
        doing = ""
        if live["run"]:
            goal = self.run_info.get(live["run"], ([], ""))[1]
            doing = f"{live['status']} on the job: {goal}" if goal else live["status"]
        elif a.id in self.chatter.talking:
            doing = "talking with another agent"
        mem = self.mind.recent(a.id, limit=80)
        names = {x.id: x.name for x in self.store.agents()}
        for m in mem:
            m["otherName"] = names.get(m["other"], "")
        return {"agent": a.to_dict(), "live": live, "doing": doing or "free time",
                "thinking": [m for m in mem if m["kind"] == "thought"][:12],
                "saying": [m for m in mem if m["kind"] in ("said", "heard")][:20],
                "memory": mem}

    def feed(self, after: int = 0, agent: str | None = None,
             kinds: str = "") -> list[dict[str, Any]]:
        """Everyone's thoughts, words and work, newest first (from the memory log)."""
        ks = tuple(k for k in kinds.split(",") if k) or ("job", "thought", "task", "said", "note")
        out = self.mind.recent(agent or None, ks, 200, after)
        names = {x.id: x.name for x in self.store.agents()}
        for m in out:
            m["name"], m["otherName"] = names.get(m["agent"], "?"), names.get(m["other"], "")
        return out

    def files(self, agent_id: str) -> list[str]:
        self.store.agent(agent_id)
        return Workspace(self.root / agent_id).files()

    # --- models -----------------------------------------------------------------------------
    async def models(self) -> dict[str, Any]:
        return {"local": await self.list_models(), "default": self.get_setting(MODEL_KEY, "")}

    def set_default_model(self, name: str) -> None:
        if not isinstance(name, str) or not re.match(r"^[\w.:/-]{0,80}$", name):
            raise ConfigError("model name has odd characters")
        self.set_setting(MODEL_KEY, name)

    async def _model_names(self, agent_ids: list[str]) -> dict[str, str]:
        """The model each agent will use: its own, else the default, else the first local one."""
        default = self.get_setting(MODEL_KEY, "")
        local: list[str] | None = None
        out = {}
        for aid in agent_ids:
            name = self.store.agent(aid).model or default
            if not name:
                if local is None:
                    local = await self.list_models()
                if not local:
                    raise ConfigError("no local model: start Ollama and download a model "
                                      "(for example `ollama pull qwen2.5:7b`), or set one")
                name = local[0]
            out[aid] = name
        return out

    # --- runs -------------------------------------------------------------------------------
    async def resume_interrupted(self) -> list[str]:
        """Jobs cut off by a restart start again (same goal, same team), each at most once: a
        resumed job that is cut off too stays interrupted, so a crash can't loop."""
        done: dict[str, str] = dict(self.get_setting("agents.resumed", {}) or {})
        started: list[str] = []
        for rid in getattr(self.store, "interrupted", []):
            if rid in done or rid in done.values():
                continue
            try:
                r = self.store.run(rid)
                team = [a for a in (r.get("team") or []) if isinstance(a, str)]
                new = await self.start_run(r["goal"], team)
            except (KeyError, ValueError, ConfigError) as e:
                self.store.add_event(rid, "run.resume_failed", {"error": str(e)[:200]})
                done[rid] = ""
                continue
            done[rid] = new
            self.store.add_event(new, "run.resumed", {"from": rid})
            started.append(new)
        if started or done:
            self.set_setting("agents.resumed", dict(list(done.items())[-200:]))
        return started

    async def start_run(self, goal: Any, agent_ids: Any) -> str:
        if not isinstance(goal, str) or not goal.strip() or len(goal) > 4000:
            raise ConfigError("give the team a goal (up to 4000 characters)")
        if not isinstance(agent_ids, list) or not agent_ids or len(agent_ids) > 20 \
                or not all(isinstance(x, str) for x in agent_ids):
            raise ConfigError("pick the team: a list of agent ids")
        agent_ids = list(dict.fromkeys(agent_ids))
        agents = [self.store.agent(a) for a in agent_ids]
        taken = [a.name for a in agents if a.id in self.busy]
        if taken:
            raise ConfigError(f"already working on another run: {', '.join(taken)}")
        # a team missing a manager or reviewer borrows a free one instead of refusing the job
        have = {a.role for a in agents}
        for need in ("manager", "reviewer"):
            if need in have:
                continue
            extra = next((a for a in self.store.agents() if a.role == need
                          and a.id not in self.busy and a.id not in agent_ids), None)
            if extra is not None:
                agents.append(extra)
                agent_ids.append(extra.id)
                have.add(need)
        names = await self._model_names(agent_ids)
        run_id = uuid.uuid4().hex[:10]
        team = Team(agents, lambda a: self.model_factory(names[a.id]), self.root,
                    self._emitter(run_id))
        self.store.new_run(run_id, goal.strip(), agent_ids)
        self.run_info[run_id] = (agent_ids, goal.strip())
        for a in agent_ids:
            self.busy[a] = run_id
        self.teams[run_id] = team
        self.tasks[run_id] = asyncio.create_task(self._run(run_id, team, goal))
        return run_id

    async def _run(self, run_id: str, team: Team, goal: str) -> None:
        state, ok, report, review, tokens = "failed", False, "", "", 0
        try:
            res = await team.run(goal, run_id)
            ok, report, review, tokens = res.ok, res.report, res.review, res.tokens
            state = "done" if res.ok else "failed"
        except asyncio.CancelledError:
            state, report = "cancelled", "Stopped by you."
            raise
        except Exception as e:  # one broken run never takes the World down
            log.exception("agent run %s crashed", run_id)
            report = f"The run stopped on an error: {type(e).__name__}: {e}"
        finally:
            if team.result is not None:
                tokens = tokens or team.result.tokens
                for t in team.result.tasks:  # anything left unstarted or cut off didn't finish
                    if t.state in ("todo", "running", "blocked"):
                        t.state = "cancelled"
                self.store.save_tasks(run_id, team.result.tasks)
            self.store.finish_run(run_id, state, ok, report, review, tokens)
            for aid in [a for a, r in self.busy.items() if r == run_id]:
                self.busy.pop(aid, None)
                self.status[aid] = {"status": "idle"}
            self.tasks.pop(run_id, None)
            self.teams.pop(run_id, None)
            self._publish(run_id, "run.finished", {"state": state, "ok": ok})
            for hook in list(self.on_finish):
                try:
                    out = hook(run_id, state, ok, report, review)
                    if asyncio.iscoroutine(out):
                        fut = asyncio.ensure_future(out)
                        self._hooks.add(fut)
                        fut.add_done_callback(self._hooks.discard)
                except Exception:  # a listener's bug never breaks the run bookkeeping
                    log.exception("run-finished hook failed")

    def cancel(self, run_id: str) -> None:
        t = self.tasks.get(run_id)
        if t is None:
            self.store.run(run_id)  # KeyError if it doesn't exist
            raise ConfigError("that run isn't running")
        t.cancel()

    def _emitter(self, run_id: str) -> Callable[[str, dict[str, Any]], None]:
        def emit(kind: str, data: dict[str, Any]) -> None:
            if kind == "agent.status" and data.get("agent"):
                self.status[data["agent"]] = {k: data[k] for k in ("status", "task", "tool")
                                              if k in data}
            if kind in ("task.state", "team.started"):
                team = self.teams.get(run_id)
                if team is not None and team.result is not None:
                    self.store.save_tasks(run_id, team.result.tasks)
            team_ids, goal = self.run_info.get(run_id, ([], ""))
            try:
                remember_event(self.mind, run_id, kind, data, team_ids, goal)
            except Exception:  # memory never breaks a run
                log.exception("couldn't save a memory")
            self._publish(run_id, kind, data)
        return emit

    def _publish(self, run_id: str, kind: str, data: dict[str, Any]) -> None:
        e = {**data, "run": run_id, "kind": kind}
        e["id"] = self.store.add_event(run_id, kind, data)
        for q in list(self.subscribers):
            if q.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    q.get_nowait()   # a slow page loses its oldest event, never blocks agents
            q.put_nowait(e)

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=500)
        self.subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        self.subscribers.discard(q)

    async def shutdown(self) -> None:
        await self.chatter.shutdown()
        tasks = list(self.tasks.values())
        for t in tasks:
            t.cancel()
        for t in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await t

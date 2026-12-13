"""Agent World tables in the Worlds database: agents, team runs, their tasks and events."""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from worlds.agents.models import AgentConfig, Task, validate_agent

RUN_STATES = ("running", "done", "failed", "cancelled", "interrupted")


class AgentStore:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db
        db.executescript("""
        CREATE TABLE IF NOT EXISTS agents(
            id TEXT PRIMARY KEY, config TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS agent_runs(
            id TEXT PRIMARY KEY, goal TEXT NOT NULL, state TEXT NOT NULL, ok INTEGER NOT NULL,
            report TEXT NOT NULL DEFAULT '', review TEXT NOT NULL DEFAULT '',
            tokens INTEGER NOT NULL DEFAULT 0, team TEXT NOT NULL,
            created REAL NOT NULL, finished REAL);
        CREATE TABLE IF NOT EXISTS agent_tasks(
            id TEXT PRIMARY KEY, run TEXT NOT NULL, pos INTEGER NOT NULL, data TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS agent_tasks_run ON agent_tasks(run, pos);
        CREATE TABLE IF NOT EXISTS agent_events(
            id INTEGER PRIMARY KEY, ts REAL NOT NULL, run TEXT NOT NULL, kind TEXT NOT NULL,
            data TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS agent_events_run ON agent_events(run, id);
        """)
        # a run that was going when the World stopped did not finish: say so, never "done"
        # (the World may start it again once; see AgentWorld.resume_interrupted)
        self.interrupted = [r[0] for r in db.execute(
            "SELECT id FROM agent_runs WHERE state='running' ORDER BY created")]
        db.execute("UPDATE agent_runs SET state='interrupted', finished=? WHERE state='running'",
                   (time.time(),))

    # --- agents -----------------------------------------------------------------------------
    def agents(self) -> list[AgentConfig]:
        rows = self.db.execute("SELECT config FROM agents ORDER BY created").fetchall()
        return [validate_agent(json.loads(r[0])) for r in rows]

    def agent(self, agent_id: str) -> AgentConfig:
        row = self.db.execute("SELECT config FROM agents WHERE id=?", (agent_id,)).fetchone()
        if row is None:
            raise KeyError("no such agent")
        return validate_agent(json.loads(row[0]))

    def save_agent(self, a: AgentConfig) -> None:
        self.db.execute(
            "INSERT INTO agents(id, config, created) VALUES(?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET config=excluded.config",
            (a.id, json.dumps(a.to_dict()), time.time()))

    def delete_agent(self, agent_id: str) -> None:
        if self.db.execute("DELETE FROM agents WHERE id=?", (agent_id,)).rowcount == 0:
            raise KeyError("no such agent")

    # --- runs -------------------------------------------------------------------------------
    def new_run(self, run_id: str, goal: str, team: list[str]) -> None:
        self.db.execute(
            "INSERT INTO agent_runs(id, goal, state, ok, team, created) VALUES(?,?,?,?,?,?)",
            (run_id, goal, "running", 0, json.dumps(team), time.time()))

    def finish_run(self, run_id: str, state: str, ok: bool, report: str, review: str,
                   tokens: int) -> None:
        assert state in RUN_STATES
        self.db.execute(
            "UPDATE agent_runs SET state=?, ok=?, report=?, review=?, tokens=?, finished=? "
            "WHERE id=?", (state, int(ok), report, review, tokens, time.time(), run_id))

    def save_tasks(self, run_id: str, tasks: list[Task]) -> None:
        with self.db:
            for i, t in enumerate(tasks):
                self.db.execute(
                    "INSERT INTO agent_tasks(id, run, pos, data) VALUES(?,?,?,?) "
                    "ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                    (t.id, run_id, i, json.dumps(t.to_dict())))

    def runs(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.db.execute(
            "SELECT * FROM agent_runs ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        return [self._run(r) for r in rows]

    def run(self, run_id: str) -> dict[str, Any]:
        r = self.db.execute("SELECT * FROM agent_runs WHERE id=?", (run_id,)).fetchone()
        if r is None:
            raise KeyError("no such run")
        out = self._run(r)
        out["tasks"] = [json.loads(x[0]) for x in self.db.execute(
            "SELECT data FROM agent_tasks WHERE run=? ORDER BY pos", (run_id,))]
        return out

    @staticmethod
    def _run(r: sqlite3.Row) -> dict[str, Any]:
        d = dict(r)
        d["ok"] = bool(d["ok"])
        d["team"] = json.loads(d["team"])
        return d

    # --- events -----------------------------------------------------------------------------
    def add_event(self, run_id: str, kind: str, data: dict[str, Any]) -> int:
        cur = self.db.execute("INSERT INTO agent_events(ts, run, kind, data) VALUES(?,?,?,?)",
                              (time.time(), run_id, kind, json.dumps(data)))
        return int(cur.lastrowid or 0)

    def events(self, run_id: str, after: int = 0, limit: int = 500) -> list[dict[str, Any]]:
        rows = self.db.execute(
            "SELECT id, ts, kind, data FROM agent_events WHERE run=? AND id>? ORDER BY id "
            "LIMIT ?", (run_id, after, limit)).fetchall()
        return [{"id": r[0], "ts": r[1], "kind": r[2], **json.loads(r[3])} for r in rows]

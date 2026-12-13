"""A team working a goal: the manager splits it into tasks, agents work them in dependency order
(independent tasks at the same time), the reviewer checks the results, the manager reports.

Real results only: a task is done when its agent's answer passed its check; anything that failed
is reported as failed, and tasks that depended on it are not started."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from worlds.agents.llm import Model, ModelError
from worlds.agents.models import ROLES, AgentConfig, ConfigError, Task, validate_task
from worlds.agents.runtime import AgentRunner, Emit, _nothing, parse_reply
from worlds.agents.tools import Workspace

MAX_TASKS = 8
TASK_TRIES = 3          # a task is tried this often (same agent, then another) before it fails


@dataclass
class TeamResult:
    goal: str
    ok: bool
    report: str
    review: str = ""
    tasks: list[Task] = field(default_factory=list)
    tokens: int = 0
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "goal": self.goal, "ok": self.ok, "report": self.report,
                "review": self.review, "tokens": self.tokens,
                "tasks": [t.to_dict() for t in self.tasks]}


# local models invent role names ("video editor", "coder", "QA"): map them to the real roles
# instead of throwing the whole plan away
_ROLE_WORDS = (
    ("researcher", ("research", "analys", "investigat", "fact", "search", "study", "data")),
    ("writer", ("writ", "script", "author", "copy", "content", "blog", "story", "editor", "lyric")),
    ("planner", ("plan", "design", "architect", "outline", "strateg", "organi", "schedul")),
    ("reviewer", ("review", "test", "qa", "check", "verif", "audit")),
    ("specialist", ("develop", "code", "coder", "program", "engineer", "build", "video", "edit",
                    "artist", "music", "model", "special", "creat", "produc", "animat")),
)


def fit_role(raw: Any, have: list[str] | None = None) -> str:
    """The real role closest to what the model wrote; "" (any worker) when nothing fits.
    With `have`, only roles someone on the team has count (a reviewer role becomes "")."""
    word = str(raw or "").strip().lower()[:60]
    if not word:
        return ""
    pick = word if word in ROLES else next(
        (role for role, keys in _ROLE_WORDS if any(k in word for k in keys)), "")
    if pick in ("manager", "reviewer"):
        pick = ""   # those don't take worker tasks
    if have is not None and pick not in have:
        pick = ""
    return pick


def plan_from_reply(text: str, run_id: str, have: list[str] | None = None) -> list[Task]:
    """Tasks from the manager's JSON plan; depends_on may use task numbers (1-based).
    Forgiving about small mistakes (role names, a missing title) so a plan isn't lost to them."""
    obj = parse_reply(text)
    raw = obj.get("tasks") if obj else None
    if not isinstance(raw, list) or not raw:
        raise ConfigError("the manager's plan had no tasks")
    tasks: list[Task] = []
    for i, d in enumerate(raw[:MAX_TASKS]):
        if not isinstance(d, dict):
            raise ConfigError(f"task {i + 1} isn't an object")
        deps = d.get("depends_on", [])
        title = str(d.get("title") or d.get("name") or d.get("task") or d.get("detail")
                    or "").strip()
        d = {**d, "title": title[:200], "role": fit_role(d.get("role"), have), "depends_on": [],
             "goal": run_id}
        t = validate_task(d)
        if isinstance(deps, list):
            for n in deps:
                if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= i:
                    t.depends_on.append(tasks[n - 1].id)   # only earlier tasks: no cycles
        tasks.append(t)
    return tasks


class Team:
    def __init__(self, agents: list[AgentConfig], model_for: Callable[[AgentConfig], Model],
                 workspace_root: Path, emit: Emit = _nothing) -> None:
        self.agents, self.model_for, self.root, self.emit = agents, model_for, workspace_root, emit
        if not agents:
            raise ConfigError("pick at least one agent")
        # any team works: missing roles are covered by whoever is there (the first agent acts
        # as manager, the manager reviews if there's no reviewer, and works if nobody else can)
        self.manager = next((a for a in agents if a.role == "manager"), agents[0])
        self.reviewer = next((a for a in agents if a.role == "reviewer"), None) or self.manager
        self.workers = [a for a in agents if a is not self.manager and a is not self.reviewer] \
            or [a for a in agents if a is not self.reviewer] or [self.manager]
        self._load: dict[str, int] = {}
        self.result: TeamResult | None = None
        self._started = time.time()

    def workspace(self, agent: AgentConfig) -> Workspace:
        return Workspace(self.root / agent.id)

    def assign(self, task: Task) -> AgentConfig:
        """The agent with the wanted role (least busy first), else any worker."""
        if task.agent:
            for a in self.workers:
                if a.id == task.agent:
                    return a
        pool = [a for a in self.workers if a.role == task.role] or self.workers
        pick = min(pool, key=lambda a: self._load.get(a.id, 0))
        self._load[pick.id] = self._load.get(pick.id, 0) + 1
        return pick

    def _task(self, t: Task, state: str, **extra: Any) -> None:
        t.state = state
        self.emit("task.state", {"task": t.id, "title": t.title, "state": state,
                                 "agent": t.agent, **extra})

    async def _ask(self, agent: AgentConfig, prompt: str) -> str:
        msgs = [{"role": "system", "content": f"You are {agent.name}, the {agent.role}. "
                 f"{agent.instructions}"}, {"role": "user", "content": prompt}]
        return await self.model_for(agent).complete(msgs)

    async def run(self, goal: str, run_id: str = "") -> TeamResult:
        goal = goal.strip()[:4000]
        result = TeamResult(goal=goal, ok=False, report="")
        if run_id:
            result.id = run_id
        self.result = result  # live view of the run (tasks fill in as it plans and works)
        self._started = time.time() - 1   # files written from here on belong to this run
        self.emit("team.started", {"run": result.id, "goal": goal})
        roles = sorted({a.role for a in self.workers})
        self.emit("agent.status", {"agent": self.manager.id, "name": self.manager.name,
                                   "status": "planning", "task": ""})
        ask = (f"Goal: {goal}\n\nSplit it into as few tasks as the goal really needs (1-3 for "
               f"a small goal, never more than {MAX_TASKS}) for your team "
               f"(roles: {', '.join(roles)}). Use only those role words. Reply with ONE JSON "
               'object: {"tasks": [{"title": "...", "detail": "what done looks like", '
               '"role": "<role>", "depends_on": [<earlier task numbers>]}]}')
        problem = ""
        for attempt in range(3):   # a bad plan is retried with what was wrong, not given up on
            try:
                plan = await self._ask(self.manager, ask + (
                    f"\n\nYour last plan couldn't be used: {problem}. Fix that."
                    if problem else ""))
                result.tasks = plan_from_reply(plan, result.id, roles)
                break
            except ConfigError as e:
                problem = str(e)
                self.emit("agent.status", {"agent": self.manager.id, "name": self.manager.name,
                                           "status": "planning",
                                           "task": f"replanning: {problem}"[:120]})
            except ModelError as e:
                problem = str(e)
                if attempt:   # the model itself is down (twice): nothing to plan with
                    result.report = f"The manager couldn't plan this: {e}"
                    self.emit("team.finished", {"run": result.id, "ok": False})
                    return result
                await asyncio.sleep(2)
        if not result.tasks:
            # three unusable plans: do the goal as one task rather than give up
            result.tasks = [validate_task({"title": goal[:200], "detail": goal,
                                           "role": roles[0] if roles else "", "goal": result.id})]
        for t in result.tasks:
            t.agent = self.assign(t).id
            self._task(t, "todo")
        await self._work(result)
        await self._finish(result)
        self.emit("team.finished", {"run": result.id, "ok": result.ok})
        return result

    async def _work(self, result: TeamResult) -> None:
        by_id = {t.id: t for t in result.tasks}
        agents = {a.id: a for a in self.workers}
        busy: set[str] = set()   # one task per agent at a time
        while True:
            for t in result.tasks:  # anything waiting on a failure can't start
                if t.state == "todo" and any(by_id[d].state in ("failed", "cancelled")
                                             for d in t.depends_on):
                    t.error = "an earlier task it needs failed"
                    self._task(t, "cancelled")
            ready = [t for t in result.tasks if t.state == "todo" and t.agent not in busy
                     and all(by_id[d].state == "done" for d in t.depends_on)]
            running = [t for t in result.tasks if t.state == "running"]
            if not ready and not running:
                return
            picked: list[Task] = []
            for t in ready:
                if t.agent not in busy:
                    busy.add(t.agent)
                    picked.append(t)

            async def one(t: Task) -> None:
                first = t.agent
                ctx = "\n\n".join(f"[{by_id[d].title}]\n{by_id[d].result}" for d in t.depends_on)
                for attempt in range(TASK_TRIES):
                    # recovery, not giving up: try 2 is the same agent told what went wrong,
                    # try 3 is another worker with a different approach
                    if attempt == 2:
                        other = next((w for w in self.workers if w.id != first
                                      and w.id not in busy), None)
                        if other is not None:
                            t.agent = other.id
                    a = agents.get(t.agent) or next(w for w in self.workers if w.id == t.agent)
                    self._task(t, "running", attempt=attempt + 1)
                    note = "" if not attempt else (
                        f"\n\nAn earlier try at this task failed: {t.error}. Don't repeat it: "
                        "take a different, simpler approach and finish with a real answer.")
                    runner = AgentRunner(a, self.model_for(a), self.workspace(a), self.emit)
                    r = await runner.run(t, ctx + note)
                    t.attempts += 1
                    t.tokens += r.tokens
                    t.seconds += r.seconds
                    result.tokens += r.tokens
                    t.result, t.error = r.answer, r.error
                    if r.ok:
                        break
                    self.emit("task.retry", {"task": t.id, "title": t.title, "agent": t.agent,
                                             "attempt": attempt + 1,
                                             "error": (r.error or "")[:200]})
                busy.discard(first)
                busy.discard(t.agent)
                if not r.ok:   # escalate: the manager sees it in the report
                    self.emit("agent.status", {"agent": self.manager.id,
                                               "name": self.manager.name, "status": "escalated",
                                               "task": f"{t.title}: failed {TASK_TRIES} tries"})
                self._task(t, "done" if r.ok else "failed", error=r.error,
                           result=(t.result or "")[:600])

            await asyncio.gather(*(one(t) for t in picked))

    def _written_files(self, per_file: int = 2500, limit: int = 8) -> str:
        """The real contents of files the workers wrote during this run."""
        out: list[str] = []
        for a in self.workers:
            ws = self.workspace(a)
            for rel in ws.files():
                p = ws.root / rel
                if p.stat().st_mtime < self._started or len(out) >= limit:
                    continue
                text = p.read_text(encoding="utf-8", errors="replace")
                out.append(f"--- {a.name}: {rel} ---\n{text[:per_file]}")
        return "\n\n".join(out) or "(no files were written)"

    async def _finish(self, result: TeamResult) -> None:
        done = [t for t in result.tasks if t.state == "done"]
        summary = "\n\n".join(f"Task: {t.title}\nState: {t.state}\n"
                              f"{t.result if t.state == 'done' else 'Error: ' + t.error}"
                              for t in result.tasks)
        all_done = len(done) == len(result.tasks)
        if self.reviewer and done:
            try:
                result.review = (await self._ask(self.reviewer, (
                    f"Goal: {result.goal}\n\nWhat the agents say they did:\n{summary[:10000]}"
                    f"\n\nThe files they actually wrote (check these, not their claims):\n"
                    f"{self._written_files()}\n\nDo the real results meet the goal? Start your "
                    "answer with PASS or FAIL, then the reasons."))).strip()
            except ModelError as e:
                result.review = f"(review couldn't run: {e})"
        passed = bool(self.reviewer) and result.review.upper().startswith("PASS")
        result.ok = all_done and passed
        try:
            result.report = (await self._ask(self.manager, (
                f"Goal: {result.goal}\n\nTask results:\n{summary[:12000]}\n\n"
                f"Review: {result.review or '(no reviewer)'}\n\nWrite the final report for the "
                "user: what was done, the result, and honestly what failed or is missing.")))
            result.report = result.report.strip()
        except ModelError as e:
            result.report = f"(the manager couldn't write the report: {e})\n\n{summary}"

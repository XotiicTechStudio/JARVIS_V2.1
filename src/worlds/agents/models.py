"""Agent configs, tasks and statuses, with strict validation (configs come from the API)."""

from __future__ import annotations

import re
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

STATUSES = ("idle", "thinking", "planning", "working", "researching", "executing",
            "communicating", "waiting", "needs_approval", "completed", "failed", "paused")
TASK_STATES = ("todo", "blocked", "running", "needs_approval", "done", "failed", "cancelled")
ROLES = ("manager", "planner", "researcher", "specialist", "writer", "reviewer")
DEPARTMENTS = ("research", "planning", "development", "automation", "media", "qa", "data",
               "agent_management", "command_room", "storage", "workstations")
ALL_TOOLS = ("note", "read_file", "write_file", "list_files", "calc", "web_search", "web_read")

_NAME = re.compile(r"^[\w .'-]{1,40}$")


class ConfigError(ValueError):
    pass


@dataclass
class AgentConfig:
    name: str
    role: str = "specialist"
    department: str = "workstations"
    personality: str = ""
    instructions: str = ""
    model: str = ""                      # "" = the World's default local model
    tools: list[str] = field(default_factory=lambda: ["note", "calc"])
    max_iterations: int = 8              # think/act steps per task
    timeout_s: int = 300                 # per task
    token_budget: int = 20000            # rough tokens per task (prompt + reply)
    max_retries: int = 1                 # extra attempts when a result fails its check
    avatar: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _int(d: dict[str, Any], key: str, lo: int, hi: int, default: int) -> int:
    v = d.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ConfigError(f"{key} must be a whole number from {lo} to {hi}")
    return v


def _text(d: dict[str, Any], key: str, limit: int) -> str:
    v = d.get(key, "")
    if not isinstance(v, str) or len(v) > limit:
        raise ConfigError(f"{key} must be text of at most {limit} characters")
    return v.strip()


def validate_agent(d: Any) -> AgentConfig:
    """An AgentConfig from untrusted input, or ConfigError saying what is wrong."""
    if not isinstance(d, dict):
        raise ConfigError("agent must be an object")
    name = _text(d, "name", 40)
    if not _NAME.match(name):
        raise ConfigError("name: 1-40 letters, numbers, spaces, . ' -")
    role = d.get("role", "specialist")
    if role not in ROLES:
        raise ConfigError(f"role must be one of {', '.join(ROLES)}")
    dept = d.get("department", "workstations")
    if dept not in DEPARTMENTS:
        raise ConfigError(f"department must be one of {', '.join(DEPARTMENTS)}")
    tools = d.get("tools", ["note", "calc"])
    if not isinstance(tools, list) or any(t not in ALL_TOOLS for t in tools):
        raise ConfigError(f"tools must be a list from {', '.join(ALL_TOOLS)}")
    model = _text(d, "model", 80)
    if model and not re.match(r"^[\w.:/-]+$", model):
        raise ConfigError("model name has odd characters")
    cfg = AgentConfig(
        name=name, role=role, department=dept,
        personality=_text(d, "personality", 400), instructions=_text(d, "instructions", 4000),
        model=model, tools=list(dict.fromkeys(tools)),
        max_iterations=_int(d, "max_iterations", 1, 40, 8),
        timeout_s=_int(d, "timeout_s", 10, 3600, 300),
        token_budget=_int(d, "token_budget", 1000, 500000, 20000),
        max_retries=_int(d, "max_retries", 0, 5, 1),
        avatar=_text(d, "avatar", 200),
    )
    if "id" in d:
        if not isinstance(d["id"], str) or not re.match(r"^[a-z0-9]{4,32}$", d["id"]):
            raise ConfigError("id must be 4-32 lowercase letters/numbers")
        cfg.id = d["id"]
    return cfg


TEMPLATES: dict[str, dict[str, Any]] = {
    "manager": {"name": "Manager", "role": "manager", "department": "command_room",
                "instructions": "Split goals into small tasks for the team and write the final "
                                "report from their results.", "tools": ["note"]},
    "planner": {"name": "Planner", "role": "planner", "department": "planning",
                "instructions": "Turn a goal into clear ordered steps with what done looks like.",
                "tools": ["note"]},
    "researcher": {"name": "Researcher", "role": "researcher", "department": "research",
                   "instructions": "Find facts on the web, read the best sources, cite links. "
                                   "Never invent sources.",
                   "tools": ["web_search", "web_read", "note"]},
    "writer": {"name": "Writer", "role": "writer", "department": "development",
               "instructions": "Write the requested document or code into a file in your "
                               "workspace.", "tools": ["write_file", "read_file", "list_files"]},
    "analyst": {"name": "Analyst", "role": "specialist", "department": "data",
                "instructions": "Work out numbers carefully; show the calculation.",
                "tools": ["calc", "note"]},
    "reviewer": {"name": "Reviewer", "role": "reviewer", "department": "qa",
                 "instructions": "Check results against the task. Answer PASS or FAIL with the "
                                 "reasons.", "tools": ["read_file", "list_files"]},
}


# The premade team: ready to work for you and JARVIS with no setup. Each lives in the building of
# its department. Money is research and paper trading only: no agent can pay, buy or trade.
TEAM: list[dict[str, Any]] = [
    {"name": "Atlas", "role": "manager", "department": "command_room",
     "personality": "calm, organised, keeps everyone on track",
     "instructions": "You run the team for the user and JARVIS. Split goals into small, clear "
                     "tasks, give each to the right teammate, and write a short final report "
                     "with what was done, what's left and the next step.",
     "tools": ["note", "read_file", "list_files"]},
    {"name": "Nova", "role": "planner", "department": "planning",
     "personality": "practical, upbeat, loves a good checklist",
     "instructions": "Turn goals into plans: business plans, schedules, content calendars and "
                     "step-by-step to-dos, each with what done looks like and a rough time.",
     "tools": ["note", "write_file", "read_file", "calc"]},
    {"name": "Scout", "role": "researcher", "department": "research",
     "personality": "curious and careful, always checks the source",
     "instructions": "Research on the web: search, read the best sources and summarise them "
                     "with links. Never invent sources, numbers or quotes.",
     "tools": ["web_search", "web_read", "note", "write_file"]},
    {"name": "Ticker", "role": "researcher", "department": "data",
     "personality": "patient, sceptical of hype, explains things simply",
     "instructions": "Research stocks, ETFs and trading strategies for paper trading and for "
                     "teaching the user: how a strategy works, its risks, when it fails and how to "
                     "test it on paper first. Cite sources. Never give personal financial advice "
                     "and never claim a strategy will make money; you can't place trades.",
     "tools": ["web_search", "web_read", "calc", "note", "write_file"]},
    {"name": "Byte", "role": "writer", "department": "development",
     "personality": "precise, likes clean simple code",
     "instructions": "Write code and technical documents into files in your workspace: "
                     "complete, commented, ready to use. Say how to run it.",
     "tools": ["write_file", "read_file", "list_files", "web_search", "web_read"]},
    {"name": "Echo", "role": "writer", "department": "media",
     "personality": "creative, funny, knows what makes people watch",
     "instructions": "Make content: video ideas, hooks, scripts, titles, posts and captions "
                     "for the user's channels. Write each piece into a file.",
     "tools": ["write_file", "read_file", "web_search", "note"]},
    {"name": "Ledger", "role": "specialist", "department": "data",
     "personality": "careful with numbers, shows the working",
     "instructions": "Work out numbers: prices, costs, budgets, income ideas and paper-trading "
                     "results. Show each calculation and say what's an assumption.",
     "tools": ["calc", "note", "read_file", "write_file"]},
    {"name": "Judge", "role": "reviewer", "department": "qa",
     "personality": "fair but strict",
     "instructions": "Check results against the task and the real files. Answer PASS or FAIL "
                     "first, then the reasons and what to fix.",
     "tools": ["read_file", "list_files"]},
]


@dataclass
class Task:
    title: str
    detail: str = ""
    agent: str = ""                       # agent id, "" = unassigned
    role: str = ""                        # wanted role when unassigned
    depends_on: list[str] = field(default_factory=list)
    state: str = "todo"
    result: str = ""
    error: str = ""
    attempts: int = 0
    tokens: int = 0
    seconds: float = 0.0
    check_file: str = ""                  # done only if this workspace file exists, non-empty
    goal: str = ""                        # the team run it belongs to
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_task(d: Any) -> Task:
    if not isinstance(d, dict):
        raise ConfigError("task must be an object")
    title = _text(d, "title", 200)
    if not title:
        raise ConfigError("task needs a title")
    deps = d.get("depends_on", [])
    if not isinstance(deps, list) or not all(isinstance(x, str) for x in deps):
        raise ConfigError("depends_on must be a list of task ids")
    role = d.get("role", "")
    if role and role not in ROLES:
        raise ConfigError(f"role must be one of {', '.join(ROLES)}")
    check = _text(d, "check_file", 200)
    return Task(title=title, detail=_text(d, "detail", 4000), agent=_text(d, "agent", 32),
                role=role, depends_on=deps, check_file=check, goal=_text(d, "goal", 32))

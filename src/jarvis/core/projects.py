"""Project planner: JARVIS turns an idea into a plan (goals, steps with time estimates, parts and
materials, tools, risks) and keeps it as a project with a checklist. Plans are saved as JSON in
the JARVIS files folder (Projects/), so they survive restarts and are easy to back up."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

Generate = Callable[[str, str], Awaitable[str]]

PLAN_PROMPT = (
    "You are JARVIS, an expert engineer and project planner. Turn the user's idea into a "
    "practical, buildable plan. Reply with ONLY one JSON object, no other text, with keys:\n"
    '"title" (short), "summary" (2-3 sentences), "goals" (list of strings), '
    '"steps" (list of {"name", "details", "hours" number}), '
    '"parts" (list of {"name", "qty", "note"}: materials, components, software), '
    '"tools" (list of strings), "risks" (list of strings), "first_step" (string).\n'
    "Be concrete: real part names, sizes and amounts; 5-12 steps in build order; honest hour "
    "estimates. If research notes are given, use them.")

MAX_IDEA = 2000


def _id(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "project"
    return f"{slug}-{int(time.time())}"


def parse_plan(text: str) -> dict[str, Any]:
    """The brain's reply -> a clean plan dict (tolerates code fences and extra words)."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("the brain did not return a plan")
    raw = json.loads(m.group(0))
    if not isinstance(raw, dict):
        raise ValueError("the plan was not an object")

    def strs(v: Any, n: int = 20) -> list[str]:
        return [str(x)[:300] for x in v][:n] if isinstance(v, list) else []

    steps = []
    for s in raw.get("steps") or []:
        if isinstance(s, dict) and s.get("name"):
            try:
                hours = float(s.get("hours") or 0)
            except (TypeError, ValueError):
                hours = 0.0
            steps.append({"name": str(s["name"])[:120],
                          "details": str(s.get("details", ""))[:600],
                          "hours": max(0.0, min(hours, 1000.0)), "done": False})
        elif isinstance(s, str):
            steps.append({"name": s[:120], "details": "", "hours": 0.0, "done": False})
    parts = []
    for p in raw.get("parts") or []:
        if isinstance(p, dict) and p.get("name"):
            parts.append({"name": str(p["name"])[:120], "qty": str(p.get("qty", ""))[:40],
                          "note": str(p.get("note", ""))[:200]})
        elif isinstance(p, str):
            parts.append({"name": p[:120], "qty": "", "note": ""})
    if not steps:
        raise ValueError("the plan had no steps")
    return {"title": str(raw.get("title") or "Project")[:80],
            "summary": str(raw.get("summary") or "")[:800], "goals": strs(raw.get("goals"), 10),
            "steps": steps[:20], "parts": parts[:40], "tools": strs(raw.get("tools")),
            "risks": strs(raw.get("risks"), 10),
            "first_step": str(raw.get("first_step") or "")[:300]}


class Projects:
    def __init__(self, folder: Path, generate: Generate) -> None:
        self.folder = folder
        self.generate = generate

    def _path(self, pid: str) -> Path:
        if not re.fullmatch(r"[a-z0-9-]{1,60}", pid):
            raise ValueError("bad project id")
        return self.folder / f"{pid}.json"

    def list(self) -> list[dict[str, Any]]:
        out = []
        if self.folder.is_dir():
            for f in sorted(self.folder.glob("*.json"), key=lambda p: p.stat().st_mtime,
                            reverse=True):
                try:
                    out.append(json.loads(f.read_text(encoding="utf-8")))
                except (OSError, ValueError):
                    continue
        return out

    def get(self, pid: str) -> dict[str, Any]:
        return dict(json.loads(self._path(pid).read_text(encoding="utf-8")))

    def save(self, plan: dict[str, Any]) -> dict[str, Any]:
        self.folder.mkdir(parents=True, exist_ok=True)
        plan["updated"] = time.time()
        self._path(plan["id"]).write_text(json.dumps(plan, indent=1), encoding="utf-8")
        return plan

    async def plan(self, idea: str, research: str = "") -> dict[str, Any]:
        idea = " ".join(idea.split())[:MAX_IDEA]
        if len(idea) < 3:
            raise ValueError("describe the project in a few words")
        prompt = f"Idea: {idea}" + (f"\n\nResearch notes:\n{research[:6000]}" if research else "")
        last: Exception | None = None
        for _ in range(2):  # one retry when the brain's JSON is broken
            try:
                plan = parse_plan(await self.generate(PLAN_PROMPT, prompt))
                break
            except (ValueError, json.JSONDecodeError) as e:
                last = e
        else:
            raise ValueError(f"couldn't make a plan: {last}")
        plan.update({"id": _id(plan["title"]), "idea": idea, "created": time.time()})
        return self.save(plan)

    def tick(self, pid: str, step: int, done: bool) -> dict[str, Any]:
        plan = self.get(pid)
        if not 0 <= step < len(plan["steps"]):
            raise ValueError("no such step")
        plan["steps"][step]["done"] = bool(done)
        return self.save(plan)

    def delete(self, pid: str) -> None:
        self._path(pid).unlink(missing_ok=True)


def summary_text(plan: dict[str, Any]) -> str:
    steps = "\n".join(f"{i}. {s['name']} (~{s['hours']:g} h)"
                      for i, s in enumerate(plan["steps"], 1))
    parts = ", ".join(f"{p['qty']} {p['name']}".strip() for p in plan["parts"][:12])
    hours = sum(s["hours"] for s in plan["steps"])
    return (f"Project saved: {plan['title']} (about {hours:g} hours).\n{plan['summary']}\n"
            f"Steps:\n{steps}\nParts: {parts or 'none listed'}\n"
            f"First step: {plan['first_step']}\n(It's on the Projects page with a checklist.)")

"""Project planner: a brain's JSON becomes a saved plan with a checklist."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jarvis.core.projects import Projects, parse_plan, summary_text

PLAN = {"title": "Desk lamp", "summary": "A small LED lamp.", "goals": ["light"],
        "steps": [{"name": "Design", "details": "sketch", "hours": 2},
                  {"name": "Print", "details": "PLA", "hours": "5"}],
        "parts": [{"name": "LED strip", "qty": "1 m", "note": "5 V"}], "tools": ["3D printer"],
        "risks": ["heat"], "first_step": "Measure the desk"}


def test_parse_tolerates_fences_and_extra_words() -> None:
    p = parse_plan("Sure!\n```json\n" + json.dumps(PLAN) + "\n```")
    assert p["title"] == "Desk lamp" and p["steps"][1]["hours"] == 5.0
    assert all(s["done"] is False for s in p["steps"])
    with pytest.raises(ValueError):
        parse_plan("no plan here")


async def test_plan_save_tick_delete(tmp_path: Path) -> None:
    async def gen(system: str, prompt: str) -> str:
        assert "Idea: a desk lamp" in prompt
        return json.dumps(PLAN)

    pr = Projects(tmp_path, gen)
    plan = await pr.plan("a desk lamp")
    assert pr.list()[0]["id"] == plan["id"]
    assert pr.tick(plan["id"], 0, True)["steps"][0]["done"] is True
    assert "Desk lamp" in summary_text(plan)
    with pytest.raises(ValueError):
        pr.get("../../etc")
    pr.delete(plan["id"])
    assert pr.list() == []


async def test_planner_tool_is_available(services) -> None:
    assert "plan_project" in services.chat.tools.tools

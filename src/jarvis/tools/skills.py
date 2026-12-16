"""Skill tools: howto_list / howto_read always; skill_save when the talk is about it; skill_forget
waits for the user's approval (it deletes a file)."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from jarvis.core.permissions import Risk
from jarvis.core.skills import SkillError, Skills
from jarvis.tools.base import Param, Tool, ToolBox

PREFIX = "skill_"
TOPIC = re.compile(r"\b(skill|skills|remember how|how to do (this|that)|learn (this|how)|"
                   r"save (this|the steps|how)|next time|forget (the|that|this) (skill|how))\b",
                   re.I)


def install(box: ToolBox, skills: Skills) -> None:
    async def listing(a: dict[str, Any]) -> str:
        found = await asyncio.to_thread(skills.list)
        if not found:
            return "No skills saved yet. The user can teach one: 'remember how to do this'."
        return "Skills (read one with howto_read before doing that task):\n" + "\n".join(
            f"- {s.slug}: {s.description}" for s in found[:60])

    async def read(a: dict[str, Any]) -> str:
        s = await asyncio.to_thread(skills.find, str(a["name"]))
        if s is None:
            return f"No skill called {a['name']!r}. howto_list shows them."
        return f"Skill {s.name} ({s.description}). Follow these steps:\n{s.steps}"

    async def save(a: dict[str, Any]) -> str:
        try:
            s, new = await asyncio.to_thread(skills.save, str(a["name"]),
                                             str(a.get("description") or ""), str(a["steps"]))
        except (SkillError, OSError) as e:
            return f"Not saved: {e}."
        return f"{'Learned' if new else 'Updated'} the skill {s.slug}."

    async def forget(a: dict[str, Any]) -> str:
        s = await asyncio.to_thread(skills.delete, str(a["name"]))
        return f"Removed the skill {s.slug}." if s else f"No skill called {a['name']!r}."

    box.add(Tool("howto_list", "List the how-to skills the user taught you (check before a task "
                 "they may have shown you how to do).", Risk.SAFE, listing, {}, (),
                 summary=lambda a: "List skills"))
    box.add(Tool("howto_read", "Read one saved skill's steps, then follow them.", Risk.SAFE, read,
                 {"name": Param("string", "The skill's name", max_len=60)}, ("name",),
                 summary=lambda a: f"Read skill {a.get('name')}"))
    box.add(Tool(
        "skill_save", "Save a skill when the user says 'remember how to do this': name (2-5 "
        "words), description (when to use it, one line), steps (short numbered steps that "
        "worked, with exact app/menu/site names). Same name replaces it. Never passwords, keys "
        "or personal details.", Risk.SAFE, save,
        {"name": Param("string", "2-5 words", max_len=60),
         "description": Param("string", "When to use it, one line", max_len=200),
         "steps": Param("string", "Numbered steps", max_len=6000)},
        ("name", "description", "steps"), summary=lambda a: f"Save skill {a.get('name')}"))
    box.add(Tool("skill_forget", "Delete a saved skill (wrong, or the user asks). Waits for the "
                 "user's approval.", Risk.ASK, forget,
                 {"name": Param("string", "The skill's name", max_len=60)}, ("name",),
                 summary=lambda a: f"Delete skill {a.get('name')}"))

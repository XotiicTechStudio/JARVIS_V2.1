"""Reminders and commitments as tools (after Roamies' remember/list/update_commitment)."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from jarvis.core.commitments import KINDS, STATUSES, Commitments
from jarvis.core.permissions import Risk
from jarvis.core.when import BadWhen, repeat_label
from jarvis.tools.base import Param, Tool, ToolBox

PREFIX = "reminder_"
TOPIC = re.compile(r"\b(remind|reminder|reminders|remember to|commit|commitment|promise|i'll|"
                   r"i will|todo|to-do|to do list|deadline|due|routine|every (day|week|weekday|"
                   r"morning|night|\d)|tomorrow|tonight|later|snooze|alarm|schedule|done with|"
                   r"finished)\b",
                   re.I)


def card_lines(items: list[Any], most: int = 8) -> list[str]:
    """Short lines for the on-screen list: what, when, how it repeats."""
    out = []
    for i in items[:most]:
        when = f" - {datetime.fromtimestamp(i.due):%a %d %b %H:%M}" if i.due else ""
        rep = f" ({repeat_label(i.repeat)})" if i.repeat else ""
        out.append(f"{i.text[:60]}{when}{rep}")
    return out


def install(box: ToolBox, store: Commitments,
            show: Callable[[list[str]], Awaitable[Any]] | None = None) -> None:
    async def add(a: dict[str, Any]) -> str:
        try:
            it = await store.add(a["text"], a.get("due"), a.get("kind") or "reminder",
                                 a.get("repeat"))
        except BadWhen as e:
            return f"Not saved: {e}."
        shown = ""
        if show is not None:   # the open list on screen, like Roamies
            await show(card_lines(await store.open()))
            shown = " The open list is on screen now, so don't read it all out."
        return f"Saved {it.line()}. It survives restarts; JARVIS rings it when it's due.{shown}"

    async def listing(a: dict[str, Any]) -> str:
        items = await store.open()
        if not items:
            return "No open reminders or commitments."
        return "Open:\n" + "\n".join(i.line() for i in items[:40])

    async def update(a: dict[str, Any]) -> str:
        try:
            it = await store.update(int(a["id"]), a.get("status"), a.get("due"), a.get("repeat"))
        except BadWhen as e:
            return f"Not changed: {e}."
        return f"Now: {it.line()}."

    async def snooze(a: dict[str, Any]) -> str:
        try:
            it = await store.snooze(str(a.get("due") or "in 10m"),
                                    int(a["id"]) if a.get("id") else None)
        except BadWhen as e:
            return f"Not snoozed: {e}."
        return f"Snoozed: {it.line()}."

    box.add(Tool(
        "reminder_snooze", "Snooze a reminder that just rang (or #id): it rings again at due "
        "('in 10m' by default).", Risk.SAFE, snooze,
        {"due": Param("string", "When to ring again, e.g. 'in 10m'", max_len=40),
         "id": Param("integer", "Its number (optional: the last one that rang)", minimum=1)},
        (), summary=lambda a: f"Snooze {a.get('due') or 'in 10m'}"))
    box.add(Tool(
        "reminder_save", "Save a reminder the user asked for ('remind me to X in 20m / at 9') "
        "or a commitment they made ('I'll finish it by Friday'). due: 'in 90s', 'in 1h30m', "
        "'in 2 days' or local 'YYYY-MM-DD HH:MM'. repeat only if asked: daily, weekdays, "
        "weekly, monthly, 'every 2 hours' or 'mon,wed,fri'. One item covers a whole series. "
        "kind=job schedules agent work ('every weekday at 8 sum up the tech news').",
        Risk.SAFE, add,
        {"text": Param("string", "What to remember", max_len=200),
         "due": Param("string", "When (see the description)", max_len=40),
         "kind": Param("string", "reminder (rings once), commitment (until done) or job "
                       "(the agent team does `text` as a job at that time)", enum=KINDS),
         "repeat": Param("string", "Repeat rule, only if asked", max_len=60)},
        ("text",), summary=lambda a: f"Remember: {a.get('text', '')[:40]}"))
    box.add(Tool("reminder_list", "List the open reminders and commitments.", Risk.SAFE,
                 listing, {}, (), summary=lambda a: "List reminders"))
    box.add(Tool(
        "reminder_update", "Mark a reminder/commitment done or dropped, or change its due or "
        "repeat ('none' clears it). Done on a repeating one moves it to its next time.",
        Risk.SAFE, update,
        {"id": Param("integer", "Its number from reminder_list", minimum=1),
         "status": Param("string", "open, done or dropped", enum=STATUSES),
         "due": Param("string", "New time, or 'none'", max_len=40),
         "repeat": Param("string", "New repeat rule, or 'none'", max_len=60)},
        ("id",), summary=lambda a: f"Update reminder #{a.get('id')}"))

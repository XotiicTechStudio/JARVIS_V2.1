"""People JARVIS knows: friends in calls introduce themselves and he remembers them.

Kept apart from the user's own memory, so people in a call can add notes about themselves
without being able to change what JARVIS knows about the user.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from jarvis.core.actors import Actor
from jarvis.core.clock import utcnow
from jarvis.core.permissions import Risk
from jarvis.db.database import Database
from jarvis.db.models import Person
from jarvis.security.audit import AuditLog
from jarvis.tools.base import Param, Tool, ToolBox

MAX_PEOPLE = 300
JARVIS = Actor("system", "jarvis")
NOTES_MAX = 2000
NAME = re.compile(r"^[\w][\w .'-]{0,39}$")


@dataclass(frozen=True)
class PersonView:
    id: int
    name: str
    aliases: str
    notes: str


def _view(p: Person) -> PersonView:
    return PersonView(p.id, p.name, p.aliases, p.notes)


def clean_name(name: str) -> str:
    n = " ".join(name.split()).strip(" .,!?")[:40]
    if not NAME.match(n):
        raise ValueError("that doesn't look like a name")
    return n


class PeopleService:
    def __init__(self, db: Database, audit: AuditLog) -> None:
        self.db = db
        self.audit = audit

    async def list(self) -> list[PersonView]:
        return await self.db.read(lambda s: [_view(p) for p in s.scalars(
            select(Person).order_by(Person.last_seen.desc()).limit(MAX_PEOPLE))])

    async def find(self, name: str) -> PersonView | None:
        key = name.strip().lower()
        for p in await self.list():
            if p.name.lower() == key or key in [a.strip().lower() for a in p.aliases.split(",")]:
                return p
        return None

    async def remember(self, name: str, note: str = "", alias: str = "",
                       source: str = "chat") -> PersonView:
        """Adds the person (or finds them) and appends a note."""
        name = clean_name(name)
        note = " ".join(note.split())[:300]
        alias = clean_name(alias) if alias.strip() else ""
        known = await self.find(name)

        def tx(s: Session) -> PersonView:
            p = s.get(Person, known.id) if known else None
            if p is None:
                if s.query(Person).count() >= MAX_PEOPLE:
                    raise ValueError("I already know too many people; remove some first")
                p = Person(name=name, aliases="", notes="", created_at=utcnow(),
                           last_seen=utcnow())
                s.add(p)
            if alias and alias.lower() not in p.aliases.lower():
                p.aliases = ", ".join(x for x in (p.aliases, alias) if x)[:200]
            if note and note.lower() not in p.notes.lower():
                p.notes = (p.notes + ("\n" if p.notes else "") + note)[-NOTES_MAX:]
            p.last_seen = utcnow()
            s.flush()
            return _view(p)

        view = await self.db.write(tx)
        await self.audit.record(JARVIS, "people.remember", "ok",
                                {"name": view.name, "source": source})
        return view

    async def remove(self, pid: int) -> None:
        def tx(s: Session) -> None:
            p = s.get(Person, pid)
            if p is None:
                raise ValueError("no such person")
            s.delete(p)
        await self.db.write(tx)

    async def prompt_block(self, limit: int = 25) -> str:
        people = (await self.list())[:limit]
        if not people:
            return ""
        lines = [f"- {p.name}" + (f" (also: {p.aliases})" if p.aliases else "")
                 + (": " + p.notes.replace("\n", "; ")[:240] if p.notes else "")
                 for p in people]
        return ("People you know (from introductions; use it to talk to them naturally, "
                "don't recite it):\n" + "\n".join(lines))


def install(box: ToolBox, people: PeopleService) -> None:
    async def remember(a: dict[str, Any]) -> str:
        p = await people.remember(a["name"], a.get("note", ""), a.get("other_name", ""),
                                  source="tool")
        return f"Remembered {p.name}."

    async def recall(a: dict[str, Any]) -> str:
        p = await people.find(a["name"])
        if p is None:
            return f"I don't know anyone called {a['name']} yet."
        return f"{p.name}" + (f" (also {p.aliases})" if p.aliases else "") + \
            f": {p.notes or 'no notes yet'}"

    box.add(Tool("remember_person", "Remember a person (when someone introduces themselves "
                 "or says something about themselves): their name, another name they go by, "
                 "and a short note (who they are, what they like, how they talk).",
                 Risk.SAFE, remember,
                 {"name": Param("string", "Their name", max_len=40),
                  "other_name": Param("string", "Nickname / online name", max_len=40),
                  "note": Param("string", "Short note about them", max_len=300)},
                 ("name",), summary=lambda a: f"Remember {a['name']}"))
    box.add(Tool("recall_person", "Look up what you know about a person by name.",
                 Risk.SAFE, recall, {"name": Param("string", "Their name", max_len=40)},
                 ("name",), summary=lambda a: f"Recall {a['name']}"))



_INTRO = re.compile(r"^\s*(?:my name is|my name's|name's|this is)\s+([A-Za-z][\w'-]{1,20})"
                    r"(?:\s+here)?\s*[,.!?:;-]*\s*(.*)$", re.I | re.S)


def split_intro(text: str) -> tuple[str | None, str]:
    """'my name is Sam, what time is it' -> ('Sam', 'what time is it')."""
    m = _INTRO.match(text)
    if not m:
        return None, text
    return m.group(1)[:1].upper() + m.group(1)[1:], m.group(2).strip()

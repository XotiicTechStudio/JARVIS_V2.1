"""Long-term memory: short notes the user wants JARVIS to remember (facts, preferences,
people). Only the user adds, edits or deletes them; JARVIS reads the relevant ones into the
chat prompt. Search uses SQLite FTS5 (keyword, stemmed); meaning-based search can be added
later with an embedding model."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from jarvis.core.actors import SYSTEM, Actor
from jarvis.core.approvals import NotAllowed
from jarvis.core.clock import utcnow
from jarvis.db.database import Database
from jarvis.db.models import Memory
from jarvis.security.audit import AuditLog

MAX_TEXT = 500
KINDS = ("fact", "preference", "person", "note")
SOURCES = ("user", "chat", "auto")  # auto = learned by JARVIS from what the user said
PROMPT_LIMIT = 8
STOP = frozenset("a an and are as at be but by do for from has have how i in is it its me my "
                 "of on or so that the this to was what when where which who why will with "
                 "you your".split())
REMEMBER = re.compile(r"^\s*(?:(?:hey\s+)?jarvis[,:]?\s+)?(?:please\s+)?remember"
                      r"(?:\s+that|\s*:)?\s+(.{3,})$", re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class MemoryView:
    id: int
    text: str
    kind: str
    source: str
    pinned: bool
    created_at: datetime
    updated_at: datetime


def _view(m: Memory) -> MemoryView:
    return MemoryView(m.id, m.text, m.kind, m.source, m.pinned, m.created_at, m.updated_at)


def fts_query(words: str) -> str:
    """User text -> a safe FTS5 query: plain words OR'ed with prefix match, no operators."""
    tokens = [t for t in re.findall(r"[\w']+", words.lower()) if t not in STOP and len(t) > 1]
    tokens = [t.replace("'", "") for t in tokens][:12]
    return " OR ".join(f'"{t}"*' for t in dict.fromkeys(tokens) if t)


def parse_remember(message: str) -> str | None:
    """'remember that my sister is Amy' -> 'my sister is Amy' (None if not a remember)."""
    m = REMEMBER.match(message)
    return m.group(1).strip().rstrip(".") if m else None


def clean(text_: str) -> str:
    t = " ".join(text_.split())
    if not t:
        raise ValueError("memory is empty")
    if len(t) > MAX_TEXT:
        raise ValueError(f"memory is too long (max {MAX_TEXT} characters)")
    return t


def _words(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']+", t.lower()) if w not in STOP and len(w) > 2}


def similar(text_: str, others: list[str], threshold: float = 0.6) -> bool:
    """True when `text_` says about the same as one of `others` (word overlap)."""
    a = _words(text_)
    for o in others:
        b = _words(o)
        if a and b and len(a & b) / len(a | b) >= threshold:
            return True
    return False


def prompt_block(memories: list[MemoryView]) -> str:
    if not memories:
        return ""
    lines = "\n".join(f"- ({m.kind}) {m.text}" for m in memories)
    return ("What you remember about the user (use it only when it helps answer the latest "
            f"message; don't recite it or bring it up out of the blue):\n{lines}")


class MemoryService:
    def __init__(self, db: Database, audit: AuditLog) -> None:
        self.db = db
        self.audit = audit

    async def _user_only(self, actor: Actor, action: str, details: dict[str, object]) -> None:
        if not actor.is_user:
            await self.audit.record(actor, action, "denied",
                                    {**details, "reason": "only the user changes memory"})
            raise NotAllowed("only the user can change JARVIS's memory")

    async def add(self, actor: Actor, text_: str, kind: str = "fact",
                  source: str = "user", pinned: bool = False) -> int:
        await self._user_only(actor, "memory.add", {"kind": kind})
        t = clean(text_)
        if kind not in KINDS or source not in SOURCES:
            raise ValueError("unknown memory kind or source")

        def tx(s: Session) -> int:
            now = utcnow()
            m = Memory(text=t, kind=kind, source=source, pinned=pinned, created_at=now,
                       updated_at=now)
            s.add(m)
            s.flush()
            return m.id

        mid = await self.db.write(tx)
        await self.audit.record(actor, "memory.add", "ok",
                                {"id": mid, "kind": kind, "source": source})
        return mid

    async def learn(self, text_: str, kind: str = "fact") -> int | None:
        """A fact JARVIS picked up from the user's own words. Marked source "auto" and audited
        as the system, so the user can see and forget it on the Memory page. Skips near
        duplicates; returns None when nothing was saved."""
        t = clean(text_)
        if kind not in KINDS:
            kind = "fact"
        if similar(t, [m.text for m in await self.search(t, limit=5)]):
            return None

        def tx(s: Session) -> int:
            now = utcnow()
            m = Memory(text=t, kind=kind, source="auto", pinned=False, created_at=now,
                       updated_at=now)
            s.add(m)
            s.flush()
            return m.id

        mid = await self.db.write(tx)
        await self.audit.record(SYSTEM, "memory.learn", "ok", {"id": mid, "kind": kind})
        return mid

    async def update(self, actor: Actor, memory_id: int, *, text_: str | None = None,
                     kind: str | None = None, pinned: bool | None = None) -> None:
        await self._user_only(actor, "memory.update", {"id": memory_id})
        t = clean(text_) if text_ is not None else None
        if kind is not None and kind not in KINDS:
            raise ValueError("unknown memory kind")

        def tx(s: Session) -> bool:
            m = s.get(Memory, memory_id)
            if m is None:
                return False
            if t is not None:
                m.text = t
            if kind is not None:
                m.kind = kind
            if pinned is not None:
                m.pinned = pinned
            m.updated_at = utcnow()
            return True

        if not await self.db.write(tx):
            raise ValueError("memory not found")
        await self.audit.record(actor, "memory.update", "ok", {"id": memory_id})

    async def delete(self, actor: Actor, memory_id: int) -> None:
        await self._user_only(actor, "memory.delete", {"id": memory_id})

        def tx(s: Session) -> bool:
            m = s.get(Memory, memory_id)
            if m is None:
                return False
            s.delete(m)
            return True

        if await self.db.write(tx):
            await self.audit.record(actor, "memory.delete", "ok", {"id": memory_id})

    async def count(self) -> int:
        return await self.db.read(lambda s: s.scalar(select(func.count(Memory.id))) or 0)

    async def search(self, query: str = "", limit: int = 200) -> list[MemoryView]:
        """All memories (pinned first, newest first), or keyword matches best first."""
        q = fts_query(query)

        def rd(s: Session) -> list[MemoryView]:
            if not q:
                rows = s.scalars(select(Memory).order_by(
                    Memory.pinned.desc(), Memory.updated_at.desc()).limit(limit))
                return [_view(m) for m in rows]
            ids = [r[0] for r in s.execute(text(
                "SELECT rowid FROM memories_fts WHERE memories_fts MATCH :q "
                "ORDER BY bm25(memories_fts) LIMIT :n"), {"q": q, "n": limit})]
            found = {m.id: m for m in s.scalars(select(Memory).where(Memory.id.in_(ids)))}
            return [_view(found[i]) for i in ids if i in found]

        return await self.db.read(rd)

    async def relevant(self, message: str, k: int = PROMPT_LIMIT) -> list[MemoryView]:
        """Pinned memories plus the best keyword matches for this message (at most k)."""
        pinned = [m for m in await self.search(limit=k) if m.pinned]
        out = {m.id: m for m in pinned}
        for m in await self.search(message, limit=k):
            if len(out) >= k:
                break
            out.setdefault(m.id, m)
        return list(out.values())[:k]


# ---- memory map: what he knows, grouped by what it's about ---------------------------------
# Words too common in memories to make a useful hub ("The user likes …").
_MAP_SKIP = frozenset("user users likes like liked loves love wants mentioned has have had "
                      "uses used about also very really prefers prefer favourite favorite "
                      "called named name been being does doing make makes made thing things "
                      "something someone always never just them their they he she his her "
                      "him plays play playing say says said ask asks asked not can can't "
                      "did didn't does doesn't don't currently towards toward assistant "
                      "assistant's user's feel feels feeling felt express expresses expressing "
                      "expressed want wanted wanting get gets got going trying tried try "
                      "would could should might much many more most some any other others "
                      "well good bad lot lots kind sort way ways time times thing still "
                      "yet now then there here when what which who whom whose because "
                      "since while being seem seems seemed tell tells told talk talks "
                      "talking know knows knew think thinks thought said message messages "
                      "jarvis dislike dislikes open state strong piece".split())


def _topic_word(w: str) -> bool:
    """A word worth a hub: not filler, not a verb form ("asking", "muted"), long enough."""
    return (w not in _MAP_SKIP and len(w) >= 4 and not w.endswith(("ing", "ed", "'s", "ly"))
            and not w.isdigit())


def memory_map(memories: list[MemoryView], max_topics: int = 28) -> dict[str, object]:
    """The memory map: every memory is a node; topics are words (names, games, places…) that
    two or more memories share, so you can see how what he knows connects. People's names
    (capitalised words) always count as topics. Computed from the notes, nothing invented."""
    words: dict[int, set[str]] = {}
    caps: dict[str, str] = {}
    for m in memories:
        ws = {w for w in _words(m.text) if _topic_word(w)}
        for raw in re.findall(r"\b[A-Z][a-zA-Z'-]{2,}\b", m.text):
            if raw.lower() not in STOP and raw.lower() not in _MAP_SKIP and raw != "The":
                caps[raw.lower()] = raw
                ws.add(raw.lower())
        words[m.id] = ws
    count: dict[str, int] = {}
    for ws in words.values():
        for w in ws:
            count[w] = count.get(w, 0) + 1
    ranked = sorted((w for w, n in count.items() if n >= 2 or w in caps),
                    key=lambda w: (-count[w], w not in caps, w))[:max_topics]
    topics = set(ranked)
    nodes = [{"id": m.id, "text": m.text, "kind": m.kind, "source": m.source,
              "pinned": m.pinned, "topics": sorted(words[m.id] & topics)} for m in memories]
    return {"memories": nodes,
            "topics": [{"name": caps.get(w, w), "key": w, "count": count[w]} for w in ranked],
            "kinds": {k: sum(1 for m in memories if m.kind == k) for k in KINDS}}


def install_tools(box: object, memory: MemoryService) -> None:
    """recall / remember for every brain (local or cloud): JARVIS's memory lives here, not in
    the model, so whichever brain answers sees and adds to the same memory."""
    from jarvis.core.permissions import Risk
    from jarvis.tools.base import Param, Tool, ToolBox

    assert isinstance(box, ToolBox)

    async def recall(a: dict[str, object]) -> str:
        found = await memory.search(str(a.get("query") or ""), limit=8)
        if not found:
            return "Nothing in memory about that."
        return "\n".join(f"- #{m.id} ({m.kind}) {m.text}" for m in found)

    async def remember(a: dict[str, object]) -> str:
        kind = str(a.get("kind") or "fact")
        mid = await memory.learn(str(a["fact"]), kind if kind in KINDS else "fact")
        return "Saved to memory." if mid is not None else "I already knew that."

    async def forget(a: dict[str, object]) -> str:
        # runs only after the user approved it (Risk.ASK): the approval is the user's own act,
        # so the delete is done as the user. The text must match, so a wrong id can't slip by.
        mid, said = int(str(a["id"])), " ".join(str(a["text"]).split()).lower()
        found = {m.id: m for m in await memory.search("", limit=100_000)}
        m = found.get(mid)
        if m is None:
            return f"Not done: there's no memory #{mid}."
        if " ".join(m.text.split()).lower() != said:
            return (f"Not done: memory #{mid} says \"{m.text}\", not what was asked to forget. "
                    "Use recall to get the right number.")
        from jarvis.core.actors import USER

        await memory.delete(USER, mid)
        return f"Forgot #{mid}: {m.text}"

    box.add(Tool("forget", "Delete one memory when the user asks you to forget it: first "
                 "recall it to get its #number, then pass that number and its exact text. "
                 "Waits for the user's approval.", Risk.ASK, forget,
                 {"id": Param("integer", "The memory's #number from recall", minimum=1),
                  "text": Param("string", "Its exact text, as recall showed it",
                                max_len=300)},
                 ("id", "text"), summary=lambda a: f"Forget memory: {a.get('text')}"))
    box.add(Tool("recall", "Search your long-term memory about the user (their life, likes, "
                 "people, projects, setup). Use it whenever the answer may depend on something "
                 "they told you before.", Risk.SAFE, recall,
                 {"query": Param("string", "What to look for, a few words", max_len=200)},
                 ("query",), summary=lambda a: f"Recall {a.get('query')}"))
    box.add(Tool("remember", "Save one lasting fact the user told you about themselves "
                 "(not a passing mood or request), as one short sentence starting with "
                 "'The user'. The user can see and delete it on the Memory page.",
                 Risk.SAFE, remember,
                 {"fact": Param("string", "The fact, one sentence", max_len=300),
                  "kind": Param("string", "What kind", enum=KINDS)},
                 ("fact",), summary=lambda a: f"Remember: {a.get('fact')}"))

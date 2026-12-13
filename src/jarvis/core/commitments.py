"""Reminders and commitments JARVIS keeps across restarts, and the clock that rings them.

A reminder ("remind me to call mum at 6") rings once at its time and is done, or moves on to its
next time when it repeats. A commitment ("I'll send the report Friday") stays open until the user
says it's done or dropped; it is nudged once when due (a repeating one moves on when done).
Anything that came due while JARVIS was off rings once when he starts.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select

from jarvis.core.when import BadWhen, next_occurrence, parse_due, parse_repeat, repeat_label
from jarvis.db.database import Database
from jarvis.db.models import Commitment

KINDS = ("reminder", "commitment", "job")   # job: an agent team job started at its time
STATUSES = ("open", "done", "dropped")


@dataclass(frozen=True)
class Item:
    id: int
    text: str
    kind: str
    status: str
    due: float | None
    repeat: str

    def line(self) -> str:
        when = (f", due {datetime.fromtimestamp(self.due):%a %d %b %H:%M}" if self.due else "")
        rep = f", repeats {repeat_label(self.repeat)}" if self.repeat else ""
        return f"#{self.id} {self.kind}: {self.text}{when}{rep} ({self.status})"


def _item(c: Commitment) -> Item:
    return Item(c.id, c.text, c.kind, c.status, c.due, c.repeat)


class Commitments:
    def __init__(self, db: Database, clock: Callable[[], float] = time.time) -> None:
        self.db, self.clock = db, clock
        self.changed = asyncio.Event()     # wakes the ringer when something new is saved

    async def add(self, text: str, due: str | None = None, kind: str = "reminder",
                  repeat: str | None = None) -> Item:
        text = " ".join(str(text).split())[:200]
        if len(text) < 2:
            raise BadWhen("say what to remember")
        if kind not in KINDS:
            raise BadWhen("kind must be reminder or commitment")
        now = self.clock()
        at = parse_due(due, datetime.fromtimestamp(now))
        rep = parse_repeat(repeat)
        if rep and at is None:
            raise BadWhen("a repeating reminder needs a first time (due)")
        if kind in ("reminder", "job") and at is None:
            raise BadWhen(f"a {kind} needs a time, e.g. 'in 20m' or 2026-12-14 09:00")
        ts = at.timestamp() if at else None

        def write(s: object) -> Item:
            c = Commitment(text=text, kind=kind, status="open", due=ts,
                           repeat=rep[0] if rep else "", repeat_from=ts, created_at=now)
            s.add(c)  # type: ignore[attr-defined]
            s.flush()  # type: ignore[attr-defined]
            return _item(c)
        item = await self.db.write(write)
        self.changed.set()
        return item

    async def open(self) -> list[Item]:
        def read(s: object) -> list[Item]:
            rows = s.scalars(select(Commitment).where(  # type: ignore[attr-defined]
                Commitment.status == "open"))
            return sorted((_item(c) for c in rows), key=lambda i: (i.due is None, i.due or 0))
        return await self.db.read(read)

    async def update(self, cid: int, status: str | None = None, due: str | None = None,
                     repeat: str | None = None) -> Item:
        if status is not None and status not in STATUSES:
            raise BadWhen("status must be open, done or dropped")
        now = self.clock()
        at = None if due in (None, "") else (
            None if str(due).lower() == "none" else parse_due(due, datetime.fromtimestamp(now)))
        rep = None if repeat in (None, "") else parse_repeat(repeat)

        def write(s: object) -> Item:
            c = s.get(Commitment, cid)  # type: ignore[attr-defined]
            if c is None:
                raise BadWhen(f"there's no #{cid}")
            if due not in (None, ""):
                c.due = at.timestamp() if at else None
                c.repeat_from, c.reminded_at = c.due, None
            if repeat not in (None, ""):
                c.repeat = rep[0] if rep else ""
                c.repeat_from = c.due
            if status == "done" and c.repeat and c.due is not None and _advance(c, now):
                pass                        # a repeating one moves on to its next time
            elif status is not None:
                c.status = status
                c.done_at = now if status != "open" else None
            return _item(c)
        item = await self.db.write(write)
        self.changed.set()
        return item

    async def snooze(self, due: str, cid: int | None = None) -> Item:
        """Ring it again later: the numbered item, or the one that rang last."""
        now = self.clock()
        at = parse_due(due or "in 10m", datetime.fromtimestamp(now))
        if at is None:
            raise BadWhen("say for how long, e.g. 'in 10m'")

        def write(s: object) -> Item:
            if cid is None:
                c = s.scalars(select(Commitment).where(  # type: ignore[attr-defined]
                    Commitment.reminded_at.is_not(None)).order_by(
                    Commitment.reminded_at.desc()).limit(1)).first()
            else:
                c = s.get(Commitment, cid)  # type: ignore[attr-defined]
            if c is None:
                raise BadWhen("nothing has rung yet to snooze" if cid is None
                              else f"there's no #{cid}")
            c.due, c.reminded_at, c.status, c.done_at = at.timestamp(), None, "open", None
            if c.repeat:
                c.repeat_from = c.repeat_from or c.due
            return _item(c)
        item = await self.db.write(write)
        self.changed.set()
        return item

    async def ring_due(self, ring: Callable[[Item, bool], Awaitable[None]]) -> int:
        """Ring everything due now that hasn't rung. late=True when it came due over 2 minutes
        ago (JARVIS was off). Returns how many rang."""
        now = self.clock()

        def take(s: object) -> list[tuple[Item, bool]]:
            out = []
            rows = s.scalars(select(Commitment).where(  # type: ignore[attr-defined]
                Commitment.status == "open", Commitment.due.is_not(None),
                Commitment.due <= now, Commitment.reminded_at.is_(None)))
            for c in rows:
                late = now - (c.due or now) > 120
                out.append((_item(c), late))
                if c.kind in ("reminder", "job") and c.repeat:
                    _advance(c, now)                    # next time, rings again then
                elif c.kind in ("reminder", "job"):
                    c.status, c.done_at, c.reminded_at = "done", now, now
                else:
                    c.reminded_at = now                  # a commitment waits for "done"
            return out
        due = await self.db.write(take)
        for item, late in due:
            await ring(item, late)
        return len(due)

    async def next_due(self) -> float | None:
        def read(s: object) -> float | None:
            rows = s.scalars(select(Commitment.due).where(  # type: ignore[attr-defined]
                Commitment.status == "open", Commitment.due.is_not(None),
                Commitment.reminded_at.is_(None)))
            ts = [d for d in rows if d is not None]
            return min(ts) if ts else None
        return await self.db.read(read)

    async def run(self, ring: Callable[[Item, bool], Awaitable[None]],
                  most: float = 30.0) -> None:
        """The ringer: sleeps until the next due time (at most `most` s), rings, repeats."""
        while True:
            try:
                await self.ring_due(ring)
                nxt = await self.next_due()
            except Exception:  # noqa: BLE001 - a bad row never stops the clock
                nxt = None
            wait = most if nxt is None else max(0.2, min(most, nxt - self.clock()))
            self.changed.clear()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.changed.wait(), wait)


def _advance(c: Commitment, now: float) -> bool:
    rep = parse_repeat(c.repeat) if c.repeat else None
    start = c.repeat_from or c.due
    if rep is None or start is None:
        return False
    after = max(now, c.due or now)
    nxt = next_occurrence(rep[1], datetime.fromtimestamp(start), datetime.fromtimestamp(after))
    if nxt is None:
        return False
    c.due, c.reminded_at, c.status, c.done_at = nxt.timestamp(), None, "open", None
    return True

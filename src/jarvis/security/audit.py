"""Tamper-evident audit log. Each entry stores the hash of the previous one, so any edit,
deletion or re-ordering breaks the chain and `verify()` reports where.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from jarvis.core.actors import Actor
from jarvis.core.clock import utcnow
from jarvis.core.event_bus import EventBus
from jarvis.core.events import AuditRecorded
from jarvis.db.database import Database
from jarvis.db.models import AuditEntry

GENESIS = "0" * 64
_SECRET_KEY = re.compile(r"(?i)(api[_-]?key|token|password|passwd|secret|authorization|cookie)")


def redact_details(value: Any) -> Any:
    """Replace values of secret-looking keys, recursively."""
    if isinstance(value, dict):
        return {
            k: "***" if _SECRET_KEY.search(str(k)) else redact_details(v) for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact_details(v) for v in value]
    return value


def _digest(prev: str, ts: datetime, actor: str, action: str, outcome: str, details: str) -> str:
    payload = json.dumps(
        [prev, ts.isoformat(), actor, action, outcome, details],
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    entries: int
    first_bad_id: int | None = None


class AuditLog:
    def __init__(self, db: Database, bus: EventBus | None = None) -> None:
        self._db = db
        self._bus = bus

    @staticmethod
    def append(
        session: Session, actor: Actor | str, action: str, outcome: str,
        details: dict[str, Any] | None = None,
    ) -> AuditEntry:
        """Add an entry inside an existing write transaction (writer thread only)."""
        prev = session.scalar(
            select(AuditEntry.hash).order_by(AuditEntry.id.desc()).limit(1)
        ) or GENESIS
        details_json = json.dumps(
            redact_details(details or {}), sort_keys=True, default=str, ensure_ascii=False
        )
        ts = utcnow()
        entry = AuditEntry(
            ts=ts, actor=str(actor), action=action, outcome=outcome, details=details_json,
            prev_hash=prev, hash=_digest(prev, ts, str(actor), action, outcome, details_json),
        )
        session.add(entry)
        session.flush()
        return entry

    async def notify(self, entry: AuditEntry) -> None:
        if self._bus is not None:
            await self._bus.publish(AuditRecorded(
                entry_id=entry.id, actor=entry.actor, action=entry.action, outcome=entry.outcome,
            ))

    async def record(
        self, actor: Actor | str, action: str, outcome: str,
        details: dict[str, Any] | None = None,
    ) -> int:
        entry = await self._db.write(lambda s: self.append(s, actor, action, outcome, details))
        await self.notify(entry)
        return entry.id

    async def recent(self, limit: int = 100, text: str = "",
                     outcome: str = "") -> list[AuditEntry]:
        """Newest first. `text` matches actor, action or details; `outcome` must match exactly."""
        limit = max(1, min(limit, 1000))
        q = select(AuditEntry)
        text = text.strip()[:200]
        if text:
            like = f"%{text}%"
            q = q.where(AuditEntry.actor.ilike(like) | AuditEntry.action.ilike(like)
                        | AuditEntry.details.ilike(like))
        if outcome:
            q = q.where(AuditEntry.outcome == outcome[:30])
        stmt = q.order_by(AuditEntry.id.desc()).limit(limit)
        return await self._db.read(lambda s: list(s.scalars(stmt)))

    async def verify(self) -> VerifyResult:
        def check(session: Session) -> VerifyResult:
            prev, count = GENESIS, 0
            for e in session.scalars(select(AuditEntry).order_by(AuditEntry.id)):
                count += 1
                expected = _digest(prev, e.ts, e.actor, e.action, e.outcome, e.details)
                if e.prev_hash != prev or e.hash != expected:
                    return VerifyResult(False, count, e.id)
                prev = e.hash
            return VerifyResult(True, count)

        return await self._db.read(check)

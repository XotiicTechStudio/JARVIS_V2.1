"""The approval queue: sensitive actions wait here until the user says yes or no.

Only the user can decide. Agents (JARVIS included) can never approve anything, so JARVIS
cannot approve its own sensitive actions. Unanswered requests expire and count as "no".
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from jarvis.core.actors import Actor
from jarvis.core.clock import utcnow
from jarvis.core.event_bus import EventBus
from jarvis.core.events import ApprovalDecided, ApprovalRequested
from jarvis.db.database import Database
from jarvis.db.models import Approval, AuditEntry
from jarvis.security.audit import AuditLog, redact_details

log = logging.getLogger(__name__)


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class NotAllowed(Exception):
    """An actor tried something only the user may do."""


@dataclass(frozen=True)
class ApprovalView:
    id: str
    requester: str
    action: str
    risk: str
    summary: str
    details: dict[str, Any]
    status: ApprovalStatus
    created_at: datetime
    expires_at: datetime


def _view(a: Approval) -> ApprovalView:
    return ApprovalView(
        id=a.id, requester=a.requester, action=a.action, risk=a.risk, summary=a.summary,
        details=json.loads(a.details), status=ApprovalStatus(a.status),
        created_at=a.created_at, expires_at=a.expires_at,
    )


class ApprovalQueue:
    def __init__(
        self, db: Database, audit: AuditLog, bus: EventBus, default_timeout: float = 600.0
    ) -> None:
        self._db, self._audit, self._bus = db, audit, bus
        self._default_timeout = default_timeout
        self._waiters: dict[str, asyncio.Future[ApprovalStatus]] = {}

    async def request(
        self, requester: Actor, action: str, summary: str, details: dict[str, Any] | None = None,
        risk: str = "ask", timeout: float | None = None,
    ) -> str:
        approval_id = str(uuid.uuid4())
        now = utcnow()
        ttl = self._default_timeout if timeout is None else timeout
        row = Approval(
            id=approval_id, requester=str(requester), action=action, risk=risk,
            summary=summary[:2000],
            details=json.dumps(redact_details(details or {}), sort_keys=True, default=str),
            status=ApprovalStatus.PENDING, created_at=now,
            expires_at=now + timedelta(seconds=ttl),
        )

        def tx(s: Session) -> AuditEntry:
            s.add(row)
            return AuditLog.append(s, requester, f"approval.request:{action}", "pending",
                                   {"approval_id": approval_id, "summary": row.summary})

        self._waiters[approval_id] = asyncio.get_running_loop().create_future()
        entry = await self._db.write(tx)
        await self._audit.notify(entry)
        await self._bus.publish(ApprovalRequested(
            approval_id=approval_id, requester=str(requester), action=action, risk=risk,
            summary=row.summary,
        ))
        return approval_id

    async def wait(self, approval_id: str, timeout: float | None = None) -> ApprovalStatus:
        fut = self._waiters.get(approval_id)
        if fut is None:
            return await self.status(approval_id)
        ttl = self._default_timeout if timeout is None else timeout
        try:
            return await asyncio.wait_for(asyncio.shield(fut), ttl)
        except TimeoutError:
            return await self._finish(approval_id, ApprovalStatus.EXPIRED, None)
        finally:
            if fut.done():
                self._waiters.pop(approval_id, None)

    async def decide(self, actor: Actor, approval_id: str, approve: bool) -> ApprovalStatus:
        if not actor.is_user:
            await self._audit.record(
                actor, "approval.decide", "denied",
                {"approval_id": approval_id, "reason": "only the user decides"},
            )
            raise NotAllowed("only the user can approve or reject actions")
        target = ApprovalStatus.APPROVED if approve else ApprovalStatus.REJECTED
        result = await self._finish(approval_id, target, actor)
        if result is not target:
            raise ValueError(f"approval {approval_id} is already {result}")
        return result

    async def _finish(
        self, approval_id: str, status: ApprovalStatus, actor: Actor | None
    ) -> ApprovalStatus:
        """Move a pending approval to `status` exactly once. Returns the final status."""
        who = str(actor) if actor else "system:core"

        def tx(s: Session) -> tuple[ApprovalStatus, AuditEntry | None]:
            result = s.execute(
                update(Approval)
                .where(Approval.id == approval_id, Approval.status == ApprovalStatus.PENDING)
                .values(status=status, decided_at=utcnow(), decided_by=who)
            )
            changed = getattr(result, "rowcount", 0)
            if not changed:
                current = s.scalar(select(Approval.status).where(Approval.id == approval_id))
                if current is None:
                    raise KeyError(f"unknown approval {approval_id}")
                return ApprovalStatus(current), None
            entry = AuditLog.append(s, who, "approval.decide", status.value,
                                    {"approval_id": approval_id})
            return status, entry

        final, entry = await self._db.write(tx)
        if entry is not None:
            await self._audit.notify(entry)
            await self._bus.publish(ApprovalDecided(
                approval_id=approval_id, status=final.value, decided_by=who
            ))
        fut = self._waiters.get(approval_id)
        if fut is not None and not fut.done():
            fut.set_result(final)
        return final

    async def status(self, approval_id: str) -> ApprovalStatus:
        value = await self._db.read(
            lambda s: s.scalar(select(Approval.status).where(Approval.id == approval_id))
        )
        if value is None:
            raise KeyError(f"unknown approval {approval_id}")
        return ApprovalStatus(value)

    async def pending(self) -> list[ApprovalView]:
        return await self._db.read(lambda s: [_view(a) for a in s.scalars(
            select(Approval).where(Approval.status == ApprovalStatus.PENDING)
            .order_by(Approval.created_at)
        )])

    async def history(self, limit: int = 50) -> list[tuple[ApprovalView, datetime | None, str]]:
        """Decided requests, newest first: (request, decided_at, decided_by)."""
        limit = max(1, min(limit, 500))
        return await self._db.read(lambda s: [
            (_view(a), a.decided_at, a.decided_by or "") for a in s.scalars(
                select(Approval).where(Approval.status != ApprovalStatus.PENDING)
                .order_by(Approval.decided_at.desc()).limit(limit))
        ])

    async def expire_orphans(self) -> int:
        """On start-up: requests from a previous run have nobody waiting, so they expire."""
        ids = await self._db.read(lambda s: list(s.scalars(
            select(Approval.id).where(Approval.status == ApprovalStatus.PENDING)
        )))
        for approval_id in ids:
            if approval_id not in self._waiters:
                await self._finish(approval_id, ApprovalStatus.EXPIRED, None)
        return len(ids)

"""Notifications: stored in the DB, published on the bus, shown in the header and (for important
ones) as a Windows toast. Repeats of the same alert are collapsed so nothing spams the user."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from jarvis.core.clock import utcnow
from jarvis.core.event_bus import Event, EventBus
from jarvis.db.database import Database
from jarvis.db.models import Notification


class Level(StrEnum):
    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    CRITICAL = "critical"


RANK = {Level.INFO: 0, Level.SUCCESS: 0, Level.WARNING: 1, Level.CRITICAL: 2}


@dataclass(frozen=True, kw_only=True)
class NotificationPosted(Event):
    notification_id: int
    level: str
    title: str
    body: str
    source: str


@dataclass(frozen=True, kw_only=True)
class NotificationsRead(Event):
    unread: int


@dataclass(frozen=True)
class NotificationView:
    id: int
    ts: datetime
    level: Level
    title: str
    body: str
    source: str
    read: bool


def _view(n: Notification) -> NotificationView:
    return NotificationView(n.id, n.ts, Level(n.level), n.title, n.body, n.source, n.read)


class NotificationService:
    def __init__(self, db: Database, bus: EventBus, repeat_window: float = 300.0) -> None:
        self._db, self._bus = db, bus
        self._repeat_window = repeat_window
        self._last_sent: dict[tuple[str, str, str], float] = {}

    @property
    def bus(self) -> EventBus:
        return self._bus

    async def notify(self, level: Level | str, title: str, body: str = "",
                     source: str = "system:core") -> int | None:
        """Store and publish. Returns the id, or None if it repeats an identical alert sent within
        the repeat window."""
        level = Level(level)  # raises ValueError for unknown levels
        title = title.strip()[:200]
        if not title:
            raise ValueError("notification needs a title")
        body, source = body.strip()[:4000], source[:100]
        key, now = (source, title, body), time.monotonic()
        last = self._last_sent.get(key)
        if last is not None and now - last < self._repeat_window:
            return None
        self._last_sent[key] = now

        def tx(s: Session) -> int:
            row = Notification(ts=utcnow(), level=level.value, title=title, body=body,
                               source=source, read=False)
            s.add(row)
            s.flush()
            return row.id

        nid = await self._db.write(tx)
        await self._bus.publish(NotificationPosted(
            notification_id=nid, level=level.value, title=title, body=body, source=source))
        return nid

    async def recent(self, limit: int = 50) -> list[NotificationView]:
        limit = max(1, min(limit, 500))
        return await self._db.read(lambda s: [_view(n) for n in s.scalars(
            select(Notification).order_by(Notification.id.desc()).limit(limit))])

    async def unread_count(self) -> int:
        return await self._db.read(lambda s: int(s.scalar(
            select(func.count()).select_from(Notification).where(Notification.read.is_(False))
        ) or 0))

    async def mark_all_read(self) -> None:
        await self._db.write(lambda s: s.execute(
            update(Notification).where(Notification.read.is_(False)).values(read=True)))
        await self._bus.publish(NotificationsRead(unread=0))

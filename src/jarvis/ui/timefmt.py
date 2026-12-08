"""All times shown in the UI, in 12-hour format (user preference). DB times are naive UTC."""

from __future__ import annotations

from datetime import UTC, datetime


def local(ts: datetime) -> datetime:
    """A naive-UTC timestamp from the DB as local time."""
    return ts.replace(tzinfo=UTC).astimezone() if ts.tzinfo is None else ts.astimezone()


def clock(dt: datetime, seconds: bool = False) -> str:
    """'3:07 PM' (or '3:07:09 PM'); dt is already local."""
    h = dt.hour % 12 or 12
    s = f":{dt.second:02d}" if seconds else ""
    return f"{h}:{dt.minute:02d}{s} {'AM' if dt.hour < 12 else 'PM'}"


def time_of(ts: datetime, seconds: bool = False) -> str:
    return clock(local(ts), seconds)


def day_time(ts: datetime) -> str:
    """'08 Dec 3:07 PM'"""
    t = local(ts)
    return f"{t:%d %b} {clock(t)}"


def full(ts: datetime) -> str:
    """'2026-12-08 3:07:09 PM'"""
    t = local(ts)
    return f"{t:%Y-%m-%d} {clock(t, seconds=True)}"

"""US market clock (New York time) without needing the tzdata package.

US Eastern daylight time runs from the second Sunday of March 02:00 local to the first Sunday of
November 02:00 local (the rule since 2007). Market holidays and early closes are NOT known here:
on those days a data provider simply sends no bars (or fewer), which the engine handles.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

OPEN = time(9, 30)
CLOSE = time(16, 0)


def _nth_sunday(year: int, month: int, n: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(6 - first.weekday()) % 7 + 7 * (n - 1))


def eastern_offset(ts: datetime) -> timedelta:
    """UTC offset of New York at the moment `ts` (aware)."""
    u = ts.astimezone(UTC)
    start = datetime.combine(_nth_sunday(u.year, 3, 2), time(7, 0), UTC)  # 02:00 EST
    end = datetime.combine(_nth_sunday(u.year, 11, 1), time(6, 0), UTC)  # 02:00 EDT
    return timedelta(hours=-4) if start <= u < end else timedelta(hours=-5)


def to_eastern(ts: datetime) -> datetime:
    """New York wall-clock time (naive) for an aware timestamp."""
    return (ts.astimezone(UTC) + eastern_offset(ts)).replace(tzinfo=None)


def session_date(ts: datetime) -> date:
    return to_eastern(ts).date()


def in_regular_session(ts: datetime) -> bool:
    et = to_eastern(ts)
    return et.weekday() < 5 and OPEN <= et.time() < CLOSE


def minutes_since_open(ts: datetime) -> float:
    et = to_eastern(ts)
    return (et - datetime.combine(et.date(), OPEN)).total_seconds() / 60.0


def minutes_to_close(ts: datetime) -> float:
    et = to_eastern(ts)
    return (datetime.combine(et.date(), CLOSE) - et).total_seconds() / 60.0

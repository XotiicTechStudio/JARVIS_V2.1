"""When a reminder is due and how it repeats (after Roamies' store.mjs, AGPL-3.0, see
THIRD_PARTY_NOTICES.md).

Repeat rules are kept as a short canonical string ('daily', 'weekdays', 'weekly', 'monthly',
'yearly', 'every 2 hours', 'every 3 days', 'mon,wed,fri') and turned back into a rule when needed.
Calendar steps move in local time, so 9:00 every day stays 9:00 across daylight-saving changes.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")          # datetime.weekday() order
DAY_WORDS = {w: i for i, names in enumerate((
    ("mon", "monday", "mondays"), ("tue", "tues", "tuesday", "tuesdays"),
    ("wed", "wednesday", "wednesdays"), ("thu", "thur", "thurs", "thursday", "thursdays"),
    ("fri", "friday", "fridays"), ("sat", "saturday", "saturdays"),
    ("sun", "sunday", "sundays"))) for w in names}
MIN_REPEAT_S = 5 * 60      # anything tighter is nagging
UNIT = {**dict.fromkeys(("s", "sec", "secs", "second", "seconds"), 1),
        **dict.fromkeys(("m", "min", "mins", "minute", "minutes"), 60),
        **dict.fromkeys(("h", "hr", "hrs", "hour", "hours"), 3600),
        **dict.fromkeys(("d", "day", "days"), 86400),
        **dict.fromkeys(("w", "wk", "wks", "week", "weeks"), 7 * 86400)}
NAMED = {"daily": "daily", "every day": "daily", "each day": "daily", "weekdays": "weekdays",
         "every weekday": "weekdays", "on weekdays": "weekdays", "weekly": "weekly",
         "every week": "weekly", "monthly": "monthly", "every month": "monthly",
         "yearly": "yearly", "annually": "yearly", "every year": "yearly",
         "hourly": "every 1 hour", "every hour": "every 1 hour", "weekends": "sat,sun",
         "every weekend": "sat,sun", "on weekends": "sat,sun", "fortnightly": "every 2 weeks"}


class BadWhen(ValueError):
    """A due time or repeat that can't be read."""


@dataclass(frozen=True)
class Rule:
    seconds: int = 0           # a fixed step (minutes, hours)
    days: int = 0              # whole local days
    months: int = 0            # whole months (day clamps to the month's end)
    on: tuple[int, ...] = ()   # only these weekdays (0 = Monday)


def parse_due(text: str | None, now: datetime) -> datetime | None:
    """'in 90s', 'in 1h30m', 'in 2 days', 'YYYY-MM-DD' (10:00) or 'YYYY-MM-DD HH:MM[:SS]' (local).
    None for no due; BadWhen when it can't be read."""
    if text is None or not str(text).strip():
        return None
    s = str(text).strip().lower()
    if s.startswith("in "):
        total = 0.0
        parts = re.findall(r"(\d+(?:\.\d+)?)\s*([a-z]+)", s[3:])
        if not parts or re.sub(r"[\d.\sa-z]", "", s[3:]):
            raise BadWhen(f"can't read the time {text!r}")
        for n, u in parts:
            if u not in UNIT:
                raise BadWhen(f"unknown unit {u!r} in {text!r}")
            total += float(n) * UNIT[u]
        if total <= 0:
            raise BadWhen(f"{text!r} is not in the future")
        return now + timedelta(seconds=total)
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            return datetime.fromisoformat(s + "T10:00")
        return datetime.fromisoformat(s.replace(" ", "T", 1).upper())
    except ValueError:
        raise BadWhen(f"can't read the time {text!r}: use 'in 20m' or 2026-12-14 09:00") from None


def parse_repeat(text: str | None) -> tuple[str, Rule] | None:
    """(canonical spec, rule), None for no repeat; BadWhen when it can't be read."""
    if text is None:
        return None
    s = re.sub(r"\s+", " ", str(text).strip().lower())
    s = re.sub(r"^(repeat(s|ing)?|recurring) ", "", s)
    if s in ("", "none", "never", "no", "off"):
        return None
    s = NAMED.get(s, s)
    if s == "daily":
        return s, Rule(days=1)
    if s == "weekdays":
        return s, Rule(days=1, on=(0, 1, 2, 3, 4))
    if s == "weekly":
        return s, Rule(days=7)
    if s == "monthly":
        return s, Rule(months=1)
    if s == "yearly":
        return s, Rule(months=12)
    m = re.fullmatch(r"every (\d+) ?([a-z]+)", s)
    if m:
        n, u = int(m.group(1)), m.group(2).rstrip("s") or m.group(2)
        if not 1 <= n <= 1000:
            raise BadWhen(f"can't repeat {text!r}")

        def plural(w: str) -> str:
            return f"every {n} {w}{'' if n == 1 else 's'}"
        if u in ("m", "min", "minute", "h", "hr", "hour"):
            unit = "hour" if u.startswith("h") else "minute"
            secs = n * (3600 if unit == "hour" else 60)
            if secs < MIN_REPEAT_S:
                raise BadWhen("repeats must be at least 5 minutes apart")
            return plural(unit), Rule(seconds=secs)
        if u in ("d", "day"):
            return ("daily" if n == 1 else plural("day")), Rule(days=n)
        if u in ("w", "wk", "week"):
            return ("weekly" if n == 1 else plural("week")), Rule(days=7 * n)
        if u in ("mo", "month"):
            return ("monthly" if n == 1 else plural("month")), Rule(months=n)
        if u in ("y", "yr", "year"):
            return ("yearly" if n == 1 else plural("year")), Rule(months=12 * n)
        raise BadWhen(f"can't repeat {text!r}")
    words = [w for w in re.split(r"\s*(?:,|\band\b|&|/|\s)\s*", re.sub(r"^(every|on|each) ", "", s))
             if w]
    if words and all(w in DAY_WORDS for w in words):
        on = tuple(sorted({DAY_WORDS[w] for w in words}))
        if len(on) == 7:
            return "daily", Rule(days=1)
        if on == (0, 1, 2, 3, 4):
            return "weekdays", Rule(days=1, on=on)
        return ",".join(DAYS[d] for d in on), Rule(days=1, on=on)
    raise BadWhen(f"can't read the repeat {text!r}: use daily, weekdays, weekly, monthly, "
                  "'every 2 hours' (5 minutes or more) or days like 'mon,wed,fri'")


def _step(start: datetime, days: int = 0, months: int = 0) -> datetime:
    if months:
        m0 = start.month - 1 + months
        y, m = start.year + m0 // 12, m0 % 12 + 1
        return start.replace(year=y, month=m, day=min(start.day, calendar.monthrange(y, m)[1]))
    return start + timedelta(days=days)


def next_occurrence(rule: Rule, start: datetime, after: datetime) -> datetime | None:
    """The first time of the series begun at `start` strictly after `after`. Steps count from
    `start`, so a monthly reminder on the 31st comes back on the 31st after a short month."""
    if rule.seconds:
        if start > after:
            return start
        k = int((after - start).total_seconds() // rule.seconds) + 1
        return start + timedelta(seconds=k * rule.seconds)
    if rule.months:
        k = max(0, (after.year - start.year) * 12 + after.month - start.month - 1)
        k -= k % rule.months
        for _ in range(400):
            t = _step(start, months=k)
            if t > after:
                return t
            k += rule.months
        return None
    k = max(0, (after.date() - start.date()).days - 1)
    k -= k % rule.days
    for _ in range(400):
        t = _step(start, days=k)
        if t > after and (not rule.on or t.weekday() in rule.on):
            return t
        k += rule.days
    return None


def repeat_label(spec: str) -> str:
    """'daily', 'weekdays', 'Mon, Wed, Fri', 'every 2 hours'."""
    if spec and all(d in DAYS for d in spec.split(",")):
        return ", ".join(d.capitalize() for d in spec.split(","))
    return spec

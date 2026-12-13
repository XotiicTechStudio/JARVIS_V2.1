"""Saved reminders and commitments: due times, repeat rules, ringing, restarts."""
from datetime import datetime

import pytest

from jarvis.core.commitments import Commitments
from jarvis.core.when import (
    BadWhen,
    Rule,
    next_occurrence,
    parse_due,
    parse_repeat,
    repeat_label,
)
from jarvis.db.database import Database

NOW = datetime(2026, 12, 14, 8, 0)    # a Monday


def test_due_times():
    assert parse_due("in 90s", NOW) == datetime(2026, 12, 14, 8, 1, 30)
    assert parse_due("in 1h30m", NOW) == datetime(2026, 12, 14, 9, 30)
    assert parse_due("in 2 days", NOW) == datetime(2026, 12, 16, 8, 0)
    assert parse_due("2026-12-20", NOW) == datetime(2026, 12, 20, 10, 0)
    assert parse_due("2026-12-20 18:45", NOW) == datetime(2026, 12, 20, 18, 45)
    assert parse_due("", NOW) is None
    for bad in ("in 5 parsecs", "next blue moon", "in -3h"):
        with pytest.raises(BadWhen):
            parse_due(bad, NOW)


def test_repeat_rules():
    assert parse_repeat("every weekday") == ("weekdays", Rule(days=1, on=(0, 1, 2, 3, 4)))
    assert parse_repeat("every 2 hours")[0] == "every 2 hours"
    assert parse_repeat("on mondays and fridays")[0] == "mon,fri"
    assert parse_repeat("every day") == ("daily", Rule(days=1))
    assert parse_repeat("weekends")[0] == "sat,sun" and repeat_label("sat,sun") == "Sat, Sun"
    assert parse_repeat("none") is None
    for bad in ("every 2 minutes", "whenever"):
        with pytest.raises(BadWhen):
            parse_repeat(bad)


def test_next_occurrence():
    nine = datetime(2026, 12, 11, 9, 0)                     # a Friday
    wd = parse_repeat("weekdays")[1]
    assert next_occurrence(wd, nine, nine) == datetime(2026, 12, 14, 9, 0)     # skips the weekend
    monthly = parse_repeat("monthly")[1]
    jan31 = datetime(2027, 1, 31, 9, 0)
    assert next_occurrence(monthly, jan31, jan31) == datetime(2027, 2, 28, 9, 0)
    assert next_occurrence(monthly, jan31, datetime(2027, 3, 1)) == datetime(2027, 3, 31, 9, 0)
    hourly = parse_repeat("every 2 hours")[1]
    assert next_occurrence(hourly, nine, datetime(2026, 12, 11, 12, 0)) == datetime(2026, 12, 11,
                                                                                    13, 0)


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "j.db")
    d.migrate()
    yield d
    d.close()


async def test_reminders_ring_once_repeat_and_survive_a_restart(db):
    t = [NOW.timestamp()]
    store = Commitments(db, clock=lambda: t[0])
    once = await store.add("call mum", "in 10m")
    daily = await store.add("stand-up", "in 1h", repeat="every day")
    promise = await store.add("send the report", "in 2h", kind="commitment")
    with pytest.raises(BadWhen):
        await store.add("no time", None)                    # a reminder needs a time
    rang: list = []

    async def ring(item, late):
        rang.append((item.text, late))

    assert await store.ring_due(ring) == 0
    t[0] += 3 * 3600                                         # JARVIS was off for 3 hours
    again = Commitments(db, clock=lambda: t[0])              # restart: same database
    assert await again.ring_due(ring) == 3
    assert set(rang) == {("call mum", True), ("stand-up", True), ("send the report", True)}
    assert await again.ring_due(ring) == 0                   # never twice
    left = {i.id: i for i in await again.open()}
    assert once.id not in left                               # a plain reminder is done
    assert left[daily.id].due == datetime(2026, 12, 15, 9, 0).timestamp()   # tomorrow 9:00
    assert left[promise.id].status == "open"                 # waits for "done"
    done = await again.update(promise.id, status="done")
    assert done.status == "done" and promise.id not in {i.id for i in await again.open()}
    moved = await again.update(daily.id, due="none", repeat="none")
    assert moved.due is None and moved.repeat == ""
    with pytest.raises(BadWhen):
        await again.update(999, status="done")


async def test_the_reminder_tools(db):
    from jarvis.tools import reminders

    class Box:
        tools: dict = {}

        def add(self, t):
            self.tools[t.name] = t

    box = Box()
    reminders.install(box, Commitments(db))
    out = await box.tools["reminder_save"].run({"text": "water plants", "due": "in 1h",
                                                "repeat": "every weekday"})
    assert out.startswith("Saved #1") and "weekdays" in out
    assert "water plants" in await box.tools["reminder_list"].run({})
    assert "Not saved" in await box.tools["reminder_save"].run({"text": "x y", "due": "soonish"})
    assert "(dropped)" in await box.tools["reminder_update"].run({"id": 1, "status": "dropped"})
    assert await box.tools["reminder_list"].run({}) == "No open reminders or commitments."


async def test_a_scheduled_job_starts_the_agent_team_at_its_time(services):
    """kind=job: at its time JARVIS sends the goal to the agent team (here the Worlds app isn't
    running, so the start fails and the notification says so plainly)."""
    import asyncio

    from jarvis.core.notifications import NotificationPosted

    store = services.commitments
    job = await store.add("sum up the tech news", "in 1s", kind="job", repeat="weekdays")
    assert job.kind == "job"
    seen: list = []
    services.bus.subscribe(NotificationPosted, seen.append)
    for _ in range(100):
        await asyncio.sleep(0.1)
        if any(e.source == "tool:job" for e in seen):
            break
    note = next(e for e in seen if e.source == "tool:job")
    assert note.title == "Scheduled job" and "sum up the tech news" in note.body
    left = {i.id: i for i in await store.open()}
    assert left[job.id].due is not None        # weekdays: moved on to its next time


async def test_snooze_rings_the_last_one_again_later(db):
    t = [NOW.timestamp()]
    store = Commitments(db, clock=lambda: t[0])
    with pytest.raises(BadWhen):
        await store.snooze("in 10m")                       # nothing has rung
    r = await store.add("tea", "in 1m")
    t[0] += 120

    async def ring(item, late):
        pass

    assert await store.ring_due(ring) == 1 and not await store.open()
    back = await store.snooze("in 10m")
    assert back.id == r.id and back.status == "open"
    assert back.due == t[0] + 600
    t[0] += 601
    assert await store.ring_due(ring) == 1


async def test_saving_shows_the_open_list_as_a_card(services):
    from jarvis.core.events import VisualDrawn

    cards: list = []
    services.bus.subscribe(VisualDrawn, cards.append)
    out = await services.tools.tools["reminder_save"].run(
        {"text": "stretch", "due": "in 2h", "repeat": "every 2 hours"})
    assert out.startswith("Saved") and "on screen" in out
    assert cards and cards[-1].kind == "list"          # the open list, drawn on screen

import asyncio

import pytest

from jarvis.core.actors import USER, agent
from jarvis.core.event_bus import EventBus
from jarvis.core.notifications import Level, NotificationPosted, NotificationService
from jarvis.core.permissions import Risk, ToolSpec
from jarvis.db.database import Database
from jarvis.ui.main_window import MainWindow
from jarvis.ui.pages.activity import ActivityPage, chain_text
from jarvis.ui.pages.approvals import ApprovalCard, ApprovalsPage, time_left
from jarvis.ui.tray import Tray, should_toast
from jarvis.ui.widgets.alerts import button_state


@pytest.fixture
async def notes(tmp_path):
    db = Database(tmp_path / "n.db")
    db.migrate()
    bus = EventBus()
    yield NotificationService(db, bus), bus
    db.close()


async def test_notify_store_publish_and_read(notes):
    svc, bus = notes
    got = []

    async def on(e):
        got.append(e)

    bus.subscribe(NotificationPosted, on)
    nid = await svc.notify(Level.WARNING, "  Disk almost full ", "C: has 11 GB free", "system")
    assert nid and got[0].title == "Disk almost full" and got[0].level == "warning"
    assert await svc.unread_count() == 1
    items = await svc.recent()
    assert items[0].body == "C: has 11 GB free" and not items[0].read
    await svc.mark_all_read()
    assert await svc.unread_count() == 0 and (await svc.recent())[0].read


async def test_notify_validates_and_collapses_repeats(notes):
    svc, _ = notes
    with pytest.raises(ValueError):
        await svc.notify("loud", "x")
    with pytest.raises(ValueError):
        await svc.notify(Level.INFO, "   ")
    assert await svc.notify(Level.INFO, "same", "body") is not None
    assert await svc.notify(Level.INFO, "same", "body") is None  # repeat within window
    assert await svc.notify(Level.INFO, "same", "other body") is not None
    long = await svc.notify(Level.INFO, "t" * 500, "b" * 9000)
    item = next(n for n in await svc.recent() if n.id == long)
    assert len(item.title) == 200 and len(item.body) == 4000


def test_button_state_and_toast_levels(notes):
    assert should_toast("warning", "warning") and should_toast("critical", "warning")
    assert not should_toast("info", "warning") and not should_toast("critical", "off")
    assert should_toast("success", "info")
    assert button_state([]) == (0, "")


async def test_approval_request_notifies_and_badges(services, qtbot):
    window = MainWindow(services)
    qtbot.addWidget(window)
    services.permissions.register_tool(ToolSpec("apps.install", Risk.ASK))
    await services.permissions.grant(USER, "forge", "apps.install")
    aid = await services.approvals.request(agent("forge"), "apps.install", "install 7zip")
    await window.refresh_badges()
    assert window.nav.buttons["approvals"].text() == "APPROVALS  ·  1"
    await window.alerts.reload()
    assert window.alerts.text() == "ALERTS · 1"
    assert window.alerts.property("state") == "warn"
    assert "install 7zip" in window.alerts.items[0].body
    window.alerts.open_popup()
    assert window.alerts.popup.list.count() == 1
    window.alerts.popup.close()
    await window.alerts.mark_all_read()
    await window.alerts.reload()
    assert window.alerts.text() == "ALERTS"
    await services.approvals.decide(USER, aid, False)
    await window.refresh_badges()
    assert window.nav.buttons["approvals"].text() == "APPROVALS"


async def test_tray_toasts_by_level(services, qtbot):
    window = MainWindow(services)
    qtbot.addWidget(window)
    tray = Tray(window, services.bus, "warning", window.show_section)
    tray.show()
    if not tray.isSystemTrayAvailable():
        pytest.skip("no system tray here")
    await services.notifications.notify(Level.INFO, "quiet")
    assert tray.toasts_shown == 0
    await services.notifications.notify(Level.CRITICAL, "loud", "test")
    assert tray.toasts_shown == 1
    tray.open_approvals()
    assert window.current_section() == "approvals"
    tray.hide()


async def test_approvals_page_user_decides(services, qtbot):
    page = ApprovalsPage(services)
    qtbot.addWidget(page)
    await page.reload()
    assert page.empty.isVisibleTo(page) and not page.cards
    services.permissions.register_tool(ToolSpec("apps.install", Risk.ASK))
    await services.permissions.grant(USER, "forge", "apps.install")
    aid = await services.approvals.request(agent("forge"), "apps.install", "install 7zip",
                                           {"package": "7zip"})
    await page.reload()
    assert list(page.cards) == [aid] and page.pending_count.text() == "1 waiting"
    waiter = asyncio.ensure_future(services.approvals.wait(aid))
    await page.decide(aid, True)
    assert await waiter == "approved"
    assert not page.cards and page.empty.isVisibleTo(page)
    assert not [c for c in page.findChildren(ApprovalCard) if c.isVisibleTo(page)]
    assert page.history.item(0, 3).text() == "approved"
    assert page.history.item(0, 4).text() == str(USER)  # decided by the user, nobody else
    await page.decide(aid, False)  # already decided: shown, not crashed
    assert "already" in page.error.text()


def test_time_left():
    from datetime import datetime, timedelta

    now = datetime(2026, 12, 8, 12, 0, 0)
    assert time_left(now + timedelta(seconds=125), now) == "2m 05s left"
    assert time_left(now + timedelta(seconds=9), now) == "9s left"
    assert time_left(now - timedelta(seconds=1), now) == "expiring"


async def test_activity_page_filters_and_verifies(services, qtbot):
    page = ActivityPage(services)
    qtbot.addWidget(page)
    await services.audit.record(agent("atlas"), "files.search", "allowed", {"q": "taxes"})
    await services.audit.record(agent("forge"), "apps.install", "denied")
    await page.reload()
    assert page.table.rowCount() >= 3
    page.search.setText("taxes")
    await page.reload()
    assert page.table.rowCount() == 1 and page.table.item(0, 1).text() == "agent:atlas"
    assert "q=taxes" in page.table.item(0, 4).text()
    page.search.setText("")
    page.outcome.setCurrentIndex(page.outcome.findData("denied"))  # schedules its own reload
    for _ in range(100):
        await asyncio.sleep(0.02)
        if page.table.rowCount() == 1 and page.table.item(0, 2).text() == "apps.install":
            break
    assert [page.table.item(r, 2).text() for r in range(page.table.rowCount())] == [
        "apps.install"]
    await page.verify()
    assert page.chain.text().startswith("CHAIN VERIFIED")
    assert page.chain.property("state") == "ok"


def test_chain_text():
    from jarvis.security.audit import VerifyResult

    assert chain_text(VerifyResult(False, 9, 4))[1] == "bad"
    assert "entry 4" in chain_text(VerifyResult(False, 9, 4))[0]

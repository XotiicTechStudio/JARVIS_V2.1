from PySide6.QtWidgets import QLabel, QWidget

from jarvis.ui.main_window import MainWindow, core_chip
from jarvis.ui.pages.planned import PlannedPage
from jarvis.ui.sections import BY_KEY, SECTIONS
from jarvis.ui.theme import stylesheet


def test_brief_sections_all_present():
    brief = {"HOME", "JARVIS CHAT", "AGENT HQ", "AGENT ECONOMY", "BOT LAB", "STOCK LAB",
             "AUTOMATIONS", "SYSTEM MONITOR", "FILE MANAGER", "MEMORY", "RESEARCH CENTER",
             "TASK MANAGER", "SETTINGS", "ACTIVITY LOG"}
    titles = {s.title for s in SECTIONS}
    assert brief <= titles
    assert len({s.key for s in SECTIONS}) == len(SECTIONS)


def test_navigation_switches_pages(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    assert w.current_section() == "home"
    for key in ("chat", "stocks", "activity", "home"):
        w.nav.buttons[key].click()
        assert w.current_section() == key
        assert w.nav.buttons[key].isChecked()


def test_unbuilt_pages_are_honest(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    page = w.pages["economy"]
    assert isinstance(page, PlannedPage)
    texts = " ".join(lbl.text() for lbl in page.findChildren(QLabel))
    assert "M6" in texts and "shows no data at all" in texts


def test_page_factories_replace_planned_pages(qtbot):
    class Custom(QWidget):
        pass

    w = MainWindow(page_factories={"home": lambda s: Custom()})
    qtbot.addWidget(w)
    assert isinstance(w.pages["home"], Custom)


def test_core_chip_without_services():
    assert core_chip(None) == ("CORE OFFLINE", "bad")


def test_stylesheet_builds(qtbot):
    css = stylesheet()
    assert "#navButton" in css and "#glass" in css
    assert BY_KEY["stocks"].blurb.endswith("never real money.")



async def test_window_built_in_loop_loads_page_data(services, qtbot):
    """As in app.run_ui: pages built inside the running loop load their data by themselves."""
    import asyncio

    from jarvis.ui.pages.registry import page_factories

    window = MainWindow(services, page_factories())
    qtbot.addWidget(window)
    settings = window.pages["settings"]
    activity = window.pages["activity"]
    for _ in range(100):
        await asyncio.sleep(0.02)
        if settings.status.text() != "checking…" and activity.table.rowCount() > 0:
            break
    assert settings.status.text() != "checking…"
    assert activity.table.rowCount() > 0


def test_times_are_12_hour():
    from datetime import datetime

    from jarvis.ui.timefmt import clock

    assert clock(datetime(2026, 12, 8, 0, 5)) == "12:05 AM"
    assert clock(datetime(2026, 12, 8, 9, 7, 3), seconds=True) == "9:07:03 AM"
    assert clock(datetime(2026, 12, 8, 12, 0)) == "12:00 PM"
    assert clock(datetime(2026, 12, 8, 15, 27)) == "3:27 PM"

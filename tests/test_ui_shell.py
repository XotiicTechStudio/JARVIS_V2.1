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

"""Which built page class serves which section. Sections not listed show PlannedPage."""

from __future__ import annotations

from jarvis.ui.main_window import PageFactory
from jarvis.ui.pages.home import HomePage


def page_factories() -> dict[str, PageFactory]:
    return {
        "home": lambda services: HomePage(services),
    }

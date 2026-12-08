"""Which built page class serves which section. Sections not listed show PlannedPage."""

from __future__ import annotations

from jarvis.ui.main_window import PageFactory
from jarvis.ui.pages.activity import ActivityPage
from jarvis.ui.pages.approvals import ApprovalsPage
from jarvis.ui.pages.chat import ChatPage
from jarvis.ui.pages.home import HomePage
from jarvis.ui.pages.memory import MemoryPage
from jarvis.ui.pages.settings import SettingsPage
from jarvis.ui.pages.system import SystemPage


def page_factories() -> dict[str, PageFactory]:
    return {
        "home": lambda services: HomePage(services),
        "system": lambda services: SystemPage(services),
        "approvals": lambda services: ApprovalsPage(services),
        "activity": lambda services: ActivityPage(services),
        "settings": lambda services: SettingsPage(services),
        "chat": lambda services: ChatPage(services),
        "memory": lambda services: MemoryPage(services),
    }

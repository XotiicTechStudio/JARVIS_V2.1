"""Main window: header (brand, live status chips, clock), navigation rail and page stack."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtCore import QDateTime, Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from jarvis import __version__
from jarvis.core.events import ApprovalDecided, ApprovalRequested
from jarvis.models.router import ModelStatusChanged
from jarvis.ui.asyncutil import schedule
from jarvis.ui.pages.planned import PlannedPage
from jarvis.ui.sections import SECTIONS
from jarvis.ui.widgets.alerts import AlertsButton
from jarvis.ui.widgets.backdrop import Backdrop
from jarvis.ui.widgets.nav import NavRail

if TYPE_CHECKING:
    from jarvis.services import Services

WINDOW_TITLE = "J.A.R.V.I.S."
PageFactory = Callable[["Services | None"], QWidget]


def core_chip(services: Services | None) -> tuple[str, str]:
    """Text and state for the core status chip."""
    if services is None:
        return "CORE OFFLINE", "bad"
    if not services.audit_check.ok:
        return f"AUDIT CHAIN BROKEN @ {services.audit_check.first_bad_id}", "bad"
    return "CORE ONLINE · AUDIT VERIFIED", "ok"


def model_chip(services: Services | None) -> tuple[str, str]:
    """Text and state for the model chip, from the router's real status."""
    if services is None:
        return "MODEL · OFFLINE", "bad"
    st = services.models.status
    name = st.model.upper()
    if st.ready:
        return f"MODEL {name} · ONLINE", "ok"
    if st.online:
        return f"MODEL {name} · NOT INSTALLED", "warn"
    return f"MODEL {name} · OLLAMA OFFLINE", "bad"


def status_text(services: Services | None) -> str:
    text, _ = core_chip(services)
    return f"v{__version__} · {text.lower()}"


class MainWindow(QMainWindow):
    def __init__(
        self,
        services: Services | None = None,
        page_factories: dict[str, PageFactory] | None = None,
    ) -> None:
        super().__init__()
        self.services = services
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1440, 900)
        self.setMinimumSize(1180, 720)

        root = Backdrop(self)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_header(root))

        body = QHBoxLayout()
        body.setSpacing(0)
        self.nav = NavRail(root)
        self.stack = QStackedWidget(root)
        self.pages: dict[str, QWidget] = {}
        factories = page_factories or {}
        for section in SECTIONS:
            factory = factories.get(section.key)
            page = factory(services) if factory else PlannedPage(section)
            self.pages[section.key] = page
            self.stack.addWidget(page)
        body.addWidget(self.nav)
        body.addWidget(self.stack, 1)
        outer.addLayout(body, 1)
        self.setCentralWidget(root)

        self.nav.section_selected.connect(self.show_section)
        self.show_section("home")
        if services is not None:
            services.bus.subscribe(ApprovalRequested, self._approvals_changed)
            services.bus.subscribe(ApprovalDecided, self._approvals_changed)
            services.bus.subscribe(ModelStatusChanged, self._model_changed)
            schedule(self.refresh_badges())

    async def _model_changed(self, _e: object) -> None:
        self.refresh_model_chip()

    def refresh_model_chip(self) -> None:
        text, state = model_chip(self.services)
        self.model_chip.setText(text)
        self.model_chip.setProperty("state", state)
        self.model_chip.style().unpolish(self.model_chip)
        self.model_chip.style().polish(self.model_chip)

    async def _approvals_changed(self, _e: object) -> None:
        await self.refresh_badges()

    async def refresh_badges(self) -> None:
        if self.services is not None:
            self.nav.set_badge("approvals", len(await self.services.approvals.pending()))

    def _build_header(self, parent: QWidget) -> QWidget:
        header = QWidget(parent)
        header.setObjectName("header")
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        header.setFixedHeight(56)
        row = QHBoxLayout(header)
        row.setContentsMargins(22, 8, 22, 8)
        brand = QLabel("J.A.R.V.I.S.", header)
        brand.setObjectName("brand")
        row.addWidget(brand)
        row.addSpacing(18)

        text, state = core_chip(self.services)
        self.core_chip = self._chip(header, text, state)
        row.addWidget(self.core_chip)
        self.model_chip = self._chip(header, *model_chip(self.services))
        self.model_chip.setToolTip("Local model status (Ollama). Change it in Settings.")
        row.addWidget(self.model_chip)
        row.addStretch(1)
        self.alerts = AlertsButton(self.services.notifications if self.services else None, header)
        row.addWidget(self.alerts)
        row.addSpacing(14)

        self.clock = QLabel(header)
        self.clock.setObjectName("clock")
        row.addWidget(self.clock)
        self._tick()
        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._tick)
        self._clock_timer.start(1000)
        return header

    @staticmethod
    def _chip(parent: QWidget, text: str, state: str) -> QLabel:
        chip = QLabel(text, parent)
        chip.setObjectName("chip")
        chip.setProperty("state", state)
        return chip

    def _tick(self) -> None:
        self.clock.setText(QDateTime.currentDateTime().toString("ddd dd MMM  h:mm:ss AP").upper())

    def show_section(self, key: str) -> None:
        self.stack.setCurrentWidget(self.pages[key])
        self.nav.select(key)

    def current_section(self) -> str:
        current = self.stack.currentWidget()
        return next(k for k, w in self.pages.items() if w is current)

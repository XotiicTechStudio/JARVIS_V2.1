"""Activity Log: the tamper-evident audit trail, searchable, with a live chain check."""

from __future__ import annotations

import json
from datetime import UTC
from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QShowEvent
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from jarvis.core.events import AuditRecorded
from jarvis.ui import theme
from jarvis.ui.asyncutil import schedule
from jarvis.ui.widgets.glass import GlassPanel

if TYPE_CHECKING:
    from jarvis.db.models import AuditEntry
    from jarvis.security.audit import VerifyResult
    from jarvis.services import Services

OUTCOMES = ("", "info", "ok", "allowed", "pending", "approved", "rejected", "expired",
            "denied", "error")
BAD = {"denied", "rejected", "error"}
COLUMNS = ("TIME", "ACTOR", "ACTION", "OUTCOME", "DETAILS")


def chain_text(result: VerifyResult) -> tuple[str, str]:
    if result.ok:
        return f"CHAIN VERIFIED · {result.entries} entries, none edited", "ok"
    return f"CHAIN BROKEN at entry {result.first_bad_id}: edited outside JARVIS", "bad"


class ActivityPage(QWidget):
    LIMIT = 500

    def __init__(self, services: Services | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.services = services
        self._gen = 0
        grid = QGridLayout(self)
        grid.setContentsMargins(24, 20, 24, 20)
        panel = GlassPanel("Activity log", self)
        grid.addWidget(panel, 0, 0)

        self.chain = QLabel("chain not checked yet", panel)
        self.chain.setObjectName("chip")
        panel.header.addWidget(self.chain)
        self.verify_btn = QPushButton("VERIFY CHAIN", panel)
        self.verify_btn.clicked.connect(lambda: schedule(self.verify()))
        panel.header.addWidget(self.verify_btn)

        filters = QHBoxLayout()
        self.search = QLineEdit(panel)
        self.search.setPlaceholderText("Search actor, action or details…")
        self.search.setMaxLength(200)
        self.search.setClearButtonEnabled(True)
        self.outcome = QComboBox(panel)
        for o in OUTCOMES:
            self.outcome.addItem(o.upper() if o else "ALL OUTCOMES", o)
        self.count = QLabel("", panel)
        self.count.setObjectName("muted")
        filters.addWidget(self.search, 1)
        filters.addWidget(self.outcome)
        filters.addWidget(self.count)
        panel.body.addLayout(filters)

        self.table = QTableWidget(0, len(COLUMNS), panel)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        for col, width in enumerate((150, 170, 260, 100)):
            self.table.setColumnWidth(col, width)
        panel.body.addWidget(self.table, 1)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(250)
        self._debounce.timeout.connect(lambda: schedule(self.reload()))
        self.search.textChanged.connect(lambda _t: self._debounce.start())
        self.outcome.currentIndexChanged.connect(lambda _i: schedule(self.reload()))
        if services is not None:
            services.bus.subscribe(AuditRecorded, self._on_audit)
            self.show_chain(services.audit_check)
            schedule(self.reload())

    async def _on_audit(self, _e: AuditRecorded) -> None:
        await self.reload()

    async def reload(self) -> None:
        if self.services is None:
            return
        self._gen += 1
        gen = self._gen
        rows = await self.services.audit.recent(
            self.LIMIT, text=self.search.text(), outcome=self.outcome.currentData() or "")
        if gen == self._gen:  # ignore results overtaken by a newer reload
            self.show_rows(rows)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt override)
        super().showEvent(event)
        schedule(self.verify())  # re-check the chain whenever the page is opened

    async def verify(self) -> None:
        if self.services is not None:
            self.show_chain(await self.services.audit.verify())

    def show_chain(self, result: VerifyResult) -> None:
        text, state = chain_text(result)
        self.chain.setText(text)
        self.chain.setProperty("state", state)
        self.chain.style().unpolish(self.chain)
        self.chain.style().polish(self.chain)

    def show_rows(self, rows: list[AuditEntry]) -> None:
        self.table.setRowCount(len(rows))
        for r, e in enumerate(rows):
            when = e.ts.replace(tzinfo=UTC).astimezone().strftime("%Y-%m-%d %H:%M:%S")
            details = e.details if e.details != "{}" else ""
            try:
                details = ", ".join(f"{k}={v}" for k, v in json.loads(e.details).items())
            except (ValueError, AttributeError):
                pass
            for c, text in enumerate((when, e.actor, e.action, e.outcome, details)):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if e.outcome in BAD:
                    item.setForeground(QColor(theme.DANGER))
                self.table.setItem(r, c, item)
        n = len(rows)
        self.count.setText(f"{n} shown" + (f" (newest {self.LIMIT})" if n >= self.LIMIT else ""))

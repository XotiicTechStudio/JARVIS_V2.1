"""Approvals: sensitive actions waiting for the user's yes/no, and what was decided before.
The buttons act as the USER actor: this page is the only place a decision is made, and the
queue itself refuses decisions from agents or JARVIS (see core/approvals.py)."""

from __future__ import annotations

import json
from datetime import datetime
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from jarvis.core.actors import USER
from jarvis.core.approvals import ApprovalStatus, ApprovalView
from jarvis.core.clock import utcnow
from jarvis.core.events import ApprovalDecided, ApprovalRequested
from jarvis.ui import theme
from jarvis.ui.asyncutil import schedule
from jarvis.ui.timefmt import day_time
from jarvis.ui.widgets.glass import GlassPanel

if TYPE_CHECKING:
    from jarvis.services import Services

STATUS_COLOR = {
    ApprovalStatus.APPROVED: theme.OK, ApprovalStatus.REJECTED: theme.DANGER,
    ApprovalStatus.EXPIRED: theme.MUTED,
}


def local(ts: datetime | None) -> str:
    return "" if ts is None else day_time(ts)


def time_left(expires_at: datetime, now: datetime | None = None) -> str:
    secs = int((expires_at - (now or utcnow())).total_seconds())
    if secs <= 0:
        return "expiring"
    m, s = divmod(secs, 60)
    return f"{m}m {s:02d}s left" if m else f"{s}s left"


class ApprovalCard(QFrame):
    def __init__(self, view: ApprovalView, page: ApprovalsPage) -> None:
        super().__init__(page)
        self.view = view
        self.setObjectName("glass")
        col = QVBoxLayout(self)
        col.setContentsMargins(14, 10, 14, 12)
        top = QHBoxLayout()
        who = QLabel(f"{view.requester.upper()}  ·  {view.action}", self)
        who.setObjectName("panelTitle")
        risk = QLabel(view.risk.upper(), self)
        risk.setObjectName("chip")
        risk.setProperty("state", "warn")
        self.left = QLabel(time_left(view.expires_at), self)
        self.left.setObjectName("muted")
        top.addWidget(who)
        top.addStretch(1)
        top.addWidget(self.left)
        top.addWidget(risk)
        col.addLayout(top)
        summary = QLabel(view.summary, self)
        summary.setWordWrap(True)
        summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        col.addWidget(summary)
        if view.details:
            details = QLabel(json.dumps(view.details, indent=1, sort_keys=True)[:1500], self)
            details.setObjectName("muted")
            details.setWordWrap(True)
            details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            col.addWidget(details)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.reject = QPushButton("Reject", self)
        self.reject.setObjectName("danger")
        self.approve = QPushButton("Approve", self)
        self.approve.setObjectName("primary")
        for b, yes in ((self.reject, False), (self.approve, True)):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, y=yes: schedule(page.decide(view.id, y)))
            buttons.addWidget(b)
        col.addLayout(buttons)

    def disable(self) -> None:
        self.approve.setEnabled(False)
        self.reject.setEnabled(False)


class ApprovalsPage(QWidget):
    def __init__(self, services: Services | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.services = services
        self.cards: dict[str, ApprovalCard] = {}
        self._gen = 0
        grid = QGridLayout(self)
        grid.setContentsMargins(24, 20, 24, 20)
        grid.setSpacing(16)

        pending = GlassPanel("Waiting for you", self)
        self.pending_count = QLabel("", pending)
        self.pending_count.setObjectName("muted")
        pending.header.addWidget(self.pending_count)
        note = QLabel("Only you can decide. Agents and JARVIS can ask, never approve. "
                      "Unanswered requests expire as a no.", pending)
        note.setObjectName("muted")
        note.setWordWrap(True)
        pending.body.addWidget(note)
        scroll = QScrollArea(pending)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        holder = QWidget(scroll)
        self.card_box = QVBoxLayout(holder)
        self.card_box.setContentsMargins(0, 0, 4, 0)
        self.empty = QLabel("Nothing is waiting for approval.", holder)
        self.empty.setObjectName("muted")
        self.card_box.addWidget(self.empty)
        self.card_box.addStretch(1)
        scroll.setWidget(holder)
        pending.body.addWidget(scroll, 1)
        self.error = QLabel("", pending)
        self.error.setStyleSheet(f"color: {theme.DANGER};")
        pending.body.addWidget(self.error)
        grid.addWidget(pending, 0, 0)

        history = GlassPanel("Decided", self)
        self.history = QTableWidget(0, 5, history)
        self.history.setHorizontalHeaderLabels(["DECIDED", "REQUESTER", "ACTION", "RESULT", "BY"])
        self.history.verticalHeader().setVisible(False)
        self.history.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        head = self.history.horizontalHeader()
        for c in range(5):
            head.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        head.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        history.body.addWidget(self.history, 1)
        grid.addWidget(history, 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        self._clock = QTimer(self)
        self._clock.timeout.connect(self._tick)
        self._clock.start(1000)
        if services is not None:
            services.bus.subscribe(ApprovalRequested, self._changed)
            services.bus.subscribe(ApprovalDecided, self._changed)
            schedule(self.reload())

    async def _changed(self, _e: object) -> None:
        await self.reload()

    async def reload(self) -> None:
        if self.services is None:
            return
        self._gen += 1
        gen = self._gen
        pending = await self.services.approvals.pending()
        history = await self.services.approvals.history(100)
        if gen != self._gen:  # a newer reload started meanwhile: its data wins
            return
        self.show_pending(pending)
        self.show_history(history)

    async def decide(self, approval_id: str, approve: bool) -> None:
        if self.services is None:
            return
        card = self.cards.get(approval_id)
        if card is not None:
            card.disable()
        try:
            await self.services.approvals.decide(USER, approval_id, approve)
            self.error.setText("")
        except (ValueError, KeyError) as e:  # already decided/expired meanwhile
            self.error.setText(str(e))
        await self.reload()

    def show_pending(self, items: list[ApprovalView]) -> None:
        for key in [k for k in self.cards if k not in {v.id for v in items}]:
            card = self.cards.pop(key)
            card.hide()  # gone from view now; Qt frees it on the next event cycle
            self.card_box.removeWidget(card)
            card.deleteLater()
        for v in items:
            if v.id not in self.cards:
                card = ApprovalCard(v, self)
                self.cards[v.id] = card
                self.card_box.insertWidget(self.card_box.count() - 1, card)
        self.empty.setVisible(not items)
        self.pending_count.setText(f"{len(items)} waiting" if items else "")

    def show_history(self, rows: list[tuple[ApprovalView, datetime | None, str]]) -> None:
        self.history.setRowCount(len(rows))
        for r, (v, decided_at, by) in enumerate(rows):
            for c, text in enumerate((local(decided_at), v.requester, v.action,
                                      v.status.value, by)):
                item = QTableWidgetItem(text)
                item.setToolTip(v.summary)
                if c == 3:
                    item.setForeground(QColor(STATUS_COLOR.get(v.status, theme.TEXT)))
                self.history.setItem(r, c, item)

    def _tick(self) -> None:
        if not self.isVisible():
            return
        now = utcnow()
        for card in self.cards.values():
            card.left.setText(time_left(card.view.expires_at, now))

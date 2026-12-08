"""Header ALERTS button: unread count, coloured by the most serious unread alert. Clicking it opens
a popup with recent notifications and a 'mark all read' button."""

from __future__ import annotations

from datetime import UTC
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from jarvis.core.notifications import (
    RANK,
    Level,
    NotificationPosted,
    NotificationsRead,
    NotificationView,
)
from jarvis.ui import theme
from jarvis.ui.asyncutil import schedule

if TYPE_CHECKING:
    from jarvis.core.notifications import NotificationService

LEVEL_COLOR = {Level.INFO: theme.TEXT, Level.SUCCESS: theme.OK,
               Level.WARNING: theme.WARN, Level.CRITICAL: theme.DANGER}


def button_state(items: list[NotificationView]) -> tuple[int, str]:
    """(unread count, chip state) from the newest notifications."""
    unread = [n for n in items if not n.read]
    worst = max((RANK[n.level] for n in unread), default=0)
    return len(unread), {0: "", 1: "warn", 2: "bad"}[worst]


class AlertsPopup(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("popup")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedSize(420, 460)
        col = QVBoxLayout(self)
        col.setContentsMargins(14, 12, 14, 12)
        head = QHBoxLayout()
        title = QLabel("NOTIFICATIONS", self)
        title.setObjectName("panelTitle")
        head.addWidget(title)
        head.addStretch(1)
        self.mark_read = QPushButton("MARK ALL READ", self)
        head.addWidget(self.mark_read)
        col.addLayout(head)
        self.list = QListWidget(self)
        self.list.setWordWrap(True)
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        col.addWidget(self.list, 1)

    def show_items(self, items: list[NotificationView]) -> None:
        self.list.clear()
        if not items:
            self.list.addItem(QListWidgetItem("No notifications yet."))
            return
        for n in items:
            when = n.ts.replace(tzinfo=UTC).astimezone().strftime("%d %b %H:%M")
            dot = "●" if not n.read else "○"
            text = f"{dot} {n.title}   ·  {when}"
            if n.body:
                text += f"\n{n.body}"
            item = QListWidgetItem(text)
            item.setForeground(QColor(LEVEL_COLOR[n.level] if not n.read else theme.MUTED))
            item.setToolTip(f"from {n.source}")
            self.list.addItem(item)


class AlertsButton(QPushButton):
    def __init__(self, service: NotificationService | None, parent: QWidget | None = None,
                 ) -> None:
        super().__init__("ALERTS", parent)
        self.setObjectName("alerts")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.service = service
        self.items: list[NotificationView] = []
        self._gen = 0
        self.setMinimumWidth(124)
        self.popup = AlertsPopup(self)
        self.popup.mark_read.clicked.connect(lambda: schedule(self.mark_all_read()))
        self.clicked.connect(self.open_popup)
        if service is not None:
            service.bus.subscribe(NotificationPosted, self._changed)
            service.bus.subscribe(NotificationsRead, self._changed)
            schedule(self.reload())
        self.apply([])

    async def _changed(self, _e: object) -> None:
        await self.reload()

    async def reload(self) -> None:
        if self.service is not None:
            self._gen += 1
            gen = self._gen
            items = await self.service.recent(50)
            if gen == self._gen:
                self.apply(items)

    async def mark_all_read(self) -> None:
        if self.service is not None:
            await self.service.mark_all_read()

    def apply(self, items: list[NotificationView]) -> None:
        self.items = items
        count, state = button_state(items)
        self.setText(f"ALERTS · {count}" if count else "ALERTS")
        self.setProperty("state", state)
        self.style().unpolish(self)
        self.style().polish(self)
        if self.popup.isVisible():
            self.popup.show_items(items)

    def open_popup(self) -> None:
        self.popup.show_items(self.items)
        below = self.mapToGlobal(QPoint(self.width() - self.popup.width(), self.height() + 6))
        self.popup.move(below)
        self.popup.show()

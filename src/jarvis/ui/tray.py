"""System tray icon: open JARVIS / Approvals / quit, and Windows pop-ups (toasts) for
notifications at or above the level set by JARVIS_TOAST_LEVEL."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from jarvis.core.event_bus import EventBus
from jarvis.core.notifications import RANK, Level, NotificationPosted

TOAST_ICON = {
    Level.INFO: QSystemTrayIcon.MessageIcon.Information,
    Level.SUCCESS: QSystemTrayIcon.MessageIcon.Information,
    Level.WARNING: QSystemTrayIcon.MessageIcon.Warning,
    Level.CRITICAL: QSystemTrayIcon.MessageIcon.Critical,
}


def reactor_icon(size: int = 64) -> QIcon:
    """A small arc-reactor icon drawn in code (no image files to ship)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QPointF(size / 2, size / 2)
    glow = QRadialGradient(c, size / 2)
    glow.setColorAt(0.0, QColor(220, 250, 255))
    glow.setColorAt(0.35, QColor(58, 216, 255))
    glow.setColorAt(1.0, QColor(58, 216, 255, 0))
    p.setBrush(glow)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(c, size * 0.3, size * 0.3)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(58, 216, 255), size * 0.07))
    r = size * 0.42
    p.drawArc(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), 30 * 16, 120 * 16)
    p.drawArc(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), 210 * 16, 120 * 16)
    p.end()
    return QIcon(pm)


def should_toast(level: str, threshold: str) -> bool:
    if threshold == "off":
        return False
    return RANK[Level(level)] >= RANK[Level(threshold)]


class Tray(QSystemTrayIcon):
    def __init__(self, window: QWidget, bus: EventBus | None, toast_level: str,
                 open_section: Callable[[str], None]) -> None:
        super().__init__(reactor_icon(), window)
        self.window = window
        self.toast_level = toast_level
        self.toasts_shown = 0
        self.setToolTip("J.A.R.V.I.S.")
        menu = QMenu(window)
        self.actions_ = {
            "open": QAction("Open JARVIS", menu),
            "approvals": QAction("Approvals", menu),
            "pet": QAction("Desktop JARVIS", menu),
            "quit": QAction("Quit JARVIS", menu),
        }
        self.actions_["open"].triggered.connect(self.show_window)
        self._open_section = open_section
        self.actions_["approvals"].triggered.connect(self.open_approvals)
        self.actions_["quit"].triggered.connect(QApplication.quit)
        menu.addAction(self.actions_["open"])
        menu.addAction(self.actions_["approvals"])
        self.actions_["pet"].setCheckable(True)
        self.actions_["pet"].setVisible(False)  # shown once a pet is attached
        menu.addAction(self.actions_["pet"])
        menu.addSeparator()
        menu.addAction(self.actions_["quit"])
        self.setContextMenu(menu)
        self.activated.connect(self._activated)
        self.messageClicked.connect(self.show_window)
        if bus is not None:
            bus.subscribe(NotificationPosted, self._on_notification)

    def attach_command_bar(self, popup: Callable[[], None], shortcut: str) -> None:
        act = QAction(f"Quick command   {shortcut}" if shortcut else "Quick command", self)
        act.triggered.connect(popup)
        menu = self.contextMenu()
        menu.insertAction(self.actions_["approvals"], act)
        self.actions_["command"] = act

    def attach_pet(self, visible: bool, toggle: Callable[[bool], None]) -> None:
        act = self.actions_["pet"]
        act.setChecked(visible)
        act.setVisible(True)
        act.toggled.connect(toggle)

    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_window()

    def open_approvals(self) -> None:
        self.show_window()
        self._open_section("approvals")

    def show_window(self) -> None:
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    async def _on_notification(self, e: NotificationPosted) -> None:
        if should_toast(e.level, self.toast_level) and self.isVisible():
            self.showMessage(f"JARVIS · {e.title}", e.body or e.title,
                             TOAST_ICON[Level(e.level)], 8000)
            self.toasts_shown += 1

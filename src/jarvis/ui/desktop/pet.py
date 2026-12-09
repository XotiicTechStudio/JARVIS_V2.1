"""Desktop JARVIS: a see-through reactor that lives on the desktop (drag it anywhere), and a
compact assistant bubble that opens when you click it. It talks through the same chat service
as the app, so everything stays permission-checked and saved."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QColor,
    QContextMenuEvent,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from jarvis.models.ollama import OllamaError
from jarvis.ui import icons, theme, uiprefs
from jarvis.ui.asyncutil import schedule
from jarvis.ui.presence_bridge import PresenceBridge
from jarvis.ui.reactor_paint import paint_reactor
from jarvis.ui.uiprefs import UiPrefs

if TYPE_CHECKING:
    from jarvis.services import Services

STATE_STYLE: dict[str, tuple[str, float]] = {  # colour, spin speed
    "idle": (theme.ACCENT, 1.0), "listening": (theme.ACCENT, 2.0),
    "thinking": (theme.ACCENT, 3.2), "speaking": (theme.ACCENT, 2.2),
    "working": (theme.ACCENT, 2.6), "delegating": (theme.ACCENT, 2.6),
    "warning": (theme.WARN, 1.4), "error": (theme.DANGER, 0.8),
}
STATE_TEXT = {"idle": "Standing by", "listening": "Listening", "thinking": "Thinking…",
              "speaking": "Speaking", "working": "Working", "delegating": "Delegating",
              "warning": "Needs your attention", "error": "Error"}
DRAG_THRESHOLD = 5


def place_on_screen(rect: QRect, screens: list[QRect]) -> QPoint:
    """Keep a window fully on one of the available screens (monitors can change)."""
    if not screens:
        return rect.topLeft()
    best = max(screens, key=lambda s: s.intersected(rect).width() * s.intersected(rect).height())
    if best.intersected(rect).isEmpty():
        best = screens[0]
    x = min(max(rect.x(), best.left()), best.right() - rect.width())
    y = min(max(rect.y(), best.top()), best.bottom() - rect.height())
    return QPoint(x, y)


def available_screens() -> list[QRect]:
    return [s.availableGeometry() for s in QGuiApplication.screens()]


class AssistantBubble(QWidget):
    """Compact chat next to the pet: type, get a streamed answer, jump into the app."""

    def __init__(self, services: Services | None, bridge: PresenceBridge,
                 open_app: Callable[[str], None]) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.services = services
        self.bridge = bridge
        self.open_app = open_app
        self.conversation_id: int | None = None
        self._busy = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(QSize(400, 300))
        col = QVBoxLayout(self)
        col.setContentsMargins(18, 14, 18, 16)
        col.setSpacing(10)

        head = QHBoxLayout()
        mark = QLabel(self)
        mark.setPixmap(icons.pixmap("reactor", theme.ACCENT, 20))
        title = QLabel("JARVIS", self)
        title.setObjectName("panelTitle")
        self.state = QLabel("", self)
        self.state.setObjectName("muted")
        close = QPushButton("✕", self)
        close.setObjectName("link")
        close.setToolTip("Close (Esc)")
        close.clicked.connect(self.hide)
        head.addWidget(mark)
        head.addWidget(title)
        head.addSpacing(6)
        head.addWidget(self.state, 1)
        head.addWidget(close)
        col.addLayout(head)

        self.reply = QLabel("How can I help, sir?", self)
        self.reply.setWordWrap(True)
        self.reply.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.reply.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.reply.setObjectName("bubbleReply")
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(self.reply)
        self.reply_scroll = scroll
        col.addWidget(scroll, 1)

        row = QHBoxLayout()
        self.input = QLineEdit(self)
        self.input.setPlaceholderText("Ask JARVIS…")
        self.input.setMaxLength(2000)
        self.input.returnPressed.connect(lambda: schedule(self.ask()))
        self.send_btn = QPushButton(self)
        self.send_btn.setObjectName("primary")
        self.send_btn.setIcon(icons.icon("send", "#ffffff"))
        self.send_btn.setToolTip("Send")
        self.send_btn.clicked.connect(lambda: schedule(self.ask()))
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)
        col.addLayout(row)

        quick = QHBoxLayout()
        for key, label in (("home", "Open app"), ("chat", "Full chat"), ("memory", "Memory"),
                           ("system", "System")):
            b = QPushButton(label, self)
            b.setObjectName("chipButton")
            b.clicked.connect(lambda _=False, k=key: self.open_app(k))
            quick.addWidget(b)
        col.addLayout(quick)
        bridge.stateChanged.connect(self._state_changed)
        self._state_changed()

    def _state_changed(self) -> None:
        self.state.setText(STATE_TEXT.get(str(self.bridge.state), str(self.bridge.state)))

    async def ask(self) -> None:
        text = self.input.text().strip()
        if not text or self._busy or self.services is None:
            return
        self._busy = True
        self.send_btn.setEnabled(False)
        self.input.clear()
        self.reply.setText("…")
        parts: list[str] = []
        try:
            if self.conversation_id is None:
                self.conversation_id = await self.services.chat.new_conversation()
            async for chunk in self.services.chat.send(self.conversation_id, text):
                parts.append(chunk.content)
                self.reply.setText("".join(parts))
                bar = self.reply_scroll.verticalScrollBar()
                bar.setValue(bar.maximum())
        except (OllamaError, ValueError) as e:
            self.reply.setText(f"I couldn't answer: {e}")
        finally:
            self._busy = False
            self.send_btn.setEnabled(True)
            self.input.setFocus()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)
        bg = QColor(theme.SURFACE)
        bg.setAlpha(236)  # slightly see-through, still readable
        p.fillPath(path, bg)
        edge = QColor(theme.ACCENT)
        edge.setAlpha(90)
        p.setPen(QPen(edge, 1))
        p.drawPath(path)
        p.end()


class DesktopPet(QWidget):
    """The floating reactor. Left-drag moves it, click opens the assistant, right-click menu."""

    def __init__(self, services: Services | None, prefs: UiPrefs, prefs_path: Path,
                 open_app: Callable[[str], None], quit_app: Callable[[], None]) -> None:
        self.prefs = prefs
        super().__init__(None, self._flags(prefs.pet_on_top))
        self.services = services
        self.prefs_path = prefs_path
        self.open_app = open_app
        self.quit_app = quit_app
        self.on_visibility: Callable[[bool], None] | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("JARVIS desktop")
        self.setToolTip("JARVIS: click to talk, drag to move, right-click for options")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(prefs.pet_size, prefs.pet_size)
        self.bridge = PresenceBridge(services.presence if services else None,
                                     services.bus if services else None, self)
        self.bubble = AssistantBubble(services, self.bridge, open_app)
        self._press: QPoint | None = None
        self._origin = QPoint()
        self._dragging = False
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(33)
        self.move(self._initial_pos())

    @staticmethod
    def _flags(on_top: bool) -> Qt.WindowType:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        return flags | Qt.WindowType.WindowStaysOnTopHint if on_top else flags

    def _initial_pos(self) -> QPoint:
        screens = available_screens()
        size = self.size()
        if self.prefs.pet_x < 0 or self.prefs.pet_y < 0:
            main = screens[0] if screens else QRect(0, 0, 1280, 720)
            return QPoint(main.right() - size.width() - 40, main.bottom() - size.height() - 40)
        return place_on_screen(QRect(QPoint(self.prefs.pet_x, self.prefs.pet_y), size), screens)

    # --- interaction ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.globalPosition().toPoint()
            self._origin = self.pos()
            self._dragging = False

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._press is None:
            return
        delta = event.globalPosition().toPoint() - self._press
        if not self._dragging and delta.manhattanLength() > DRAG_THRESHOLD:
            self._dragging = True
            self.bubble.hide()
        if self._dragging:
            self.move(self._origin + delta)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        self._press = None
        if self._dragging:
            self.move(place_on_screen(self.geometry(), available_screens()))
            self.save_position()
        else:
            self.toggle_bubble()

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        menu = QMenu(self)
        menu.addAction("Talk to JARVIS", self.toggle_bubble)
        menu.addAction("Open JARVIS app", lambda: self.open_app("home"))
        menu.addSeparator()
        on_top = QAction("Always on top", menu)
        on_top.setCheckable(True)
        on_top.setChecked(self.prefs.pet_on_top)
        on_top.toggled.connect(self.set_on_top)
        menu.addAction(on_top)
        size = menu.addMenu("Size")
        for label, px in (("Small", 110), ("Medium", 150), ("Large", 200)):
            act = QAction(label, size)
            act.triggered.connect(self._size_setter(px))
            size.addAction(act)
            act.setCheckable(True)
            act.setChecked(self.prefs.pet_size == px)
        menu.addAction("Hide desktop JARVIS", self.hide_pet)
        menu.addSeparator()
        menu.addAction("Quit JARVIS", self.quit_app)
        menu.exec(event.globalPos())

    def _size_setter(self, px: int) -> Callable[[], None]:
        return lambda: self.set_size(px)

    def toggle_bubble(self) -> None:
        if self.bubble.isVisible():
            self.bubble.hide()
            return
        self.show_bubble()

    def show_bubble(self) -> None:
        g = self.geometry()
        b = self.bubble.size()
        # prefer the left of the pet, centred vertically; keep it on screen
        want = QRect(QPoint(g.left() - b.width() - 8, g.center().y() - b.height() // 2), b)
        screens = available_screens()
        if screens and want.left() < min(s.left() for s in screens):
            want.moveLeft(g.right() + 8)
        self.bubble.move(place_on_screen(want, screens))
        self.bubble.show()
        self.bubble.raise_()
        self.bubble.activateWindow()
        self.bubble.input.setFocus()

    def ask(self, text: str) -> None:
        """Open the bubble and ask JARVIS (used by the command bar)."""
        self.show_bubble()
        self.bubble.input.setText(text)
        schedule(self.bubble.ask())

    def set_on_top(self, on: bool) -> None:
        self.prefs.pet_on_top = on
        pos = self.pos()
        self.setWindowFlags(self._flags(on))
        self.move(pos)
        self.show()
        self._save()

    def set_size(self, px: int) -> None:
        centre = self.geometry().center()
        self.prefs.pet_size = px
        self.prefs.clamp()
        self.setFixedSize(self.prefs.pet_size, self.prefs.pet_size)
        self.move(centre - QPoint(self.width() // 2, self.height() // 2))
        self.save_position()

    def hide_pet(self) -> None:
        self.bubble.hide()
        self.hide()
        self.prefs.pet_enabled = False
        self._save()
        if self.on_visibility:
            self.on_visibility(False)

    def show_pet(self) -> None:
        self.prefs.pet_enabled = True
        self._save()
        self.show()
        if self.on_visibility:
            self.on_visibility(True)

    def save_position(self) -> None:
        self.prefs.pet_x, self.prefs.pet_y = self.x(), self.y()
        self._save()

    def _save(self) -> None:
        # Re-read so changes made in Settings meanwhile are kept; only the pet fields change.
        current = uiprefs.load(self.prefs_path)
        for name in ("pet_enabled", "pet_on_top", "pet_size", "pet_x", "pet_y"):
            setattr(current, name, getattr(self.prefs, name))
        uiprefs.save(self.prefs_path, current)

    # --- painting ---------------------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        c = w / 2
        color, speed = STATE_STYLE.get(str(self.bridge.state), STATE_STYLE["idle"])
        glow = QRadialGradient(QPointF(c, c), c)
        g = QColor(color)
        g.setAlpha(60)
        glow.setColorAt(0.0, g)
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(c, c), c, c)
        calm = self.prefs.reduced_motion
        paint_reactor(p, c, c, (w / 2 - 4) / 160, time.monotonic() - self._t0,
                      calm=calm, color=color, speed=speed)
        p.end()

    def closeEvent(self, event: object) -> None:
        self.bubble.close()
        self.bridge.close()
        super().closeEvent(event)  # type: ignore[arg-type]

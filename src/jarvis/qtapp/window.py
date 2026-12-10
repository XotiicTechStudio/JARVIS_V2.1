"""The native main window and the floating dock, with the Windows app's look."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from jarvis import __version__
from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.more import PAGES
from jarvis.qtapp.pages import STATE_TEXT, Page, button, label
from jarvis.qtapp.theme import rgb
from jarvis.qtapp.widgets import HoloView, paint_frame


def paint_backdrop(p: QPainter, w: int, h: int) -> None:
    """Deep red-black with soft red glows and faint diagonal lines (like the Windows app)."""
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, rgb(30, 6, 12))
    g.setColorAt(1, rgb(8, 2, 5))
    p.fillRect(0, 0, w, h, g)
    for cx, cy, r, a in ((0.75 * w, 0.15 * h, 0.8 * w, 70), (0.1 * w, h, 0.6 * w, 60)):
        rg = QRadialGradient(cx, cy, r)
        rg.setColorAt(0, rgb(200, 10, 35, a))
        rg.setColorAt(1, rgb(200, 10, 35, 0))
        p.fillRect(0, 0, w, h, rg)
    p.setPen(QPen(rgb(255, 60, 80, 10), 1))
    step = 140
    for x in range(-h, w + h, step):
        p.drawLine(x, h, x + h // 2, 0)


class SideMenu(QWidget):
    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        paint_frame(p, QRectF(self.rect()).adjusted(6, 6, -6, -6), 14)
        p.end()


class TitleBar(QWidget):
    """Brand, online dot and the window buttons; drag it to move the window."""

    def __init__(self, win: MainWindow) -> None:
        super().__init__()
        self.win = win
        self.setFixedHeight(48)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 8, 0)
        self.brand = label("JARVIS", "panel", wrap=False)
        lay.addWidget(self.brand)
        lay.addStretch(1)
        self.online = QLabel("● Starting…")
        self.online.setStyleSheet("color: #ffb547;")
        lay.addWidget(self.online)
        self.dock_btn = button("Dock", tip="Show the floating hologram dock")
        lay.addWidget(self.dock_btn)
        for text, tip, fn in (("—", "Minimise", win.showMinimized),
                              ("☐", "Maximise", self._toggle_max), ("✕", "Close", win.close)):
            b = QPushButton(text)
            b.setProperty("chrome", True)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            lay.addWidget(b)

    def _toggle_max(self) -> None:
        if self.win.isMaximized():
            self.win.showNormal()
        else:
            self.win.showMaximized()

    def mousePressEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        self._toggle_max()


class MainWindow(QWidget):
    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__()
        self.bridge = bridge
        self.setWindowTitle("J.A.R.V.I.S.")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.resize(1360, 840)
        self.setMinimumSize(1000, 640)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.title = TitleBar(self)
        root.addWidget(self.title)
        body = QHBoxLayout()
        body.setContentsMargins(10, 4, 14, 14)
        body.setSpacing(14)
        menu = SideMenu()
        menu.setFixedWidth(200)
        mlay = QVBoxLayout(menu)
        mlay.setContentsMargins(16, 20, 16, 16)
        mlay.setSpacing(4)
        self.stack = QStackedWidget()
        self.pages: dict[str, Page] = {}
        self.group = QButtonGroup(self)
        self.nav: dict[str, QPushButton] = {}
        for key, text, cls in PAGES:
            page = cls(bridge)
            self.pages[key] = page
            self.stack.addWidget(page)
            b = QPushButton(text)
            b.setProperty("nav", True)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.show_page(k))
            self.group.addButton(b)
            self.nav[key] = b
            mlay.addWidget(b)
        mlay.addStretch(1)
        mlay.addWidget(label(f"XotiicTech · v{__version__}", muted=True))
        body.addWidget(menu)
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)
        self._toast = QLabel(self)
        self._toast.setStyleSheet("background: #2a060d; border: 1px solid #ff6b7e; "
                                  "border-radius: 8px; padding: 8px 14px;")
        self._toast.hide()
        self._toast_t = QTimer(self)
        self._toast_t.setSingleShot(True)
        self._toast_t.timeout.connect(self._toast.hide)
        bridge.ready.connect(self._ready)
        bridge.failed.connect(lambda m: self._online(False, "Couldn't start: " + m))
        bridge.got.connect(self._event)
        self.show_page("home")

    def show_page(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        self.nav[key].setChecked(True)
        self.stack.setCurrentWidget(page)
        page.shown()

    def toast(self, text: str) -> None:
        self._toast.setText(text)
        self._toast.adjustSize()
        self._toast.move(self.width() - self._toast.width() - 24,
                         self.height() - self._toast.height() - 24)
        self._toast.show()
        self._toast.raise_()
        self._toast_t.start(4000)

    def _online(self, ok: bool, text: str) -> None:
        self.title.online.setText("● " + text)
        self.title.online.setStyleSheet(f"color: {'#2ee08a' if ok else '#ffb547'};")

    def _ready(self) -> None:
        self._online(True, "Online")
        page = self.stack.currentWidget()
        if isinstance(page, Page):
            page.shown()

    def _event(self, name: str, d: Any) -> None:
        if name == "approval.needed" and isinstance(d, dict):
            self.toast("Needs your OK: " + str(d.get("summary", "")))

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        paint_backdrop(p, self.width(), self.height())
        p.setPen(QPen(rgb(255, 72, 96, 120), 1))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.end()


class Dock(QWidget):
    """The floating dock: his hologram (or reactor) on the desktop with nothing behind it,
    always on top. Click him to talk; the ring opens pages in the main window; drag to move."""

    def __init__(self, bridge: EngineBridge, main: MainWindow) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle("JARVIS Dock")
        self.main = main
        self.resize(300, 390)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        top = QHBoxLayout()
        close = button("✕", tip="Hide the dock")
        close.clicked.connect(self.hide)
        mode = button("Reactor", tip="Switch between his face and the reactor")
        mode.clicked.connect(lambda: self._mode(mode))
        for b in (close, mode):
            b.setStyleSheet("background: rgb(34, 5, 10); border: 1px solid #ff4860;")
        top.addWidget(close)
        top.addStretch(1)
        top.addWidget(mode)
        lay.addLayout(top)
        self.holo = HoloView("face")
        self.holo.clicked.connect(lambda: bridge.call("voice.listen"))
        lay.addWidget(self.holo, 1)
        self.status = label("", wrap=False)
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.status)
        ring = QHBoxLayout()
        ring.setSpacing(5)
        for key, text in (("chat", "Chat"), ("approvals", "Approvals"), ("discord", "Discord"),
                          ("home", "Open")):
            b = button(text)
            b.setStyleSheet("padding: 4px 9px; border-radius: 12px; font-size: 11px; "
                            "background: rgb(34, 5, 10); border: 1px solid #ff4860;")
            b.clicked.connect(lambda _=False, k=key: self._open(k))
            ring.addWidget(b)
        lay.addLayout(ring)
        bridge.got.connect(self._event)
        self._drag: QPoint | None = None

    def _mode(self, b: QPushButton) -> None:
        face = self.holo.mode != "face"
        self.holo.set_mode("face" if face else "reactor")
        b.setText("Reactor" if face else "Face")

    def _open(self, key: str) -> None:
        self.main.show_page(key)
        self.main.showNormal()
        self.main.raise_()
        self.main.activateWindow()

    def _event(self, name: str, d: Any) -> None:
        if not isinstance(d, dict):
            return
        if name == "voice.level":
            self.holo.life.voice(d.get("env") or [], d.get("step") or 0.05)
        elif name == "voice.state":
            self.holo.life.set_state(str(d.get("state", "idle")))
            self.status.setText(STATE_TEXT.get(str(d.get("state")), ""))

    def set_online(self, on: bool) -> None:
        self.holo.life.online = on

    # drag anywhere that isn't a button or his face
    def mousePressEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        # nothing behind him: a fully see-through window (only a faint floor glow)
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        rg = QRadialGradient(QPointF(self.width() / 2, self.height() * 0.85), self.width() * 0.4)
        rg.setColorAt(0, rgb(232, 16, 44, 40))
        rg.setColorAt(1, rgb(232, 16, 44, 0))
        p.setBrush(QBrush(rg))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(self.width() / 2, self.height() * 0.85), self.width() * 0.4,
                      self.height() * 0.08)
        p.end()

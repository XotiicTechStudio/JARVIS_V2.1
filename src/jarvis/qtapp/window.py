"""The native main window and the floating dock, with the Windows app's look."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QGradient,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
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

from jarvis.qtapp import icons
from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.more import PAGES
from jarvis.qtapp.pages import STATE_TEXT, Page, button, label
from jarvis.qtapp.theme import W_ICON, W_TEXT2, W, q, rgb
from jarvis.qtapp.widgets import GLOW_PAD, HoloView, paint_hud

NAV_ICONS = {"nexora": "chart", "home": "home",
             "chat": "chat", "approvals": "shield", "agents": "people",
             "stocks": "chart",
             "tasks": "tasks", "research": "search", "discord": "discord",
             "automations": "bolt", "system": "monitor", "files": "folder", "memory": "books",
             "activity": "history", "settings": "gear", "updates": "sync", "setup": "info"}


def paint_backdrop(p: QPainter, w: int, h: int) -> None:
    """A port of the Windows HudBackdrop: near-black, light pools, a glowing perspective grid
    floor, diagonal light beams, light specks and a vignette (all in the theme's colour)."""
    import random

    def c(argb: str, a: float | None = None) -> QColor:
        col = W(argb)
        if a is not None:
            col.setAlpha(max(0, min(255, int(a))))
        return col

    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.fillRect(0, 0, w, h, c("#01040C"))

    def pool(x: float, y: float, rx: float, ry: float, a: int) -> None:
        rg = QRadialGradient(QPointF(x, y), 1.0)
        rg.setCoordinateMode(QGradient.CoordinateMode.ObjectMode)
        rg.setCenter(0.5, 0.5)
        rg.setFocalPoint(0.5, 0.5)
        rg.setRadius(0.5)
        rg.setColorAt(0, c("#1E6EF0", a))
        rg.setColorAt(1, c("#1E6EF0", 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(rg))
        p.drawEllipse(QPointF(x, y), rx, ry)

    pool(w * 0.72, h * 0.05, w * 0.6, h * 0.55, 0x3A)
    pool(w * 0.08, h * 0.95, w * 0.55, h * 0.45, 0x30)
    pool(w * 0.5, h * 0.5, w * 0.5, h * 0.5, 0x14)
    horizon = h * 0.62
    p.setPen(QPen(c("#263A9CFF"), 1))
    for i in range(-24, 25):
        p.drawLine(QPointF(w / 2 + i * w * 0.012, horizon), QPointF(w / 2 + i * w * 0.16, h))
    for j in range(1, 15):
        f = (j / 14) ** 2.2
        p.setPen(QPen(c("#3A9CFF", 0x10 + 0x30 * f), 1))
        y = horizon + (h - horizon) * f
        p.drawLine(QPointF(0, y), QPointF(w, y))
    fade = QLinearGradient(0, horizon - 2, 0, horizon - 2 + (h - horizon) * 0.35)
    fade.setColorAt(0, c("#FF01040C"))
    fade.setColorAt(1, c("#0001040C"))
    p.fillRect(QRectF(0, horizon - 2, w, (h - horizon) * 0.35), fade)

    def beam(x0: float, y0: float, x1: float, y1: float, width: float, a: int) -> None:
        g = QLinearGradient(x0, y0, x1, y1)
        g.setColorAt(0, c("#4FC3FF", 0))
        g.setColorAt(0.5, c("#4FC3FF", a))
        g.setColorAt(1, c("#4FC3FF", 0))
        wide = QPen(QBrush(g), width * 7)
        wide.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setOpacity(0.18)
        p.setPen(wide)
        p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        p.setOpacity(1)
        p.setPen(QPen(QBrush(g), width))
        p.drawLine(QPointF(x0, y0), QPointF(x1, y1))

    beam(w * 0.62, -h * 0.1, w * 0.95, h * 0.55, 3.0, 0x70)
    beam(w * 0.80, -h * 0.1, w * 1.05, h * 0.30, 2.0, 0x50)
    beam(w * 0.02, h * 0.25, w * 0.30, h * 1.05, 2.5, 0x48)
    beam(w * 0.40, h * 1.05, w * 0.10, h * 0.55, 1.6, 0x38)
    beam(w * 0.97, h * 0.55, w * 0.70, h * 1.05, 2.2, 0x50)
    rng = random.Random(7)  # noqa: S311 (where the specks go, not security)
    p.setPen(Qt.PenStyle.NoPen)
    for _ in range(70):
        x, y, r = rng.random(), rng.random(), 0.6 + rng.random() * 1.6
        tw = 0.45 + 0.55 * rng.random()
        p.setBrush(c("#7FD0FF", 150 * tw))
        p.drawEllipse(QPointF(x * w, y * h), r, r)
    vig = QRadialGradient(QPointF(w / 2, h / 2), max(w, h) * 0.75)
    vig.setColorAt(0.6, QColor(0, 0, 0, 0))
    vig.setColorAt(1, c("#B0000206"))
    p.fillRect(0, 0, w, h, vig)


class SideMenu(QWidget):
    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        g = GLOW_PAD
        paint_hud(p, QRectF(self.rect()).adjusted(g, g, -g, -g))
        p.end()


class TitleBar(QWidget):
    """The Windows title bar: his reactor and JARVIS on the left; online state and the window
    buttons on the right; drag it to move the window."""

    def __init__(self, win: MainWindow) -> None:
        super().__init__()
        self.win = win
        self.setFixedHeight(52)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 6, 0)
        lay.setSpacing(0)
        logo = HoloView("reactor")
        logo.setFixedSize(28, 28)
        logo.setCursor(Qt.CursorShape.ArrowCursor)
        logo.setToolTip("")
        lay.addWidget(logo)
        lay.addSpacing(12)
        brand = QLabel("JARVIS")
        brand.setStyleSheet("font-size: 17px; font-weight: 600; color: white;")
        lay.addWidget(brand)
        lay.addStretch(1)
        self.mode_btn = QPushButton("Good mode")
        self.mode_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode_btn.setToolTip("Click to switch. Bad mode = frank talk and cussing. It never "
                                 "changes what JARVIS is allowed to do. (Or say \"Jarvis, naughty "
                                 "boy\" / \"Jarvis, normal\".)")
        self.set_mode(False)
        lay.addWidget(self.mode_btn)
        lay.addSpacing(16)
        self.dot = QLabel()
        self.dot.setFixedSize(9, 9)
        lay.addWidget(self.dot)
        lay.addSpacing(8)
        self.online = QLabel("Starting…")
        lay.addWidget(self.online)
        lay.addSpacing(14)
        sep = QWidget()
        sep.setFixedSize(1, 18)
        sep.setStyleSheet(f"background: {q('#40A9BEDD')};")
        lay.addWidget(sep)
        lay.addSpacing(8)
        self.dock_btn = self._caption("dock", "Show the floating hologram dock")
        lay.addWidget(self.dock_btn)
        lay.addWidget(self._caption("min", "Minimize", win.showMinimized))
        self.max_btn = self._caption("max", "Maximize", self._toggle_max)
        lay.addWidget(self.max_btn)
        lay.addWidget(self._caption("close", "Close", win.close, close=True))
        self.set_online(None, "Starting…")

    def set_mode(self, bad: bool) -> None:
        """The Good/Bad mode pill: green when good, red when bad."""
        self.bad = bad
        col = "#FF5A6E" if bad else "#2EE08A"
        self.mode_btn.setText("Bad mode" if bad else "Good mode")
        self.mode_btn.setIcon(icons.qicon("warn" if bad else "face", col, size=13))
        self.mode_btn.setStyleSheet(
            f"QPushButton {{ color: {col}; border: 1px solid {col}; border-radius: 12px; "
            f"padding: 3px 12px; background: rgba(0, 0, 0, 90); font-weight: 600; }} "
            f"QPushButton:hover {{ background: rgba(255, 255, 255, 25); }}")

    def _caption(self, icon: str, tip: str, fn: Any = None, close: bool = False) -> QPushButton:
        b = QPushButton()
        b.setProperty("chrome", True)
        if close:
            b.setProperty("close", True)
        b.setIcon(icons.qicon(icon, W_TEXT2.name(), size=11 if icon != "dock" else 14))
        b.setIconSize(QSize(11, 11) if icon != "dock" else QSize(14, 14))
        b.setToolTip(tip)
        if fn is not None:
            b.clicked.connect(fn)
        return b

    def set_online(self, ok: bool | None, text: str) -> None:
        col = "#2EE08A" if ok else "#FFB547"
        self.online.setText(text)
        self.online.setStyleSheet(f"color: {col};")
        self.dot.setStyleSheet(f"background: {col}; border-radius: 4px;")
        glow_color(self.dot, QColor(col))

    def _toggle_max(self) -> None:
        if self.win.isMaximized():
            self.win.showNormal()
        else:
            self.win.showMaximized()
        self.max_btn.setIcon(icons.qicon("restore" if self.win.isMaximized() else "max",
                                         W_TEXT2.name(), size=11))

    def mousePressEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        self._toggle_max()


def glow_color(w: QWidget, col: QColor, radius: float = 10) -> None:
    from PySide6.QtWidgets import QGraphicsDropShadowEffect

    fx = QGraphicsDropShadowEffect(w)
    fx.setBlurRadius(radius)
    fx.setOffset(0, 0)
    fx.setColor(col)
    w.setGraphicsEffect(fx)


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
        body.setContentsMargins(12 - GLOW_PAD, 4 - GLOW_PAD, 16 - GLOW_PAD, 14 - GLOW_PAD)
        body.setSpacing(0)
        menu = SideMenu()
        menu.setFixedWidth(200)
        g = GLOW_PAD
        mlay = QVBoxLayout(menu)
        mlay.setContentsMargins(10 + g, 14 + g, 10 + g, 14 + g)
        mlay.setSpacing(4)
        self.stack = QStackedWidget()
        self.pages: dict[str, Page] = {}
        self.group = QButtonGroup(self)
        self.nav: dict[str, QPushButton] = {}
        for key, text, cls in PAGES:
            page = cls(bridge)
            self.pages[key] = page
            self.stack.addWidget(page)
            b = QPushButton("  " + text)
            b.setProperty("nav", True)
            b.setCheckable(True)
            b.setIcon(icons.qicon(NAV_ICONS.get(key, "info"), W_ICON.name(), "#ffffff", 15))
            b.setIconSize(QSize(15, 15))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.show_page(k))
            self.group.addButton(b)
            self.nav[key] = b
            mlay.addWidget(b)
        mlay.addStretch(1)
        brand = label("XotiicTech", muted=True)
        brand.setProperty("faint", True)
        brand.setContentsMargins(6, 8, 0, 0)
        mlay.addWidget(brand)
        body.addWidget(menu)
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)
        self._bg: QPixmap | None = None  # the backdrop, drawn once per window size
        self._toast = QLabel(self)
        self._toast.setStyleSheet(f"background: {q('#F0081430')}; border: 1px solid "
                                  f"{q('#E02677E8')}; border-radius: 8px; padding: 8px 14px;")
        self._toast.hide()
        self._toast_t = QTimer(self)
        self._toast_t.setSingleShot(True)
        self._toast_t.timeout.connect(self._toast.hide)
        self.title.mode_btn.clicked.connect(self._toggle_mode)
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
        from jarvis.qtapp import brand

        if (b := brand.get()) is not None:
            b.refresh_soon(page)  # text that arrives after the page opens

    def toast(self, text: str) -> None:
        self._toast.setText(text)
        self._toast.adjustSize()
        self._toast.move(self.width() - self._toast.width() - 24,
                         self.height() - self._toast.height() - 24)
        self._toast.show()
        self._toast.raise_()
        self._toast_t.start(4000)

    def _online(self, ok: bool, text: str) -> None:
        self.title.set_online(ok, text)

    def _toggle_mode(self) -> None:
        bad = not self.title.bad
        self.title.set_mode(bad)  # at once; the engine's answer confirms it
        self.bridge.call("chat.set_style", {"name": "unfiltered", "on": bad},
                         done=lambda r, e: self._styles(r, e))

    def _styles(self, r: Any, e: str | None) -> None:
        if e:
            self.toast(e)
        if isinstance(r, dict):
            self.title.set_mode(bool(r.get("unfiltered")))

    def _ready(self) -> None:
        self.bridge.call("chat.styles", done=self._styles)
        self._online(True, "Online")
        page = self.stack.currentWidget()
        if isinstance(page, Page):
            page.shown()

    def _event(self, name: str, d: Any) -> None:
        if name == "chat.style" and isinstance(d, dict) and d.get("name") == "unfiltered":
            self.title.set_mode(bool(d.get("on")))
        if name == "approval.needed" and isinstance(d, dict):
            self.toast("Needs your OK: " + str(d.get("summary", "")))

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        if self._bg is None or self._bg.size() != self.size():
            self._bg = QPixmap(self.size())
            bp = QPainter(self._bg)
            paint_backdrop(bp, self.width(), self.height())
            bp.end()
        p.drawPixmap(0, 0, self._bg)
        p.setPen(QPen(W("#C02677E8"), 1))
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

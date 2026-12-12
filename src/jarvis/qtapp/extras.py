"""First-run Setup Guide window, the System Overview desktop widget and the menu-bar icon for the
native (Mac) app: the same as the Windows app's SetupGuide, Widgets and tray."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QIcon, QMouseEvent, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QMenu,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from jarvis.qtapp import theme
from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.holo import Life, draw_reactor
from jarvis.qtapp.pages import SetupPage, button, row
from jarvis.qtapp.widgets import Panel, Stat, label, paint_frame

STEPS = ["Welcome", "AI Setup", "Agents", "Finish"]
RULES = ["Delete files", "Install software or change system settings", "Run unknown scripts",
         "Send messages or upload private files",
         "Do anything financially sensitive (trading is paper-only, J-COINS are simulated)"]


def _gb(v: Any) -> str:
    return f"{v:.0f} GB" if isinstance(v, (int, float)) else "?"


def setting(key: str, default: bool) -> bool:
    v = theme.settings().value(key, default)
    return v in (True, "true", "1", 1)


class SetupWindow(QWidget):
    """The guide shown the first time JARVIS starts (and from the menu any time)."""

    def __init__(self, bridge: EngineBridge, on_done: Any = None) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.setWindowTitle("JARVIS Setup Guide")
        self.resize(820, 640)
        self.bridge, self.on_done = bridge, on_done
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        self.stepper = label("", "panel", wrap=False)
        lay.addWidget(self.stepper)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        # 1. welcome: real checks
        w = QWidget()
        wl = QVBoxLayout(w)
        wl.addWidget(label("Welcome to JARVIS", "title"))
        wl.addWidget(label("Let's get you set up. This guide checks your computer and helps you "
                           "configure the AI, voice and permissions in a few minutes.",
                           muted=True))
        self.checks = Panel("System check")
        self.check_text = label("Checking…")
        self.checks.body.addWidget(self.check_text)
        wl.addWidget(self.checks)
        wl.addStretch(1)
        self.stack.addWidget(w)
        # 2. AI + voice (the Setup Guide page: Ollama, his brain, voice files)
        self.ai = SetupPage(bridge)
        self.stack.addWidget(self.ai)
        # 3. agents and permissions
        a = QWidget()
        al = QVBoxLayout(a)
        al.addWidget(label("Agents and permissions", "title"))
        al.addWidget(label("You are the only administrator. JARVIS and his agents always stop "
                           "and ask you before they:", muted=True))
        rules = Panel()
        for r in RULES:
            rules.body.addWidget(label("•  " + r))
        al.addWidget(rules)
        al.addWidget(label("Agents can never give themselves new permissions, and JARVIS can "
                           "never approve his own requests. Web pages and other agents can't "
                           "change these rules.", muted=True))
        al.addStretch(1)
        self.stack.addWidget(a)
        # 4. finish
        f = QWidget()
        fl = QVBoxLayout(f)
        fl.addWidget(label("You're all set", "title"))
        fl.addWidget(label("A few last choices. You can change any of them later.", muted=True))
        self.opt_dock = QCheckBox("Floating hologram dock on the desktop")
        self.opt_dock.setChecked(setting("show_dock", True))
        self.opt_overview = QCheckBox("System Overview widget on the desktop")
        self.opt_overview.setChecked(setting("overview", False))
        for cb in (self.opt_dock, self.opt_overview):
            fl.addWidget(cb)
        fl.addWidget(label("Tip: drag a desktop widget anywhere; the menu-bar icon shows or "
                           "hides them.", muted=True))
        fl.addStretch(1)
        self.stack.addWidget(f)
        self.back, self.next = button("Back"), button("Let's Begin", True)
        self.back.clicked.connect(lambda: self.go(self.stack.currentIndex() - 1))
        self.next.clicked.connect(self._next)
        lay.addLayout(row(self.back, self.next))
        bridge.ready.connect(self._scan)
        self.go(0)

    def go(self, i: int) -> None:
        i = max(0, min(len(STEPS) - 1, i))
        self.stack.setCurrentIndex(i)
        self.stepper.setText("   ›   ".join(("● " if k == i else "○ ") + s
                                             for k, s in enumerate(STEPS)))
        self.back.setVisible(i > 0)
        self.next.setText("Let's Begin" if i == 0 else "Finish" if i == len(STEPS) - 1
                          else "Next")
        if i == 1:
            self.ai.shown()
        elif i == 0:
            self._scan()

    def _next(self) -> None:
        i = self.stack.currentIndex()
        if i < len(STEPS) - 1:
            self.go(i + 1)
            return
        s = theme.settings()
        s.setValue("setup_done", True)
        s.setValue("show_dock", self.opt_dock.isChecked())
        s.setValue("overview", self.opt_overview.isChecked())
        if self.on_done is not None:
            self.on_done()
        self.close()

    def _scan(self) -> None:
        def got(r: Any, e: str | None) -> None:
            if e or not isinstance(r, dict):
                self.check_text.setText(e or "JARVIS is still starting…")
                return
            o, hw = r.get("ollama") or {}, r.get("hardware") or {}
            self.check_text.setText("\n".join([
                "✓ Engine: running on this computer.",
                ("✓ Ollama is running." if o.get("online") else
                 "✕ Ollama is not running: set it up in the next step."),
                f"Graphics: {hw.get('gpu') or 'none found'} · Memory: {_gb(hw.get('ram_gb'))}"
                f" · Free disk: {_gb(hw.get('disk_free_gb'))}",
                "✓ Every action is recorded and tamper-checked."]))

        self.bridge.call("setup.scan", done=got)

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), theme.BG)
        p.end()


class OverviewWidget(QWidget):
    """System Overview on the desktop: CPU, RAM, GPU and VRAM, always on top, drag to move."""

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle("JARVIS System Overview")
        self.resize(300, 190)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        top = QHBoxLayout()
        top.addWidget(label("SYSTEM OVERVIEW", "panel", wrap=False))
        top.addStretch(1)
        close = button("✕", tip="Hide")
        close.clicked.connect(self._hide)
        top.addWidget(close)
        lay.addLayout(top)
        grid = QHBoxLayout()
        self.stats = {k: Stat(k.upper(), "–") for k in ("cpu", "ram", "gpu", "vram")}
        for s in self.stats.values():
            grid.addWidget(s)
        lay.addLayout(grid)
        bridge.got.connect(self._event)

    def _hide(self) -> None:
        theme.settings().setValue("overview", False)
        self.hide()

    def _event(self, name: str, d: Any) -> None:
        if name == "metrics" and isinstance(d, dict):
            for k, s in self.stats.items():
                v = d.get(k)
                s.set(f"{round(v)}%" if isinstance(v, (int, float)) else "–")

    def mousePressEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_frame(p, self.rect().adjusted(4, 4, -4, -4).toRectF(), 14)
        p.end()


def tray_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    life = Life()
    life.online = True
    draw_reactor(p, 32, 32, 64, life, True)
    p.end()
    return QIcon(pm)


class Tray(QSystemTrayIcon):
    """The menu-bar icon (tray on Windows/Linux) with the same items as the Windows tray."""

    def __init__(self, bridge: EngineBridge, actions: dict[str, Any]) -> None:
        super().__init__(tray_icon())
        self.setToolTip("J.A.R.V.I.S.")
        menu = QMenu()
        quiet = {"Mute / unmute my mic": "voice.mute",
                 "Mute / unmute his voice on this computer": "voice.speaker_mute",
                 "Mute / unmute him in Discord": "discord.mute"}
        items: list[tuple[str, Any]] = [
            ("Open JARVIS", actions["open"]), ("Show the hologram dock", actions["dock"]),
            ("Call JARVIS back to this computer", lambda: bridge.call("link.recall")),
            ("System Overview widget", actions["overview"]),
            ("Chat", lambda: actions["page"]("chat")),
            ("Settings", lambda: actions["page"]("settings")),
            ("Open the web page", lambda: bridge.call("web.open")),
            ("Setup Guide", actions["setup"]), ("-", None)]
        items += [(t, lambda m=m: bridge.call(m)) for t, m in quiet.items()]
        items += [("-", None), ("Quit JARVIS", QApplication.quit)]
        for text, fn in items:
            if text == "-":
                menu.addSeparator()
                continue
            act = QAction(text, menu)
            act.triggered.connect(fn)
            menu.addAction(act)
        self._menu = menu
        self.setContextMenu(menu)


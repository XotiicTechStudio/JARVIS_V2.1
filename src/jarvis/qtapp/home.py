"""Home, laid out like the Windows app: a hero panel (his reactor, name, state, greeting, four
ring gauges and the core status), Active Agents, Recent Activity (the real audit log) and three
quick-action tiles. Every number comes from the engine; nothing is made up."""

from __future__ import annotations

import datetime as dt
from typing import Any

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from jarvis.qtapp import icons
from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.pages import Page, clear
from jarvis.qtapp.theme import CPU, DISK, GPU, RAMC, W_ACCENT, W_TEXT2, W, q
from jarvis.qtapp.widgets import GLOW_PAD, HoloView, Panel, glow, icon_label, label, paint_hud

OK, WARN, BAD = "#2EE08A", "#FFB547", "#FF5A6E"
STATES = {"idle": ("System Online", OK, 1.0), "listening": ("Listening", "accent", 2.0),
          "thinking": ("Thinking", "accent", 3.2), "speaking": ("Speaking", "accent", 2.2),
          "working": ("Working", "accent", 2.6), "delegating": ("Delegating", "accent", 2.6),
          "warning": ("Attention needed", WARN, 1.4), "error": ("Error", BAD, 0.8)}
FRIENDLY = {"app.start": "JARVIS started", "app.stop": "JARVIS shut down",
            "memory.add": "saved a memory", "memory.delete": "forgot a memory",
            "memory.update": "edited a memory", "model.set": "changed the main brain",
            "model.pull": "downloaded a model", "approval.request": "asked for approval",
            "approval.decide": "answered an approval"}
GLYPH = {"chat": "chat", "memory": "books", "model": "chip", "approval": "shield",
         "app": "power", "permission": "lock"}


class RingGauge(QWidget):
    """A port of the Windows RingGauge: caption, a glowing ring with the value inside, and the
    big percentage under it. None shows "n/a" (never a made-up number)."""

    def __init__(self, caption: str, color: QColor) -> None:
        super().__init__()
        self.caption, self.color = caption.upper(), color
        self.value: float | None = None
        self.setFixedSize(70, 92)

    def set(self, v: Any) -> None:
        self.value = float(v) if isinstance(v, (int, float)) else None
        self.update()

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        f = QFont(self.font())
        f.setPixelSize(9)
        p.setFont(f)
        p.setPen(W("#8FA8CC"))
        p.drawText(QRectF(0, 0, w, 12), Qt.AlignmentFlag.AlignHCenter, self.caption)
        cx, cy, r = w / 2, 34.0, 17.0
        box = QRectF(cx - r, cy - r, 2 * r, 2 * r)
        p.setPen(QPen(W("#552E6BC0"), 3))
        p.drawEllipse(box)
        if self.value is not None:
            sweep = max(0.5, min(99.9, self.value)) / 100 * 360
            g = QColor(self.color)
            g.setAlpha(0x50)
            p.setPen(QPen(g, 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(box, 90 * 16, int(-sweep * 16))
            p.setPen(QPen(self.color, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(box, 90 * 16, int(-sweep * 16))
            f.setPixelSize(8)
            p.setFont(f)
            p.setPen(W("#C8D8F0"))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, f"{self.value:.0f}")
        f.setPixelSize(15)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor("white"))
        text = f"{self.value:.0f}%" if self.value is not None else "n/a"
        p.drawText(QRectF(0, 56, w, 22), Qt.AlignmentFlag.AlignHCenter, text)
        p.end()


class QuickTile(QWidget):
    """A Windows quick-action tile: a HUD panel with an icon, a title and a subtitle."""

    clicked = Signal()

    def __init__(self, icon: str, title: str, sub: str) -> None:
        super().__init__()
        self.intensity = 0.75
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(64 + 2 * GLOW_PAD)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16 + GLOW_PAD, 10 + GLOW_PAD, 16 + GLOW_PAD, 10 + GLOW_PAD)
        lay.addStretch(1)
        lay.addWidget(icon_label(icon, 26))
        texts = QVBoxLayout()
        texts.setSpacing(0)
        t = QLabel(title)
        t.setStyleSheet("font-weight: 600;")
        texts.addWidget(t)
        texts.addWidget(label(sub, muted=True, wrap=False))
        lay.addSpacing(12)
        lay.addLayout(texts)
        lay.addStretch(1)

    def enterEvent(self, e: Any) -> None:  # noqa: N802
        self.intensity = 1.0
        self.update()

    def leaveEvent(self, e: Any) -> None:  # noqa: N802
        self.intensity = 0.75
        self.update()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        g = GLOW_PAD
        paint_hud(p, QRectF(self.rect()).adjusted(g, g, -g, -g), 10, self.intensity)
        p.end()


def link(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setProperty("link", True)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def greeting() -> str:
    h = dt.datetime.now().hour
    part = ("Working late" if h < 5 else "Good morning" if h < 12 else "Good afternoon"
            if h < 18 else "Good evening")
    return f"“{part}, sir."


def ago(iso: Any) -> str:
    try:
        t = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return ""
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.UTC)
    s = (dt.datetime.now(dt.UTC) - t).total_seconds()
    if s < 60:
        return "just now"
    if s < 3600:
        return f"{int(s // 60)}m ago"
    if s < 86400:
        return f"{int(s // 3600)}h ago"
    return f"{int(s // 86400)}d ago"


def describe(r: dict[str, Any]) -> str:
    action, actor = str(r.get("action", "")), str(r.get("actor", ""))
    who = ("You" if actor.startswith("user") else actor[6:].upper() if actor.startswith("agent:")
           else "JARVIS")
    friendly = FRIENDLY.get(action)
    if friendly and action.startswith("app."):
        return friendly
    if friendly:
        return f"{who} {friendly}"
    what = " ".join(reversed(action.replace("_", " ").split(".")))
    outcome = r.get("outcome")
    return f"{who}: {what}" + ("" if outcome in (None, "ok", "info") else f" ({outcome})")


class HomePage(Page):
    title = ""

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        grid = QGridLayout()
        grid.setSpacing(2)
        grid.setColumnStretch(0, 100)
        grid.setColumnStretch(1, 125)

        # hero
        hero = Panel(padding=(22, 16, 22, 16))
        h = QHBoxLayout()
        h.setSpacing(0)
        self.core = HoloView("reactor")
        self.core.setFixedSize(215, 215)
        self.core.clicked.connect(lambda: self.bridge.call("voice.listen"))
        glow(self.core, 22, 140)
        h.addWidget(self.core)
        mid = QVBoxLayout()
        mid.setContentsMargins(26, 6, 0, 0)
        mid.setSpacing(0)
        mid.addStretch(1)
        name = label("J.A.R.V.I.S.", "title", wrap=False)
        name.setStyleSheet("font-size: 40px;")
        mid.addWidget(name)
        self.state = QLabel("System Online")
        self.state.setStyleSheet("font-size: 22px; color: white;")
        glow(self.state, 10, 115)
        mid.addSpacing(2)
        mid.addWidget(self.state)
        self.quote = label(greeting() + " Everything is running smoothly.”")
        self.quote.setStyleSheet(f"font-size: 14px; color: {W_TEXT2.name()};")
        self.quote.setMaximumWidth(460)
        mid.addSpacing(12)
        mid.addWidget(self.quote)
        rings = QHBoxLayout()
        rings.setSpacing(10)
        self.rings = {k: RingGauge(k, c) for k, c in
                      (("cpu", CPU), ("gpu", GPU), ("ram", RAMC), ("vram", DISK))}
        for r in self.rings.values():
            rings.addWidget(r)
        rings.addStretch(1)
        mid.addSpacing(16)
        mid.addLayout(rings)
        mid.addStretch(1)
        h.addLayout(mid, 1)
        core = QVBoxLayout()
        core.setContentsMargins(10, 0, 6, 0)
        core.setSpacing(0)
        core.addStretch(1)
        cap = label("CORE STATUS", wrap=False)
        cap.setStyleSheet(f"font-size: 11.5px; font-weight: 600; color: {W_ACCENT.name()};")
        core.addWidget(cap)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {q('#552E8BFF')};")
        core.addSpacing(6)
        core.addWidget(line)
        core.addSpacing(8)
        self.core_rows: dict[str, QLabel] = {}
        for key, text in (("brain", "AI brain"), ("mem", "Memory"), ("appr", "Approvals"),
                          ("audit", "Audit chain"), ("gpu", "GPU"), ("up", "Uptime")):
            row = QHBoxLayout()
            row.addWidget(label(text, muted=True, wrap=False))
            row.addStretch(1)
            val = label("…", wrap=False)
            val.setAlignment(Qt.AlignmentFlag.AlignRight)
            row.addWidget(val)
            core.addLayout(row)
            core.addSpacing(6)
            self.core_rows[key] = val
        core.addStretch(1)
        side = QWidget()
        side.setFixedWidth(246)
        side.setLayout(core)
        h.addWidget(side)
        hero.body.addLayout(h)
        grid.addWidget(hero, 0, 0, 1, 2)

        # active agents
        self.agents_title = label("Active Agents (1)", "panel", wrap=False)
        agents = Panel()
        head = QHBoxLayout()
        head.addWidget(self.agents_title)
        head.addStretch(1)
        va = link("View All →")
        va.clicked.connect(lambda: self._open("agents"))
        head.addWidget(va)
        agents.body.addLayout(head)
        agents.body.addSpacing(14)
        jr = QHBoxLayout()
        self.dot = QLabel()
        self.dot.setFixedSize(10, 10)
        jr.addWidget(self.dot)
        jn = QLabel("JARVIS")
        jn.setStyleSheet("font-weight: 600;")
        jr.addSpacing(10)
        jr.addWidget(jn)
        jr.addStretch(1)
        self.jstate = QLabel("Online")
        jr.addWidget(self.jstate)
        agents.body.addLayout(jr)
        self.jreason = label("", wrap=True)
        self.jreason.setProperty("faint", True)
        self.jreason.setContentsMargins(20, 4, 0, 0)
        agents.body.addWidget(self.jreason)
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background: {q('#332E6BC0')};")
        agents.body.addSpacing(16)
        agents.body.addWidget(sep)
        agents.body.addSpacing(12)
        note = label("Your agent team (research, coding, trading and more) arrives with Agent HQ "
                     "in M6. Each agent will show its live status here.")
        note.setProperty("faint", True)
        agents.body.addWidget(note)
        agents.body.addStretch(1)
        grid.addWidget(agents, 1, 0)

        # recent activity
        act = Panel()
        head = QHBoxLayout()
        head.addWidget(label("Recent Activity", "panel", wrap=False))
        head.addStretch(1)
        vb = link("View All →")
        vb.clicked.connect(lambda: self._open("activity"))
        head.addWidget(vb)
        act.body.addLayout(head)
        act.body.addSpacing(10)
        self.activity = QVBoxLayout()
        self.activity.setSpacing(0)
        holder = QWidget()
        holder.setLayout(self.activity)
        self.activity.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(holder)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        act.body.addWidget(scroll, 1)
        grid.addWidget(act, 1, 1)

        # quick actions
        quick = QHBoxLayout()
        quick.setSpacing(2)
        for icon, title, sub, key in (("chat", "Open Chat", "Talk to JARVIS", "chat"),
                                      ("people", "Agent HQ", "Manage agents", "agents"),
                                      ("gear", "Settings", "Customize", "settings")):
            t = QuickTile(icon, title, sub)
            t.clicked.connect(lambda k=key: self._open(k))
            quick.addWidget(t)
        grid.addLayout(quick, 2, 0, 1, 2)
        grid.setRowStretch(1, 1)
        self.content.addLayout(grid, 1)
        self._apply_presence("idle", "")
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._load_activity)
        self._timer.start(10_000)

    def _open(self, key: str) -> None:
        w = self.window()
        if hasattr(w, "show_page"):
            w.show_page(key)

    # --- data -----------------------------------------------------------------------------
    def shown(self) -> None:
        self.bridge.call("status", done=self._status)
        self.bridge.call("metrics", done=lambda r, e: self._metrics(r))
        self._load_activity()

    def _status(self, st: Any, e: str | None) -> None:
        if e or not isinstance(st, dict):
            self.quote.setText("The engine is not answering: " + str(e or ""))
            return
        pres = st.get("presence") or {}
        self._apply_presence(str(pres.get("state") or "idle"), str(pres.get("reason") or ""))
        rows = self.core_rows
        rows["brain"].setText(str(st.get("brain") or "none"))
        rows["mem"].setText(f"{st.get('memories', 0)} notes")
        n = st.get("approvals", 0)
        rows["appr"].setText("none waiting" if not n else f"{n} waiting")
        ok = st.get("audit_ok") is True
        rows["audit"].setText("verified" if ok else "CHECK FAILED")
        rows["audit"].setStyleSheet(f"color: {OK if ok else BAD};")
        model = st.get("model") or {}
        self.quote.setText(greeting() + (" Everything is running smoothly.”" if model.get("ready")
                                         else f" The AI brain is not ready: {model.get('error')}”"))

    def _metrics(self, m: Any) -> None:
        if not isinstance(m, dict):
            return
        for k, ring in self.rings.items():
            ring.set(m.get(k))
        gpu = str(m.get("gpu_name") or "")
        self.core_rows["gpu"].setText(gpu.replace("NVIDIA GeForce ", "") or "not found")
        up = m.get("uptime")
        if isinstance(up, (int, float)):
            d, rest = divmod(int(up), 86400)
            hh, mm = rest // 3600, rest % 3600 // 60
            self.core_rows["up"].setText(f"{d}d {hh}h" if d else f"{hh}h {mm}m")

    def _load_activity(self) -> None:
        if self.isVisible():
            self.bridge.call("activity.recent", {"limit": 30}, done=self._activity)

    def _activity(self, rows: Any, e: str | None) -> None:
        if e or not isinstance(rows, list):
            return
        clear(self.activity)
        for r in rows:
            if not isinstance(r, dict):
                continue
            line = QHBoxLayout()
            line.setContentsMargins(0, 4, 8, 4)
            badge = QLabel()
            badge.setFixedSize(26, 26)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setStyleSheet(f"background: {q('#551F78F0')}; border-radius: 6px;")
            g = GLYPH.get(str(r.get("action", "")).split(".")[0], "history")
            badge.setPixmap(icons.pixmap(g, "#ffffff", 13))
            line.addWidget(badge)
            text = label(describe(r), wrap=False)
            if r.get("outcome") in ("denied", "error"):
                text.setStyleSheet(f"color: {WARN};")
            line.addSpacing(12)
            line.addWidget(text, 1)
            line.addWidget(label(ago(r.get("ts")), muted=True, wrap=False))
            self.activity.addLayout(line)
        self.activity.addStretch(1)

    def _apply_presence(self, state: str, reason: str) -> None:
        text, color, speed = STATES.get(state, STATES["idle"])
        col = W_ACCENT.name() if color == "accent" else color
        self.state.setText(text)
        self.jstate.setText("Online" if state == "idle" else text)
        self.jstate.setStyleSheet(f"color: {col};")
        self.dot.setStyleSheet(f"background: {col}; border-radius: 5px;")
        self.jreason.setText(reason or "nothing running")
        self.core.life.set_state({"thinking": "thinking", "speaking": "speaking",
                                  "listening": "listening"}.get(state, "idle"))
        _ = speed

    def on_event(self, name: str, d: Any) -> None:
        if name == "metrics":
            self._metrics(d)
        elif name == "presence" and isinstance(d, dict):
            self._apply_presence(str(d.get("state") or "idle"), str(d.get("reason") or ""))
        elif name == "notification":
            self._load_activity()
        elif name == "voice.level" and isinstance(d, dict):
            self.core.life.voice(d.get("env") or [], d.get("step") or 0.05)


"""Home: a hero card (presence, greeting, live gauges), the AI brain, the workforce, recent
activity and quick actions. Everything shown is real; features that are not built yet say so."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import TYPE_CHECKING

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from jarvis.core.events import AuditRecorded
from jarvis.models.router import ModelStatusChanged
from jarvis.system.metrics import Snapshot, human_bytes
from jarvis.system.monitor import MetricsUpdated
from jarvis.ui import icons, theme
from jarvis.ui.presence_bridge import PresenceBridge
from jarvis.ui.timefmt import time_of
from jarvis.ui.widgets.glass import GlassPanel
from jarvis.ui.widgets.presence_view import PresenceView
from jarvis.ui.widgets.ring import RingGauge

if TYPE_CHECKING:
    from jarvis.services import Services

STATE_TEXT = {
    "idle": "Standing by", "listening": "Listening", "thinking": "Thinking",
    "speaking": "Speaking", "working": "Working", "delegating": "Delegating",
    "warning": "Attention needed", "error": "Error",
}
QUICK = (
    ("chat", "Open chat", "Talk to JARVIS"),
    ("memory", "Memory", "What he remembers"),
    ("approvals", "Approvals", "Waiting for you"),
    ("system", "System", "Live hardware"),
    ("settings", "Models", "Brains and setup"),
)
BAD_OUTCOMES = ("denied", "rejected", "error")


def greeting(now: datetime | None = None) -> str:
    h = (now or datetime.now()).hour
    part = "morning" if 5 <= h < 12 else "afternoon" if 12 <= h < 18 else "evening"
    return f"Good {part}."


class QuickAction(QPushButton):
    def __init__(self, key: str, title: str, sub: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("quick")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIcon(icons.icon(key, theme.ACCENT))
        self.setIconSize(QSize(22, 22))
        self.setText(f"  {title}\n  {sub}")
        self.setMinimumHeight(58)


class HomePage(QWidget):
    navigate = Signal(str)

    def __init__(self, services: Services | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.services = services
        self.bridge = PresenceBridge(
            services.presence if services else None, services.bus if services else None, self
        )
        grid = QGridLayout(self)
        grid.setContentsMargins(24, 20, 24, 20)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(16)
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 2)
        grid.setRowStretch(1, 1)

        grid.addWidget(self._hero(), 0, 0)
        grid.addWidget(self._brain_panel(), 0, 1)
        grid.addWidget(self._activity_panel(), 1, 0)
        grid.addWidget(self._workforce_panel(), 1, 1)
        grid.addLayout(self._quick_row(), 2, 0, 1, 2)

        self.bridge.stateChanged.connect(self._refresh_state)
        self._refresh_state()
        if services is not None:
            services.bus.subscribe(AuditRecorded, self._on_audit)
            services.bus.subscribe(MetricsUpdated, self._on_metrics)
            services.bus.subscribe(ModelStatusChanged, self._on_model)
            if services.monitor.latest is not None:
                self.apply_metrics(services.monitor.latest)
            self._schedule(self.reload_activity())

    # --- layout ---------------------------------------------------------------------
    def _hero(self) -> GlassPanel:
        panel = GlassPanel("", self)
        row = QHBoxLayout()
        row.setSpacing(24)
        left = QVBoxLayout()
        self.presence = PresenceView(self.bridge, panel)
        self.presence.setFixedSize(250, 250)
        left.addWidget(self.presence, 0, Qt.AlignmentFlag.AlignHCenter)
        toggle = QHBoxLayout()
        toggle.setSpacing(0)
        toggle.addStretch(1)
        self.mode_group = QButtonGroup(self)
        self.mode_buttons: dict[str, QPushButton] = {}
        for mode, label in (("reactor", "Reactor"), ("hologram", "Hologram")):
            b = QPushButton(label, panel)
            b.setObjectName("segment")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, m=mode: self.set_mode(m))
            self.mode_group.addButton(b)
            self.mode_buttons[mode] = b
            toggle.addWidget(b)
        toggle.addStretch(1)
        left.addLayout(toggle)
        row.addLayout(left)

        right = QVBoxLayout()
        right.setSpacing(6)
        right.addStretch(1)
        name = QLabel("J.A.R.V.I.S.", panel)
        name.setObjectName("heroTitle")
        self.state_label = QLabel(panel)
        self.state_label.setObjectName("heroState")
        self.greeting_label = QLabel(greeting(), panel)
        self.greeting_label.setObjectName("heroQuote")
        self.reason_label = QLabel(panel)
        self.reason_label.setObjectName("muted")
        self.reason_label.setWordWrap(True)
        for w in (name, self.state_label, self.greeting_label, self.reason_label):
            right.addWidget(w)
        right.addSpacing(14)
        rings = QHBoxLayout()
        rings.setSpacing(4)
        self.meters = {
            "cpu": RingGauge("CPU", panel), "gpu": RingGauge("GPU", panel),
            "ram": RingGauge("RAM", panel, warn=85, bad=95),
            "vram": RingGauge("VRAM", panel, warn=85, bad=95),
        }
        for m in self.meters.values():
            rings.addWidget(m)
        rings.addStretch(1)
        right.addLayout(rings)
        right.addStretch(1)
        row.addLayout(right, 1)
        panel.body.addLayout(row)
        self.mode_buttons["reactor"].setChecked(True)
        return panel

    def _brain_panel(self) -> GlassPanel:
        panel = GlassPanel("AI brain", self)
        self.rows: dict[str, QLabel] = {}
        for key, label in (("model", "Main brain"), ("fun", "Fun brain"),
                           ("link", "Ollama"), ("ctx", "Context")):
            line = QHBoxLayout()
            k = QLabel(label, panel)
            k.setObjectName("muted")
            v = QLabel("-", panel)
            v.setAlignment(Qt.AlignmentFlag.AlignRight)
            self.rows[key] = v
            line.addWidget(k)
            line.addWidget(v, 1)
            panel.body.addLayout(line)
            sep = QFrame(panel)
            sep.setObjectName("hairline")
            sep.setFixedHeight(1)
            panel.body.addWidget(sep)
        panel.body.addStretch(1)
        manage = QPushButton("Manage models", panel)
        manage.clicked.connect(lambda: self.navigate.emit("settings"))
        panel.body.addWidget(manage, 0, Qt.AlignmentFlag.AlignRight)
        self.refresh_model()
        return panel

    def _workforce_panel(self) -> GlassPanel:
        panel = GlassPanel("Workforce", self)
        self.work: dict[str, QLabel] = {}
        for key, label, value in (
                ("approvals", "Approvals", "-"),
                ("agents", "Agents", "arrive with Agent HQ (M6)"),
                ("bots", "Bots", "arrive with Bot Lab (M7)"),
                ("trading", "Stock Lab", "paper trading (M8)")):
            line = QHBoxLayout()
            ic = QLabel(panel)
            ic.setPixmap(icons.pixmap(key if key != "trading" else "stocks", theme.TEXT_2, 18))
            k = QLabel(label, panel)
            v = QLabel(value, panel)
            v.setObjectName("muted")
            v.setAlignment(Qt.AlignmentFlag.AlignRight)
            self.work[key] = v
            line.addWidget(ic)
            line.addSpacing(6)
            line.addWidget(k)
            line.addWidget(v, 1)
            panel.body.addLayout(line)
        panel.body.addStretch(1)
        return panel

    def _activity_panel(self) -> GlassPanel:
        panel = GlassPanel("Recent activity", self)
        all_btn = QPushButton("View all", panel)
        all_btn.setObjectName("link")
        all_btn.clicked.connect(lambda: self.navigate.emit("activity"))
        panel.header.addWidget(all_btn)
        self.activity = QListWidget(panel)
        self.activity.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.activity.setObjectName("activityList")
        panel.body.addWidget(self.activity, 1)
        return panel

    def _quick_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        self.quick: dict[str, QuickAction] = {}
        for key, title, sub in QUICK:
            b = QuickAction(key, title, sub, self)
            b.clicked.connect(lambda _=False, k=key: self.navigate.emit(k))
            self.quick[key] = b
            row.addWidget(b, 1)
        return row

    # --- behaviour ------------------------------------------------------------------
    def set_mode(self, mode: str) -> None:
        self.presence.set_mode(mode)
        self.mode_buttons[mode].setChecked(True)

    def _refresh_state(self) -> None:
        state = str(self.bridge.state)
        self.state_label.setText(STATE_TEXT.get(state, state.capitalize()))
        reason = str(self.bridge.reason)
        self.reason_label.setText(
            "Everything is running normally." if reason in ("", "nothing running") else
            reason[:1].upper() + reason[1:])
        self.greeting_label.setText(greeting())

    def _schedule(self, coro: object) -> None:
        try:
            asyncio.get_running_loop().create_task(coro)  # type: ignore[arg-type]
        except RuntimeError:  # no loop (tests without qasync): run nothing
            coro.close()  # type: ignore[attr-defined]

    def refresh_model(self) -> None:
        if self.services is None:
            self.rows["link"].setText("offline")
            return
        router = self.services.models
        st = router.status
        self.rows["model"].setText(st.model)
        self.rows["fun"].setText(router.fun_model or "same as main")
        self.rows["link"].setText(
            f"online · {st.version}" if st.ready else (st.error or "offline"))
        self.rows["ctx"].setText(f"{self.services.settings.num_ctx:,} tokens")

    async def _on_model(self, _e: object) -> None:
        self.refresh_model()

    async def _on_metrics(self, event: MetricsUpdated) -> None:
        self.apply_metrics(event.snapshot)

    def apply_metrics(self, s: Snapshot) -> None:
        self.meters["cpu"].set_value(s.cpu_percent)
        self.meters["ram"].set_value(
            s.ram_percent, f"{human_bytes(s.ram_used)} / {human_bytes(s.ram_total)}")
        g = s.gpus[0] if s.gpus else None
        if g is None:
            self.meters["gpu"].set_value(None)
            self.meters["vram"].set_value(None)
            return
        temp = f" · {g.temp_c:.0f} °C" if g.temp_c is not None else ""
        load = None if g.util_percent is None else f"{g.util_percent:.0f}%{temp}"
        self.meters["gpu"].set_value(g.util_percent, load)
        if g.mem_used is not None and g.mem_total:
            self.meters["vram"].set_value(
                100 * g.mem_used / g.mem_total,
                f"{human_bytes(g.mem_used)} / {human_bytes(g.mem_total)}")
        else:
            self.meters["vram"].set_value(None)

    async def _on_audit(self, _event: AuditRecorded) -> None:
        await self.reload_activity()

    async def reload_activity(self) -> None:
        if self.services is None:
            return
        entries = await self.services.audit.recent(30)
        pending = len(await self.services.approvals.pending())
        self.work["approvals"].setText(f"{pending} waiting" if pending else "none waiting")
        self.activity.clear()
        for e in entries:
            item = QListWidgetItem(f"{e.action}  ·  {e.outcome}\n{e.actor}   {time_of(e.ts)}")
            item.setIcon(icons.icon("activity", theme.DANGER if e.outcome in BAD_OUTCOMES
                                    else theme.TEXT_2))
            self.activity.addItem(item)

"""Home: presence view in the centre, JARVIS status and real recent activity around it."""

from __future__ import annotations

import asyncio
from datetime import UTC
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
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
from jarvis.ui.presence_bridge import PresenceBridge
from jarvis.ui.widgets.glass import GlassPanel
from jarvis.ui.widgets.meter import Meter
from jarvis.ui.widgets.presence_view import PresenceView

if TYPE_CHECKING:
    from jarvis.services import Services

STATE_TEXT = {
    "idle": "STANDING BY", "listening": "LISTENING", "thinking": "THINKING",
    "speaking": "SPEAKING", "working": "WORKING", "delegating": "DELEGATING",
    "warning": "ATTENTION NEEDED", "error": "ERROR",
}


class HomePage(QWidget):
    def __init__(self, services: Services | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.services = services
        self.bridge = PresenceBridge(
            services.presence if services else None, services.bus if services else None, self
        )
        grid = QGridLayout(self)
        grid.setContentsMargins(24, 20, 24, 20)
        grid.setHorizontalSpacing(18)
        grid.setColumnStretch(1, 1)

        grid.addWidget(self._status_panel(), 0, 0)
        grid.addLayout(self._centre(), 0, 1)
        grid.addWidget(self._activity_panel(), 0, 2)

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
    def _centre(self) -> QVBoxLayout:
        col = QVBoxLayout()
        toggle = QHBoxLayout()
        toggle.addStretch(1)
        self.mode_group = QButtonGroup(self)
        self.mode_buttons: dict[str, QPushButton] = {}
        for mode, label in (("reactor", "REACTOR"), ("hologram", "HOLOGRAM")):
            b = QPushButton(label, self)
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, m=mode: self.set_mode(m))
            self.mode_group.addButton(b)
            self.mode_buttons[mode] = b
            toggle.addWidget(b)
        toggle.addStretch(1)
        col.addLayout(toggle)

        self.presence = PresenceView(self.bridge, self)
        self.presence.setMinimumSize(460, 460)
        col.addWidget(self.presence, 1)
        self.state_label = QLabel(self)
        self.state_label.setObjectName("pageTitle")
        self.state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.reason_label = QLabel(self)
        self.reason_label.setObjectName("muted")
        self.reason_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(self.state_label)
        col.addWidget(self.reason_label)
        self.mode_buttons["reactor"].setChecked(True)
        return col

    def _status_panel(self) -> GlassPanel:
        panel = GlassPanel("JARVIS", self)
        panel.setFixedWidth(300)
        s = self.services
        self.rows: dict[str, QLabel] = {}
        rows = [
            ("MODEL", s.models.model if s else "-"),
            ("MODEL LINK", ""),
            ("AGENTS", "none yet (M6)"),
            ("BOTS", "none yet (M7)"),
        ]
        for name, value in rows:
            line = QHBoxLayout()
            k = QLabel(name, panel)
            k.setObjectName("muted")
            v = QLabel(value, panel)
            v.setAlignment(Qt.AlignmentFlag.AlignRight)
            self.rows[name] = v
            line.addWidget(k)
            line.addWidget(v, 1)
            panel.body.addLayout(line)
        self.refresh_model()
        panel.body.addSpacing(10)
        sys_title = QLabel("SYSTEM", panel)
        sys_title.setObjectName("panelTitle")
        panel.body.addWidget(sys_title)
        self.meters = {
            "cpu": Meter("CPU", panel), "ram": Meter("Memory", panel, warn=85, bad=95),
            "gpu": Meter("GPU", panel), "vram": Meter("VRAM", panel, warn=85, bad=95),
        }
        for m in self.meters.values():
            panel.body.addWidget(m)
        panel.body.addStretch(1)
        return panel

    def _activity_panel(self) -> GlassPanel:
        panel = GlassPanel("Recent activity", self)
        panel.setFixedWidth(340)
        self.activity = QListWidget(panel)
        self.activity.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        panel.body.addWidget(self.activity, 1)
        return panel

    # --- behaviour ------------------------------------------------------------------
    def set_mode(self, mode: str) -> None:
        self.presence.set_mode(mode)
        self.mode_buttons[mode].setChecked(True)

    def _refresh_state(self) -> None:
        state = str(self.bridge.state)
        self.state_label.setText(STATE_TEXT.get(state, state.upper()))
        self.reason_label.setText(str(self.bridge.reason))

    def _schedule(self, coro: object) -> None:
        try:
            asyncio.get_running_loop().create_task(coro)  # type: ignore[arg-type]
        except RuntimeError:  # no loop (tests without qasync): run nothing
            coro.close()  # type: ignore[attr-defined]

    def refresh_model(self) -> None:
        if self.services is None:
            self.rows["MODEL LINK"].setText("offline")
            return
        st = self.services.models.status
        self.rows["MODEL"].setText(st.model)
        self.rows["MODEL LINK"].setText(
            f"online · Ollama {st.version}" if st.ready else (st.error or "offline"))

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
        self.activity.clear()
        for e in entries:
            when = e.ts.replace(tzinfo=UTC).astimezone().strftime("%H:%M:%S")
            item = QListWidgetItem(f"{when}  {e.action}  · {e.outcome}\n{e.actor}")
            if e.outcome in ("denied", "rejected", "error"):
                item.setForeground(Qt.GlobalColor.red)
            self.activity.addItem(item)

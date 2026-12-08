"""System Monitor: live, real readings of CPU, memory, GPU, disks, network and top processes."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from jarvis.system.metrics import Snapshot, human_bytes, human_duration
from jarvis.system.monitor import MetricsUpdated
from jarvis.ui import theme
from jarvis.ui.widgets.glass import GlassPanel
from jarvis.ui.widgets.meter import UNAVAILABLE, Meter

if TYPE_CHECKING:
    from jarvis.services import Services

CURVES = (("CPU", theme.ACCENT), ("RAM", theme.OK), ("GPU", theme.WARN))


def rate(bps: float | None) -> str:
    return UNAVAILABLE if bps is None else f"{human_bytes(bps)}/s"


def temp(c: float | None) -> str:
    return UNAVAILABLE if c is None else f"{c:.0f} °C"


class SystemPage(QWidget):
    def __init__(self, services: Services | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.services = services
        grid = QGridLayout(self)
        grid.setContentsMargins(24, 20, 24, 20)
        grid.setSpacing(16)
        grid.addWidget(self._cpu_panel(), 0, 0)
        grid.addWidget(self._gpu_panel(), 0, 1)
        grid.addWidget(self._chart_panel(), 1, 0, 1, 2)
        grid.addWidget(self._disk_panel(), 2, 0)
        grid.addWidget(self._proc_panel(), 2, 1)
        grid.setRowStretch(1, 1)
        grid.setRowStretch(2, 1)
        if services is not None:
            services.bus.subscribe(MetricsUpdated, self._on_metrics)
            for snap in services.monitor.history:
                self._history_add(snap)
            if services.monitor.latest is not None:
                self.apply(services.monitor.latest, add_history=False)

    # --- panels ---------------------------------------------------------------------
    def _cpu_panel(self) -> GlassPanel:
        p = GlassPanel("Processor & memory", self)
        self.cpu = Meter("CPU load", p)
        self.ram = Meter("Memory", p, warn=85, bad=95)
        self.cpu_info = QLabel(UNAVAILABLE, p)
        self.cpu_info.setObjectName("muted")
        self.net_info = QLabel(UNAVAILABLE, p)
        self.net_info.setObjectName("muted")
        for w in (self.cpu, self.cpu_info, self.ram, self.net_info):
            p.body.addWidget(w)
        p.body.addStretch(1)
        return p

    def _gpu_panel(self) -> GlassPanel:
        p = GlassPanel("Graphics", self)
        self.gpu_name = QLabel(UNAVAILABLE, p)
        self.gpu_util = Meter("GPU load", p)
        self.vram = Meter("VRAM", p, warn=85, bad=95)
        self.gpu_info = QLabel(UNAVAILABLE, p)
        self.gpu_info.setObjectName("muted")
        for w in (self.gpu_name, self.gpu_util, self.vram, self.gpu_info):
            p.body.addWidget(w)
        p.body.addStretch(1)
        return p

    def _chart_panel(self) -> GlassPanel:
        p = GlassPanel("Load history", self)
        legend = QHBoxLayout()
        for name, color in CURVES:
            lab = QLabel(f"■ {name}", p)
            lab.setStyleSheet(f"color: {color};")
            legend.addWidget(lab)
        legend.addStretch(1)
        p.header.addLayout(legend)
        self.chart = pg.PlotWidget(p)
        self.chart.setBackground(None)
        self.chart.setStyleSheet("background: transparent; border: none;")
        self.chart.setYRange(0, 100, padding=0)
        self.chart.setMouseEnabled(x=False, y=False)
        self.chart.hideButtons()
        self.chart.showGrid(x=False, y=True, alpha=0.12)
        self.chart.getAxis("bottom").setStyle(showValues=False)
        for ax in ("left", "bottom"):
            self.chart.getAxis(ax).setPen(pg.mkPen(theme.MUTED))
            self.chart.getAxis(ax).setTextPen(pg.mkPen(theme.MUTED))
        self.curves = {name: self.chart.plot(pen=pg.mkPen(color, width=2))
                       for name, color in CURVES}
        self.series: dict[str, list[float]] = {name: [] for name, _ in CURVES}
        self.chart.setMinimumHeight(160)
        p.body.addWidget(self.chart, 1)
        return p

    def _disk_panel(self) -> GlassPanel:
        p = GlassPanel("Drives", self)
        self.disk_box = p.body
        p.body.addStretch(1)
        self.disk_meters: dict[str, Meter] = {}
        self.disk_panel = p
        return p

    def _proc_panel(self) -> GlassPanel:
        p = GlassPanel("Top processes", self)
        self.procs = QTableWidget(0, 3, p)
        self.procs.setHorizontalHeaderLabels(["PROCESS", "CPU", "MEMORY"])
        self.procs.verticalHeader().setVisible(False)
        self.procs.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.procs.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.procs.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.procs.horizontalHeader().setStretchLastSection(True)
        self.procs.setColumnWidth(0, 220)
        self.procs.setColumnWidth(1, 70)
        p.body.addWidget(self.procs, 1)
        return p

    # --- updates --------------------------------------------------------------------
    async def _on_metrics(self, event: MetricsUpdated) -> None:
        self.apply(event.snapshot)

    def _history_add(self, s: Snapshot) -> None:
        maxlen = self.services.monitor.history.maxlen if self.services else 90
        gpu = s.gpus[0].util_percent if s.gpus else None
        for name, value in (("CPU", s.cpu_percent), ("RAM", s.ram_percent), ("GPU", gpu)):
            series = self.series[name]
            series.append(float("nan") if value is None else value)
            del series[: max(0, len(series) - (maxlen or 90))]
            self.curves[name].setData(series, connect="finite")

    def apply(self, s: Snapshot, add_history: bool = True) -> None:
        if add_history:
            self._history_add(s)
        self.cpu.set_value(s.cpu_percent)
        freq = f"{s.cpu_freq_mhz / 1000:.2f} GHz" if s.cpu_freq_mhz else "clock unavailable"
        self.cpu_info.setText(
            f"{len(s.cpu_per_core)} threads · {freq} · temperature {temp(s.cpu_temp_c)}"
        )
        self.ram.set_value(s.ram_percent,
                           f"{human_bytes(s.ram_used)} / {human_bytes(s.ram_total)}")
        self.net_info.setText(
            f"Network ↑ {rate(s.net_up_bps)}  ↓ {rate(s.net_down_bps)} · "
            f"uptime {human_duration(s.uptime_s)}"
        )
        self._apply_gpu(s)
        self._apply_disks(s)
        self._apply_procs(s)

    def _apply_gpu(self, s: Snapshot) -> None:
        if not s.gpus:
            self.gpu_name.setText(s.gpu_note or "No NVIDIA GPU found")
            self.gpu_util.set_value(None)
            self.vram.set_value(None)
            self.gpu_info.setText("")
            return
        g = s.gpus[0]
        extra = f"  (+{len(s.gpus) - 1} more)" if len(s.gpus) > 1 else ""
        self.gpu_name.setText(g.name + extra)
        self.gpu_util.set_value(g.util_percent)
        if g.mem_used is not None and g.mem_total:
            self.vram.set_value(100 * g.mem_used / g.mem_total,
                                f"{human_bytes(g.mem_used)} / {human_bytes(g.mem_total)}")
        else:
            self.vram.set_value(None)
        power = UNAVAILABLE if g.power_w is None else f"{g.power_w:.0f} W"
        self.gpu_info.setText(f"temperature {temp(g.temp_c)} · power {power}")

    def _apply_disks(self, s: Snapshot) -> None:
        for d in s.disks:
            m = self.disk_meters.get(d.mount)
            if m is None:
                m = Meter(d.mount, self.disk_panel, warn=85, bad=95)
                self.disk_box.insertWidget(self.disk_box.count() - 1, m)
                self.disk_meters[d.mount] = m
            m.set_value(d.percent, f"{human_bytes(d.total - d.used)} free of "
                                   f"{human_bytes(d.total)}")

    def _apply_procs(self, s: Snapshot) -> None:
        self.procs.setRowCount(len(s.top_procs))
        for row, p in enumerate(s.top_procs):
            for col, text in enumerate((p.name, f"{p.cpu_percent:.1f}%",
                                        human_bytes(p.mem_bytes))):
                item = QTableWidgetItem(text)
                if col:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight
                                          | Qt.AlignmentFlag.AlignVCenter)
                self.procs.setItem(row, col, item)

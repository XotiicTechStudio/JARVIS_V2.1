"""Model setup: Ollama install/run status, a scan of this PC, and model recommendations
(best first, smaller ones below) with a download button that always asks first."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from jarvis.core.actors import USER
from jarvis.models.advisor import (
    Fit,
    Hardware,
    Rated,
    best_pick,
    find_ollama,
    recommend,
    scan_hardware,
)
from jarvis.models.launcher import start_ollama
from jarvis.models.ollama import OllamaError
from jarvis.system.metrics import human_bytes
from jarvis.ui import theme
from jarvis.ui.asyncutil import schedule

if TYPE_CHECKING:
    from jarvis.services import Services

DOWNLOAD_PAGE = "https://ollama.com/download/windows"
FIT_COLOR = {Fit.GPU: theme.OK, Fit.SPLIT: theme.WARN, Fit.TOO_BIG: theme.MUTED,
             Fit.NO_DISK: theme.DANGER}
COLUMNS = ("MODEL", "SMARTS", "SIZE", "TYPE", "ON YOUR PC", "")


class ModelSetup(QWidget):
    def __init__(self, services: Services | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.services = services
        self.rated: list[Rated] = []
        self.hw: Hardware | None = None
        self._pull: asyncio.Task[None] | None = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)

        self.ollama_line = QLabel("checking Ollama…", self)
        self.ollama_line.setWordWrap(True)
        self.get_btn = QPushButton("GET OLLAMA", self)
        self.get_btn.setToolTip(DOWNLOAD_PAGE)
        self.get_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DOWNLOAD_PAGE)))
        self.start_btn = QPushButton("START OLLAMA", self)
        self.start_btn.clicked.connect(lambda: schedule(self.start()))
        self.scan_btn = QPushButton("SCAN AGAIN", self)
        self.scan_btn.clicked.connect(lambda: schedule(self.scan()))
        top = QHBoxLayout()
        top.addWidget(self.ollama_line, 1)
        for b in (self.get_btn, self.start_btn, self.scan_btn):
            top.addWidget(b)
        col.addLayout(top)

        self.pc_line = QLabel("", self)
        self.pc_line.setObjectName("muted")
        self.pc_line.setWordWrap(True)
        col.addWidget(self.pc_line)
        self.disk_warn = QLabel("", self)
        self.disk_warn.setWordWrap(True)
        self.disk_warn.setStyleSheet(f"color: {theme.WARN};")
        col.addWidget(self.disk_warn)
        self.best = QLabel("", self)
        self.best.setObjectName("panelTitle")
        self.best.setWordWrap(True)
        col.addWidget(self.best)

        self.table = QTableWidget(0, len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        head.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        smarts_head = self.table.horizontalHeaderItem(1)
        if smarts_head is not None:
            smarts_head.setToolTip(
                "Rough 0-100 estimate from model generation and size, not a benchmark.")
        self.table.itemSelectionChanged.connect(self._sel_changed)
        col.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.progress = QProgressBar(self)
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress_text = QLabel("", self)
        self.progress_text.setObjectName("muted")
        self.download_btn = QPushButton("DOWNLOAD SELECTED", self)
        self.download_btn.clicked.connect(self._confirm_download)
        self.cancel_btn = QPushButton("CANCEL", self)
        self.cancel_btn.setObjectName("danger")
        self.cancel_btn.clicked.connect(self.cancel)
        bottom.addWidget(self.progress_text, 1)
        bottom.addWidget(self.progress, 1)
        bottom.addWidget(self.download_btn)
        bottom.addWidget(self.cancel_btn)
        col.addLayout(bottom)
        self._set_downloading(False)
        if services is not None:
            schedule(self.scan())

    # --- scan -----------------------------------------------------------------------
    async def scan(self) -> None:
        exe = find_ollama()
        online = False
        version = ""
        installed: set[str] = set()
        if self.services is not None:
            st = await self.services.models.refresh()
            online, version = st.online, st.version
            installed = {m.name for m in self.services.models.models}
        gpu_name, vram = None, None
        snap = self.services.monitor.latest if self.services else None
        if snap and snap.gpus:
            gpu_name, vram = snap.gpus[0].name, snap.gpus[0].mem_total
        hw = await asyncio.to_thread(scan_hardware, gpu_name, vram)
        self.show_scan(exe is not None, str(exe or ""), online, version, hw, installed)

    def show_scan(self, has_exe: bool, exe: str, online: bool, version: str, hw: Hardware,
                  installed: set[str]) -> None:
        self.hw = hw
        if online:
            self.ollama_line.setText(f"Ollama {version} is running.")
        elif has_exe:
            self.ollama_line.setText(f"Ollama is installed ({exe}) but not running.")
        else:
            self.ollama_line.setText("Ollama is not installed. Get it from ollama.com, run "
                                     "OllamaSetup.exe, then press SCAN AGAIN.")
        self.get_btn.setVisible(not has_exe and not online)
        self.start_btn.setVisible(has_exe and not online)

        gpu = (f"{hw.gpu_name} with {hw.vram_gb:.1f} GB VRAM" if hw.gpu_name and hw.vram_gb
               else "no NVIDIA GPU detected (models run on the CPU, slowly)")
        disk = (f"{hw.disk_free_gb:.0f} GB free" if hw.disk_free_gb is not None
                else "free space unknown")
        self.pc_line.setText(f"Your PC: {gpu} · {hw.ram_gb:.0f} GB RAM · models folder "
                             f"{hw.models_dir} ({disk})")
        low = hw.disk_free_gb is not None and hw.disk_free_gb < 15
        self.disk_warn.setText(
            "Low disk space where Ollama stores models. To keep models on another drive, set "
            "the Windows user variable OLLAMA_MODELS to a folder there (e.g. D:\\OllamaModels) "
            "and restart Ollama." if low else "")
        self.disk_warn.setVisible(low)

        self.rated = recommend(hw, installed)
        pick = best_pick(self.rated)
        lines = []
        for label, found in (("SMARTEST FOR YOUR PC", pick),
                             ("SMARTEST UNCENSORED (FUN BRAIN)",
                              best_pick(self.rated, "uncensored"))):
            if found is None:
                continue
            tail = ("  ✓ installed" if found.installed else
                    "  · free up disk space first" if found.fit is Fit.NO_DISK else "")
            lines.append(f"{label}: {found.model.name} ({found.model.size_gb:g} GB) · "
                         f"{found.hw_fit}{tail}")
        self.best.setText("\n".join(lines) or "No model in the list runs well on this PC.")
        self.table.setRowCount(len(self.rated))
        for r, item in enumerate(self.rated):
            m = item.model
            status = "installed" if item.installed else m.note
            fit_text = (f"{item.hw_fit} · free disk space" if item.fit is Fit.NO_DISK
                        and item.hw_fit is not Fit.TOO_BIG else str(item.hw_fit))
            cells = (m.name, str(m.smarts), f"{m.size_gb:g} GB", m.kind, fit_text, status)
            for c, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                cell.setData(Qt.ItemDataRole.UserRole, r)
                if c == 4:
                    cell.setForeground(QColor(FIT_COLOR[item.hw_fit]))
                if c == 5 and item.installed:
                    cell.setForeground(QColor(theme.OK))
                self.table.setItem(r, c, cell)
        self._sel_changed()

    async def start(self) -> None:
        exe = find_ollama()
        if exe is None:
            return
        start_ollama(exe)
        self.ollama_line.setText("Starting Ollama…")
        for _ in range(20):
            await asyncio.sleep(0.5)
            if self.services and (await self.services.models.refresh()).online:
                break
        await self.scan()

    # --- download -------------------------------------------------------------------
    def selected(self) -> Rated | None:
        items = self.table.selectedItems()
        return self.rated[int(items[0].data(Qt.ItemDataRole.UserRole))] if items else None

    def _sel_changed(self) -> None:
        sel = self.selected()
        online = self.services is not None and self.services.models.status.online
        self.download_btn.setEnabled(
            bool(sel) and online and not sel.installed  # type: ignore[union-attr]
            and sel.fit is not Fit.NO_DISK and self._pull is None)  # type: ignore[union-attr]

    def _confirm_download(self) -> None:
        sel = self.selected()
        if sel is None:
            return
        free = (f"{self.hw.disk_free_gb:.0f} GB free" if self.hw and self.hw.disk_free_gb
                is not None else "unknown free space")
        extra = ("\n\nThis model is too big for your GPU: it will run partly on the CPU "
                 "and be slow." if sel.fit is not Fit.GPU else "")
        answer = QMessageBox.question(
            self, "Download model",
            f"Download {sel.model.name} ({sel.model.size_gb:g} GB) with Ollama?\n"
            f"It goes to {self.hw.models_dir if self.hw else 'the Ollama models folder'} "
            f"({free}).{extra}")
        if answer == QMessageBox.StandardButton.Yes:
            self._pull = schedule(self.download(sel.model.name))

    async def download(self, name: str) -> None:
        if self.services is None:
            return
        self._set_downloading(True, f"Downloading {name}…")
        try:
            async for p in self.services.models.pull(USER, name):
                if p.fraction is not None:
                    self.progress.setValue(round(p.fraction * 1000))
                    self.progress_text.setText(
                        f"{name}: {p.status} {human_bytes(p.completed)} / "
                        f"{human_bytes(p.total)}")
                else:
                    self.progress_text.setText(f"{name}: {p.status}")
            self.progress_text.setText(f"{name} downloaded. Pick it in Installed models.")
        except asyncio.CancelledError:
            self.progress_text.setText(f"{name}: download cancelled (Ollama resumes it next "
                                       "time).")
        except (OllamaError, ValueError) as e:
            self.progress_text.setText(f"{name}: download failed: {e}")
        finally:
            self._pull = None
            self._set_downloading(False)
            await self.scan()

    def cancel(self) -> None:
        if self._pull is not None:
            self._pull.cancel()

    def _set_downloading(self, on: bool, text: str = "") -> None:
        self.cancel_btn.setVisible(on)
        self.progress.setVisible(on)
        self.download_btn.setVisible(not on)
        if on:
            self.progress.setValue(0)
            self.progress_text.setText(text)
        self._sel_changed()

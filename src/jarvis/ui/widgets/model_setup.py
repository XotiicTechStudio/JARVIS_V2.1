"""Model setup: Ollama install/run status, a hardware scan (or a custom machine such as a
server), and every model in the Ollama library rated for that hardware, smartest first.
By default only models that run are shown; downloads always ask first."""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import httpx
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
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
    RUNNABLE,
    Fit,
    Hardware,
    Rated,
    best_pick,
    custom_hardware,
    find_ollama,
    recommend,
    scan_hardware,
)
from jarvis.models.catalog import Library, entries, fetch_library, load_library
from jarvis.models.launcher import start_ollama
from jarvis.models.ollama import OllamaError
from jarvis.system.metrics import human_bytes
from jarvis.ui import theme
from jarvis.ui.asyncutil import schedule
from jarvis.ui.timefmt import day_time

if TYPE_CHECKING:
    from jarvis.services import Services

DOWNLOAD_PAGE = "https://ollama.com/download/windows"
FIT_COLOR = {Fit.GPU: theme.OK, Fit.SPLIT: theme.WARN, Fit.CPU: theme.WARN,
             Fit.TOO_BIG: theme.MUTED, Fit.NO_DISK: theme.DANGER, Fit.UNKNOWN: theme.MUTED}
COLUMNS = ("MODEL", "PARAMS", "SMARTS", "SIZE", "TYPE", "ON THIS PC", "ABOUT")
KINDS = ("", "general", "reasoning", "coder", "vision", "uncensored")
MAX_ROWS = 600


def size_text(gb: float | None, exact: bool) -> str:
    if gb is None:
        return "?"
    return f"{'' if exact else '≈'}{gb:g} GB" if gb < 100 else f"{'' if exact else '≈'}{gb:.0f} GB"


def params_text(p: float | None) -> str:
    if p is None:
        return "?"
    return f"{p * 1000:.0f}M" if p < 1 else f"{p:g}B"


class ModelSetup(QWidget):
    def __init__(self, services: Services | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.services = services
        self.library: Library = load_library(self.cache_path())
        self.catalog = entries(self.library.models)
        self.local_hw: Hardware | None = None
        self.hw: Hardware | None = None
        self.installed: set[str] = set()
        self.rated: list[Rated] = []
        self.visible: list[Rated] = []
        self._pull: asyncio.Task[None] | None = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)

        self.ollama_line = QLabel("checking Ollama…", self)
        self.ollama_line.setWordWrap(True)
        self.get_btn = QPushButton("Get Ollama", self)
        self.get_btn.setToolTip(DOWNLOAD_PAGE)
        self.get_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DOWNLOAD_PAGE)))
        self.start_btn = QPushButton("Start Ollama", self)
        self.start_btn.clicked.connect(lambda: schedule(self.start()))
        self.scan_btn = QPushButton("Scan again", self)
        self.scan_btn.clicked.connect(lambda: schedule(self.scan()))
        top = QHBoxLayout()
        top.addWidget(self.ollama_line, 1)
        for b in (self.get_btn, self.start_btn, self.scan_btn):
            top.addWidget(b)
        col.addLayout(top)

        plan = QHBoxLayout()
        self.pc_line = QLabel("", self)
        self.pc_line.setObjectName("muted")
        self.pc_line.setWordWrap(True)
        self.plan = QComboBox(self)
        self.plan.addItem("PLAN FOR THIS PC", False)
        self.plan.addItem("PLAN FOR ANOTHER PC / SERVER", True)
        self.plan.currentIndexChanged.connect(lambda _: self._plan_changed())
        self.vram = QDoubleSpinBox(self)
        self.vram.setRange(0, 4096)
        self.vram.setDecimals(0)
        self.vram.setSuffix(" GB VRAM")
        self.vram.setToolTip("Total GPU memory of all GPUs (0 = no GPU).")
        self.ram = QDoubleSpinBox(self)
        self.ram.setRange(1, 16384)
        self.ram.setDecimals(0)
        self.ram.setSuffix(" GB RAM")
        for spin in (self.vram, self.ram):
            spin.valueChanged.connect(lambda _: self._plan_changed())
        plan.addWidget(self.pc_line, 1)
        for w in (self.plan, self.vram, self.ram):
            plan.addWidget(w)
        col.addLayout(plan)

        self.disk_warn = QLabel("", self)
        self.disk_warn.setWordWrap(True)
        self.disk_warn.setStyleSheet(f"color: {theme.WARN};")
        col.addWidget(self.disk_warn)
        self.best = QLabel("", self)
        self.best.setObjectName("panelTitle")
        self.best.setWordWrap(True)
        col.addWidget(self.best)

        filters = QHBoxLayout()
        self.search = QLineEdit(self)
        self.search.setPlaceholderText("Search models…")
        self.search.setMaxLength(100)
        self.search.setClearButtonEnabled(True)
        self._debounce = QTimer(self, singleShot=True, interval=200)
        self._debounce.timeout.connect(self.show_rows)
        self.search.textChanged.connect(lambda _: self._debounce.start())
        self.kind = QComboBox(self)
        for k in KINDS:
            self.kind.addItem(k.upper() if k else "ALL TYPES", k)
        self.kind.currentIndexChanged.connect(lambda _: self.show_rows())
        self.show_all = QCheckBox("Show models too big for it", self)
        self.show_all.toggled.connect(lambda _: self.show_rows())
        self.source = QLabel("", self)
        self.source.setObjectName("muted")
        self.update_btn = QPushButton("Update list", self)
        self.update_btn.setToolTip("Read the latest model list from ollama.com/library.")
        self.update_btn.clicked.connect(lambda: schedule(self.update_list()))
        filters.addWidget(self.search, 1)
        for fw in (self.kind, self.show_all, self.source, self.update_btn):
            filters.addWidget(fw)
        col.addLayout(filters)

        self.table = QTableWidget(0, len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        head.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        smarts_head = self.table.horizontalHeaderItem(2)
        if smarts_head is not None:
            smarts_head.setToolTip("Rough estimate from model size and how recent it is. "
                                   "Not a benchmark.")
        self.table.itemSelectionChanged.connect(self._sel_changed)
        col.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.progress = QProgressBar(self)
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress_text = QLabel("", self)
        self.progress_text.setObjectName("muted")
        self.download_btn = QPushButton("Download", self)
        self.download_btn.setObjectName("primary")
        self.download_btn.clicked.connect(self._confirm_download)
        self.cancel_btn = QPushButton("Cancel", self)
        self.cancel_btn.setObjectName("danger")
        self.cancel_btn.clicked.connect(self.cancel)
        bottom.addWidget(self.progress_text, 1)
        bottom.addWidget(self.progress, 1)
        bottom.addWidget(self.download_btn)
        bottom.addWidget(self.cancel_btn)
        col.addLayout(bottom)
        self._set_downloading(False)
        self._show_source()
        self.vram.setVisible(False)
        self.ram.setVisible(False)
        if services is not None:
            schedule(self.scan())

    def cache_path(self) -> Path:
        base = self.services.settings.data_dir if self.services else Path("data")
        return base / "model_library.json"

    # --- scan -----------------------------------------------------------------------
    async def scan(self) -> None:
        exe = find_ollama()
        online, version = False, ""
        if self.services is not None:
            st = await self.services.models.refresh()
            online, version = st.online, st.version
            self.installed = {m.name for m in self.services.models.models}
        snap = self.services.monitor.latest if self.services else None
        gpus = [(g.name, g.mem_total) for g in snap.gpus] if snap else []
        hw = await asyncio.to_thread(scan_hardware, gpus)
        self.show_scan(exe is not None, str(exe or ""), online, version, hw)

    def show_scan(self, has_exe: bool, exe: str, online: bool, version: str,
                  hw: Hardware) -> None:
        self.local_hw = hw
        if online:
            self.ollama_line.setText(f"Ollama {version} is running.")
        elif has_exe:
            self.ollama_line.setText(f"Ollama is installed ({exe}) but not running.")
        else:
            self.ollama_line.setText("Ollama is not installed. Get it from ollama.com, run "
                                     "OllamaSetup.exe, then press SCAN AGAIN.")
        self.get_btn.setVisible(not has_exe and not online)
        self.start_btn.setVisible(has_exe and not online)
        if not self.plan.currentData():
            self.vram.setValue(round(hw.vram_gb or 0))
            self.ram.setValue(round(hw.ram_gb))
        self._plan_changed()

    def _plan_changed(self) -> None:
        if self.local_hw is None:
            return
        custom = bool(self.plan.currentData())
        self.vram.setVisible(custom)
        self.ram.setVisible(custom)
        hw = (custom_hardware(self.local_hw, self.vram.value(), self.ram.value()) if custom
              else self.local_hw)
        self.hw = hw
        gpu = (f"{hw.gpu_name} · {hw.vram_gb:.0f} GB VRAM" if hw.gpu_name and hw.vram_gb
               else "no GPU (models run on the CPU, slowly)")
        if custom:
            self.pc_line.setText(f"Planning for: {gpu} · {hw.ram_gb:.0f} GB RAM")
        else:
            disk = (f"{hw.disk_free_gb:.0f} GB free" if hw.disk_free_gb is not None
                    else "free space unknown")
            self.pc_line.setText(f"This PC: {gpu} · {hw.ram_gb:.0f} GB RAM · models folder "
                                 f"{hw.models_dir} ({disk})")
        low = not custom and hw.disk_free_gb is not None and hw.disk_free_gb < 15
        self.disk_warn.setText(
            "Low disk space where Ollama stores models. To keep models on another drive, set "
            "the Windows user variable OLLAMA_MODELS to a folder there (e.g. D:\\OllamaModels) "
            "and restart Ollama." if low else "")
        self.disk_warn.setVisible(low)
        self.show_all.setText("Show models too big for it" if custom
                              else "Show models too big for this PC")

        self.rated = recommend(self.catalog, hw, self.installed)
        lines = []
        for label, found in (("SMARTEST IT CAN RUN", best_pick(self.rated)),
                             ("SMARTEST UNCENSORED (FUN BRAIN)",
                              best_pick(self.rated, "uncensored"))):
            if found is None:
                continue
            tail = ("  ✓ installed" if found.installed else
                    "  · free up disk space first" if found.fit is Fit.NO_DISK else "")
            lines.append(f"{label}: {found.model.name} "
                         f"({size_text(found.model.size_gb, found.model.exact)}) · "
                         f"{found.hw_fit}{tail}")
        self.best.setText("\n".join(lines) or "No model in the list runs on this hardware.")
        self.show_rows()

    def matches(self, r: Rated) -> bool:
        q = self.search.text().strip().lower()
        kind = self.kind.currentData()
        if q and q not in r.model.name.lower() and q not in r.model.note.lower():
            return False
        if kind and r.model.kind != kind:
            return False
        return (self.show_all.isChecked() or r.installed or r.hw_fit in RUNNABLE
                or r.hw_fit is Fit.UNKNOWN)

    def show_rows(self) -> None:
        self.visible = [r for r in self.rated if self.matches(r)][:MAX_ROWS]
        self.table.setRowCount(len(self.visible))
        for row, item in enumerate(self.visible):
            m = item.model
            fit_text = (f"{item.hw_fit} · free disk space" if item.fit is Fit.NO_DISK
                        and item.hw_fit in RUNNABLE else str(item.hw_fit))
            cells = (m.name, params_text(m.params_b),
                     "?" if m.smarts is None else str(m.smarts),
                     size_text(m.size_gb, m.exact), m.kind, fit_text,
                     "✓ installed" if item.installed else m.note)
            for c, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                if c == 5:
                    cell.setForeground(QColor(FIT_COLOR[item.hw_fit]))
                if c == 6:
                    cell.setToolTip(m.note)
                    if item.installed:
                        cell.setForeground(QColor(theme.OK))
                self.table.setItem(row, c, cell)
        self._show_source()
        self._sel_changed()

    def _show_source(self) -> None:
        when = ""
        if self.library.fetched_at:
            try:
                when = " · " + day_time(datetime.fromisoformat(self.library.fetched_at))
            except ValueError:
                when = ""
        shown = f"{len(self.visible)} shown of {len(self.rated)}" if self.rated else ""
        self.source.setText(f"{shown} · {self.library.source}{when}".strip(" ·"))

    async def update_list(self) -> None:
        self.update_btn.setEnabled(False)
        self.source.setText("reading ollama.com…")
        try:
            self.library = await fetch_library(self.cache_path())
            self.catalog = entries(self.library.models)
            self._plan_changed()
        except (httpx.HTTPError, ValueError) as e:
            self.source.setText(f"update failed: {str(e)[:80]}")
        finally:
            self.update_btn.setEnabled(True)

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
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return self.visible[rows[0].row()] if rows and rows[0].row() < len(self.visible) else None

    def _sel_changed(self) -> None:
        sel = self.selected()
        online = self.services is not None and self.services.models.status.online
        ok = (sel is not None and online and not sel.installed and self._pull is None
              and sel.fit not in (Fit.NO_DISK, Fit.TOO_BIG))
        self.download_btn.setEnabled(ok)

    def _confirm_download(self) -> None:
        sel = self.selected()
        if sel is None:
            return
        m = sel.model
        size = ("size not listed on ollama.com" if m.size_gb is None
                else f"{'' if m.exact else 'about '}{m.size_gb:g} GB")
        hw = self.local_hw
        free = (f"{hw.disk_free_gb:.0f} GB free" if hw and hw.disk_free_gb is not None
                else "unknown free space")
        extra = {Fit.SPLIT: "\n\nToo big for the GPU alone: it runs partly on the CPU and is "
                            "slower.",
                 Fit.CPU: "\n\nNo GPU fits it: it runs on the CPU and will be slow.",
                 Fit.UNKNOWN: "\n\nThe size is not listed, so JARVIS can't check it fits."
                 }.get(sel.fit, "")
        answer = QMessageBox.question(
            self, "Download model",
            f"Download {m.name} ({size}) with Ollama?\n"
            f"It goes to {hw.models_dir if hw else 'the Ollama models folder'} ({free}).{extra}")
        if answer == QMessageBox.StandardButton.Yes:
            self._pull = schedule(self.download(m.name))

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

"""Settings. M4.1 brings the Models panel (installed models, active model, live test).
Other settings arrive with their features; this page says so instead of showing fake toggles."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from jarvis import MAKER, WEBSITE, __version__
from jarvis.core.actors import USER
from jarvis.models.ollama import LoadedModel, OllamaError
from jarvis.models.router import ModelStatusChanged
from jarvis.system.metrics import human_bytes
from jarvis.ui import theme
from jarvis.ui.asyncutil import schedule
from jarvis.ui.widgets.glass import GlassPanel
from jarvis.ui.widgets.model_setup import ModelSetup
from jarvis.ui.widgets.startup_settings import StartupSettings

if TYPE_CHECKING:
    from jarvis.services import Services

COLUMNS = ("MODEL", "SIZE", "PARAMETERS", "QUANT", "IN MEMORY")


class SettingsPage(QWidget):
    def __init__(self, services: Services | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.services = services
        grid = QGridLayout(self)
        grid.setContentsMargins(24, 20, 24, 20)
        grid.setSpacing(16)
        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._models_panel(), "Installed models")
        setup = GlassPanel("Setup & recommendations", self)
        self.setup = ModelSetup(services, setup)
        setup.body.addWidget(self.setup, 1)
        self.tabs.addTab(setup, "Setup && scan")
        startup = GlassPanel("Startup & sounds", self)
        self.startup = StartupSettings(services, startup)
        startup.body.addWidget(self.startup, 1)
        self.tabs.addTab(startup, "Startup && sounds")
        grid.addWidget(self.tabs, 0, 0)
        side = QVBoxLayout()
        side.setSpacing(16)
        side.addWidget(self._chat_panel())
        side.addWidget(self._later_panel(), 1)
        side.addWidget(self._about_panel())
        grid.addLayout(side, 0, 1)
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 1)
        if services is not None:
            services.bus.subscribe(ModelStatusChanged, self._on_status)
            schedule(self.reload())
            schedule(self.load_chat_prefs())

    def _models_panel(self) -> GlassPanel:
        p = GlassPanel("Models (Ollama)", self)
        self.status = QLabel("checking…", p)
        self.status.setObjectName("chip")
        p.header.addWidget(self.status)
        self.table = QTableWidget(0, len(COLUMNS), p)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        p.body.addWidget(self.table, 1)

        row = QHBoxLayout()
        self.refresh_btn = QPushButton("Refresh", p)
        self.use_btn = QPushButton("Use as main brain", p)
        self.use_btn.setToolTip("Use the selected model for normal chat and work.")
        self.fun_btn = QPushButton("Use as fun brain", p)
        self.fun_btn.setToolTip("Use the selected model when Unfiltered or Funny mode is on.")
        self.fun_btn.clicked.connect(lambda: schedule(self.use_selected_as_fun()))
        self.clear_fun_btn = QPushButton("No fun brain", p)
        self.clear_fun_btn.setToolTip("Unfiltered/Funny chat uses the main brain too.")
        self.clear_fun_btn.clicked.connect(lambda: schedule(self.clear_fun()))
        self.test_btn = QPushButton("Test model", p)
        self.refresh_btn.clicked.connect(lambda: schedule(self.reload()))
        self.use_btn.clicked.connect(lambda: schedule(self.use_selected()))
        self.test_btn.clicked.connect(lambda: schedule(self.run_test()))
        row.addWidget(self.refresh_btn)
        row.addStretch(1)
        row.addWidget(self.use_btn)
        row.addWidget(self.fun_btn)
        row.addWidget(self.clear_fun_btn)
        row.addWidget(self.test_btn)
        p.body.addLayout(row)
        self.result = QLabel("", p)
        self.result.setWordWrap(True)
        self.result.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        p.body.addWidget(self.result)
        note = QLabel("New models are downloaded with Ollama (ollama pull NAME). JARVIS never "
                      "downloads large models by itself.", p)
        note.setObjectName("muted")
        note.setWordWrap(True)
        p.body.addWidget(note)
        self.use_btn.setEnabled(False)
        return p

    def _chat_panel(self) -> GlassPanel:
        p = GlassPanel("Chat style", self)
        self.unfiltered = QCheckBox("Unfiltered mode", p)
        self.unfiltered.setToolTip("Only changes how JARVIS talks. Permissions and approvals "
                                   "are not affected.")
        self.unfiltered.toggled.connect(lambda on: schedule(self.set_style("unfiltered", on)))
        p.body.addWidget(self.unfiltered)
        note = QLabel("Frank talk, cussing, mature and dark topics without lectures or "
                      "disclaimers.", p)
        note.setObjectName("muted")
        note.setWordWrap(True)
        p.body.addWidget(note)
        self.funny = QCheckBox("Funny mode", p)
        self.funny.toggled.connect(lambda on: schedule(self.set_style("funny", on)))
        p.body.addWidget(self.funny)
        note2 = QLabel("Sarcasm, roasts and jokes with every answer. Combine with Unfiltered "
                       "for a foul-mouthed comedian.", p)
        note2.setObjectName("muted")
        note2.setWordWrap(True)
        p.body.addWidget(note2)
        note3 = QLabel("Both only change how JARVIS talks, not what he may do. He still never "
                       "lies about what he did. The model may still refuse some things; an "
                       "uncensored Ollama model refuses less.", p)
        note3.setObjectName("muted")
        note3.setWordWrap(True)
        p.body.addWidget(note3)
        return p

    async def load_chat_prefs(self) -> None:
        if self.services is not None:
            styles = await self.services.chat.styles()
            for name, box in (("unfiltered", self.unfiltered), ("funny", self.funny)):
                box.blockSignals(True)
                box.setChecked(styles[name])
                box.blockSignals(False)

    async def set_style(self, name: str, on: bool) -> None:
        if self.services is not None:
            await self.services.chat.set_style(USER, name, on)

    def _later_panel(self) -> GlassPanel:
        p = GlassPanel("Coming with their features", self)
        for text in ("Voice (wake word, voices): M5", "Agents, budgets, J-COINS: M6",
                     "Bots and schedules: M7", "Paper trading: M8",
                     "Permissions editor: with the tool registry (M4.4)"):
            lab = QLabel(text, p)
            lab.setObjectName("muted")
            lab.setWordWrap(True)
            p.body.addWidget(lab)
        p.body.addStretch(1)
        return p

    def _about_panel(self) -> GlassPanel:
        p = GlassPanel("About", self)
        name = QLabel(f"JARVIS {__version__}", p)
        name.setObjectName("panelTitle")
        maker = QLabel(f'Made by {MAKER} · <a href="{WEBSITE}" style="color:{theme.ACCENT};'
                       f'text-decoration:none">{WEBSITE.removeprefix("https://")}</a>', p)
        maker.setTextFormat(Qt.TextFormat.RichText)
        maker.setOpenExternalLinks(True)
        note = QLabel("Runs locally. Paper trading only; J-COINS are simulated.", p)
        note.setObjectName("muted")
        note.setWordWrap(True)
        for w in (name, maker, note):
            p.body.addWidget(w)
        return p

    # --- behaviour ------------------------------------------------------------------
    async def _on_status(self, _e: object) -> None:
        await self.reload(refresh=False)

    async def reload(self, refresh: bool = True) -> None:
        if self.services is None:
            return
        router = self.services.models
        if refresh:
            await router.refresh()
        loaded: list[LoadedModel] = []
        if router.status.online:
            try:
                loaded = await router.client.loaded()
            except OllamaError:
                loaded = []
        self.show_models(router.status.model, router.status.ready, router.status.error,
                         router.models, {m.name: m for m in loaded})

    def show_models(self, active: str, ready: bool, error: str, models: list,
                    loaded: dict[str, LoadedModel]) -> None:
        self.status.setText(f"MAIN · {active}" if ready else (error or "offline").upper())
        self.status.setProperty("state", "ok" if ready else "bad")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.table.setRowCount(len(models))
        for r, m in enumerate(models):
            mem = loaded.get(m.name)
            in_mem = (f"{human_bytes(mem.size_vram)} on GPU" if mem and mem.size_vram
                      else ("in RAM" if mem else "-"))
            fun = self.services.models.fun_model if self.services else None
            tags = (["MAIN"] if m.name == active else []) + (["FUN"] if m.name == fun else [])
            name = f"{m.name}   [{' + '.join(tags)}]" if tags else m.name
            for c, text in enumerate((name, human_bytes(m.size), m.parameters or "-",
                                      m.quantization or "-", in_mem)):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, m.name)
                self.table.setItem(r, c, item)
        self.test_btn.setEnabled(ready)
        self._selection_changed()

    def selected_model(self) -> str | None:
        items = self.table.selectedItems()
        return str(items[0].data(Qt.ItemDataRole.UserRole)) if items else None

    def _selection_changed(self) -> None:
        sel = self.selected_model()
        active = self.services.models.model if self.services else None
        self.use_btn.setEnabled(sel is not None and sel != active)
        fun = self.services.models.fun_model if self.services else None
        self.fun_btn.setEnabled(sel is not None and sel != fun)
        self.clear_fun_btn.setEnabled(fun is not None)

    async def use_selected(self) -> None:
        name = self.selected_model()
        if self.services is None or name is None:
            return
        try:
            await self.services.models.set_model(USER, name)
            self.result.setText(f"Now using {name}.")
        except ValueError as e:
            self.result.setText(str(e))
        await self.reload(refresh=False)

    async def use_selected_as_fun(self) -> None:
        name = self.selected_model()
        if self.services is None or name is None:
            return
        try:
            await self.services.models.set_fun_model(USER, name)
            self.result.setText(f"Fun brain: {name}. It answers when Unfiltered or Funny mode "
                                "is on.")
        except ValueError as e:
            self.result.setText(str(e))
        await self.reload(refresh=False)

    async def clear_fun(self) -> None:
        if self.services is not None:
            await self.services.models.set_fun_model(USER, None)
            self.result.setText("No fun brain: the main brain answers in every mode.")
            await self.reload(refresh=False)

    async def run_test(self) -> None:
        if self.services is None:
            return
        self.test_btn.setEnabled(False)
        self.result.setStyleSheet("")
        self.result.setText("Testing… (the first run loads the model into memory)")
        try:
            t = await self.services.models.test()
            speed = f"{t.tokens_per_s:.1f} tokens/s" if t.tokens_per_s else "speed unknown"
            self.result.setText(
                f"{t.model} replied “{t.reply[:120]}” · first word after "
                f"{t.first_token_s:.2f} s · total {t.total_s:.2f} s · {speed}")
        except OllamaError as e:
            self.result.setStyleSheet(f"color: {theme.DANGER};")
            self.result.setText(f"Test failed: {e}")
        finally:
            self.test_btn.setEnabled(self.services.models.status.ready)
            await self.reload(refresh=False)

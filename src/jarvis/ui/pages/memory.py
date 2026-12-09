"""Memory: what JARVIS remembers about the user. Search, add, edit, pin and delete.
Only the user changes memory; JARVIS reads the relevant notes into each chat."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from jarvis.core.actors import USER
from jarvis.core.memory import KINDS, MAX_TEXT, MemoryView
from jarvis.ui import theme
from jarvis.ui.asyncutil import schedule
from jarvis.ui.timefmt import day_time
from jarvis.ui.widgets.glass import GlassPanel

if TYPE_CHECKING:
    from jarvis.services import Services

COLUMNS = ("", "MEMORY", "KIND", "FROM", "SAVED")


class MemoryPage(QWidget):
    def __init__(self, services: Services | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.services = services
        self.items: list[MemoryView] = []
        self.editing: int | None = None
        self._gen = 0
        grid = QGridLayout(self)
        grid.setContentsMargins(24, 20, 24, 20)
        panel = GlassPanel("Memory", self)
        grid.addWidget(panel, 0, 0)
        self.count = QLabel("", panel)
        self.count.setObjectName("chip")
        panel.header.addWidget(self.count)

        hint = QLabel("JARVIS reads the notes that match what you say (pinned ones always). "
                      "In chat, say \"remember that …\" to add one. Only you can change "
                      "memory.", panel)
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        panel.body.addWidget(hint)

        add = QHBoxLayout()
        self.input = QLineEdit(panel)
        self.input.setMaxLength(MAX_TEXT)
        self.input.setPlaceholderText("Something JARVIS should remember, e.g. "
                                      "\"I prefer short answers\"")
        self.input.returnPressed.connect(lambda: schedule(self.save()))
        self.kind = QComboBox(panel)
        for k in KINDS:
            self.kind.addItem(k.upper(), k)
        self.pin = QCheckBox("Pin", panel)
        self.pin.setToolTip("Pinned memories go into every chat.")
        self.save_btn = QPushButton("Remember", panel)
        self.save_btn.setObjectName("primary")
        self.save_btn.clicked.connect(lambda: schedule(self.save()))
        self.cancel_btn = QPushButton("Cancel edit", panel)
        self.cancel_btn.clicked.connect(self.cancel_edit)
        self.cancel_btn.setVisible(False)
        add.addWidget(self.input, 1)
        for w in (self.kind, self.pin, self.save_btn, self.cancel_btn):
            add.addWidget(w)
        panel.body.addLayout(add)
        self.error = QLabel("", panel)
        self.error.setStyleSheet(f"color: {theme.DANGER};")
        self.error.setVisible(False)
        panel.body.addWidget(self.error)

        tools = QHBoxLayout()
        self.search = QLineEdit(panel)
        self.search.setPlaceholderText("Search memory…")
        self.search.setMaxLength(200)
        self.search.setClearButtonEnabled(True)
        self._debounce = QTimer(self, singleShot=True, interval=250)
        self._debounce.timeout.connect(lambda: schedule(self.reload()))
        self.search.textChanged.connect(lambda _: self._debounce.start())
        self.edit_btn = QPushButton("Edit", panel)
        self.edit_btn.clicked.connect(self.start_edit)
        self.pin_btn = QPushButton("Pin / unpin", panel)
        self.pin_btn.clicked.connect(lambda: schedule(self.toggle_pin()))
        self.delete_btn = QPushButton("Forget", panel)
        self.delete_btn.setObjectName("danger")
        self.delete_btn.clicked.connect(lambda: schedule(self.forget()))
        tools.addWidget(self.search, 1)
        for b in (self.edit_btn, self.pin_btn, self.delete_btn):
            tools.addWidget(b)
        panel.body.addLayout(tools)

        self.table = QTableWidget(0, len(COLUMNS), panel)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setWordWrap(True)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        head.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._sel_changed)
        self.table.itemDoubleClicked.connect(lambda _: self.start_edit())
        panel.body.addWidget(self.table, 1)
        self._sel_changed()
        if services is not None:
            schedule(self.reload())

    async def reload(self) -> None:
        if self.services is None:
            return
        self._gen += 1
        gen = self._gen
        items = await self.services.memory.search(self.search.text())
        if gen == self._gen:
            self.show_items(items)

    def show_items(self, items: list[MemoryView]) -> None:
        self.items = items
        q = self.search.text().strip()
        self.count.setText(f"{len(items)} {'MATCHES' if q else 'MEMORIES'}")
        self.table.setRowCount(len(items))
        for r, m in enumerate(items):
            for c, text in enumerate(("★" if m.pinned else "", m.text, m.kind,
                                      "chat" if m.source == "chat" else "you",
                                      day_time(m.updated_at))):
                cell = QTableWidgetItem(text)
                if c == 0:
                    cell.setForeground(QColor(theme.ACCENT))
                self.table.setItem(r, c, cell)
        self.table.resizeRowsToContents()
        self._sel_changed()

    def selected(self) -> MemoryView | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return self.items[rows[0].row()] if rows and rows[0].row() < len(self.items) else None

    def _sel_changed(self) -> None:
        has = self.selected() is not None
        for b in (self.edit_btn, self.pin_btn, self.delete_btn):
            b.setEnabled(has)

    def _show_error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))

    async def save(self) -> None:
        if self.services is None:
            return
        text = self.input.text()
        try:
            if self.editing is None:
                await self.services.memory.add(USER, text, self.kind.currentData(),
                                               pinned=self.pin.isChecked())
            else:
                await self.services.memory.update(USER, self.editing, text_=text,
                                                  kind=self.kind.currentData(),
                                                  pinned=self.pin.isChecked())
        except ValueError as e:
            self._show_error(str(e).capitalize())
            return
        self._show_error("")
        self.cancel_edit()
        await self.reload()

    def start_edit(self) -> None:
        m = self.selected()
        if m is None:
            return
        self.editing = m.id
        self.input.setText(m.text)
        self.kind.setCurrentIndex(max(0, self.kind.findData(m.kind)))
        self.pin.setChecked(m.pinned)
        self.save_btn.setText("Save changes")
        self.cancel_btn.setVisible(True)
        self.input.setFocus()

    def cancel_edit(self) -> None:
        self.editing = None
        self.input.clear()
        self.pin.setChecked(False)
        self.save_btn.setText("Remember")
        self.cancel_btn.setVisible(False)

    async def toggle_pin(self) -> None:
        m = self.selected()
        if self.services is None or m is None:
            return
        await self.services.memory.update(USER, m.id, pinned=not m.pinned)
        await self.reload()

    async def forget(self, confirm: bool = True) -> None:
        m = self.selected()
        if self.services is None or m is None:
            return
        if confirm and QMessageBox.question(
                self, "Forget", f"Forget this for good?\n\n{m.text}") != \
                QMessageBox.StandardButton.Yes:
            return
        await self.services.memory.delete(USER, m.id)
        if self.editing == m.id:
            self.cancel_edit()
        await self.reload()

    def keyPressEvent(self, event) -> None:  # noqa: ANN001
        if event.key() == Qt.Key.Key_Escape and self.editing is not None:
            self.cancel_edit()
        else:
            super().keyPressEvent(event)

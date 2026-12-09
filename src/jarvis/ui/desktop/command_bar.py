"""Quick command bar: a Spotlight-style box that pops up over everything (global hotkey).
Type to jump to any part of JARVIS, or press Enter to ask JARVIS the text."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from jarvis.ui import icons, theme
from jarvis.ui.sections import SECTIONS

MAX_RESULTS = 7


@dataclass(frozen=True)
class Command:
    kind: str     # "ask" | "open"
    target: str   # question text, or section key
    label: str
    hint: str
    icon: str


def suggestions(text: str) -> list[Command]:
    """Ranked commands for what is typed. Asking JARVIS is first unless a section name
    matches the start of the text exactly (then jumping there is the obvious intent)."""
    q = " ".join(text.lower().split())
    for prefix in ("open ", "go to ", "show "):
        if q.startswith(prefix):
            q = q[len(prefix):]
    opens: list[tuple[int, Command]] = []
    for s in SECTIONS:
        title = s.title.lower()
        words = (title, s.key, *title.split())
        if not q:
            score = 2
        elif any(w.startswith(q) for w in words):
            score = 0
        elif q in title or q in s.blurb.lower():
            score = 1
        else:
            continue
        opens.append((score, Command("open", s.key, f"Open {s.title}", s.blurb, s.key)))
    opens.sort(key=lambda t: t[0])
    ranked = [c for _, c in opens]
    text = text.strip()
    if text:
        ask = Command("ask", text, f"Ask JARVIS: {text}", "Enter to ask", "chat")
        if opens and opens[0][0] == 0 and len(q) >= 3:
            ranked.insert(1, ask)
        else:
            ranked.insert(0, ask)
    return ranked[:MAX_RESULTS]


class CommandBar(QWidget):
    def __init__(self, open_section: Callable[[str], None], ask: Callable[[str], None]) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.open_section = open_section
        self.ask = ask
        self.commands: list[Command] = []
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("JARVIS command bar")
        self.setFixedWidth(640)
        col = QVBoxLayout(self)
        col.setContentsMargins(16, 14, 16, 12)
        col.setSpacing(8)
        row = QHBoxLayout()
        mark = QLabel(self)
        mark.setPixmap(icons.pixmap("reactor", theme.ACCENT, 22))
        self.input = QLineEdit(self)
        self.input.setObjectName("commandInput")
        self.input.setPlaceholderText("Ask JARVIS or jump to…  (Esc to close)")
        self.input.setMaxLength(2000)
        self.input.textChanged.connect(self.refresh)
        self.input.installEventFilter(self)
        row.addWidget(mark)
        row.addWidget(self.input, 1)
        col.addLayout(row)
        self.list = QListWidget(self)
        self.list.setObjectName("commandList")
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.setIconSize(QSize(18, 18))
        self.list.itemClicked.connect(lambda _: self.run_current())
        col.addWidget(self.list)
        self.refresh("")

    def refresh(self, text: str) -> None:
        self.commands = suggestions(text)
        self.list.clear()
        for c in self.commands:
            item = QListWidgetItem(icons.icon(c.icon, theme.TEXT_2), f"{c.label}\n{c.hint}")
            self.list.addItem(item)
        if self.commands:
            self.list.setCurrentRow(0)
        rows = max(1, len(self.commands))
        self.list.setFixedHeight(rows * 46 + 6)
        self.adjustSize()

    def run_current(self) -> None:
        row = self.list.currentRow()
        if not 0 <= row < len(self.commands):
            return
        c = self.commands[row]
        self.hide()
        if c.kind == "open":
            self.open_section(c.target)
        else:
            self.ask(c.target)

    def popup(self) -> None:
        if self.isVisible():
            self.hide()
            return
        self.input.clear()
        screen = QGuiApplication.screenAt(self.cursor().pos()) or QGuiApplication.primaryScreen()
        area: QRect = screen.availableGeometry()
        self.adjustSize()
        self.move(area.center().x() - self.width() // 2, area.top() + area.height() // 4)
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()

    def eventFilter(self, obj: object, event: QEvent) -> bool:
        if obj is self.input and event.type() == QEvent.Type.KeyPress:
            assert isinstance(event, QKeyEvent)
            key = event.key()
            n = self.list.count()
            if key == Qt.Key.Key_Escape:
                self.hide()
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.run_current()
                return True
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up) and n:
                step = 1 if key == Qt.Key.Key_Down else -1
                self.list.setCurrentRow((self.list.currentRow() + step) % n)
                return True
        return super().eventFilter(obj, event)  # type: ignore[arg-type]

    def changeEvent(self, event: QEvent) -> None:
        # Clicking anywhere else closes it, like a launcher.
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            self.hide()
        super().changeEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)
        bg = QColor(theme.SURFACE)
        bg.setAlpha(252)
        p.fillPath(path, bg)
        edge = QColor(theme.ACCENT)
        edge.setAlpha(110)
        p.setPen(QPen(edge, 1))
        p.drawPath(path)
        p.end()

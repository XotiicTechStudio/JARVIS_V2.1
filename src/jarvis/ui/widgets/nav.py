"""Left navigation rail with grouped section buttons."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QLabel, QPushButton, QVBoxLayout, QWidget

from jarvis.ui import icons, theme
from jarvis.ui.sections import SECTIONS


class NavRail(QWidget):
    section_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("navRail")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedWidth(232)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(0)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        self.titles: dict[str, str] = {}
        current_group = None
        for section in SECTIONS:
            if section.group != current_group:
                current_group = section.group
                label = QLabel(current_group, self)
                label.setObjectName("navGroup")
                layout.addWidget(label)
            btn = QPushButton(section.title, self)
            btn.setIcon(icons.icon(section.key, theme.TEXT_2, theme.ACCENT))
            btn.setIconSize(QSize(18, 18))
            btn.setObjectName("navButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(section.blurb)
            btn.clicked.connect(lambda _=False, k=section.key: self.section_selected.emit(k))
            self._group.addButton(btn)
            self.buttons[section.key] = btn
            self.titles[section.key] = section.title
            layout.addWidget(btn)
        layout.addStretch(1)

    def select(self, key: str) -> None:
        self.buttons[key].setChecked(True)

    def set_badge(self, key: str, count: int) -> None:
        """Show a count next to a section title (0 hides it)."""
        title = self.titles[key]
        self.buttons[key].setText(f"{title}   {count}" if count > 0 else title)

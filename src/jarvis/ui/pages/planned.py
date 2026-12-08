"""Honest page for sections that aren't built yet: says what it will do and when. No fake data."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from jarvis.ui.sections import Section
from jarvis.ui.widgets.glass import GlassPanel


class PlannedPage(QWidget):
    def __init__(self, section: Section, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        title = QLabel(section.title, self)
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        layout.addSpacing(12)
        panel = GlassPanel("Not built yet", self)
        text = QLabel(
            f"{section.blurb}\n\nThis section arrives in milestone {section.milestone} "
            "(see docs/ROADMAP.md). Until then it shows no data at all.",
            panel,
        )
        text.setObjectName("muted")
        text.setWordWrap(True)
        text.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        panel.body.addWidget(text)
        panel.setMaximumWidth(620)
        layout.addWidget(panel)
        layout.addStretch(1)

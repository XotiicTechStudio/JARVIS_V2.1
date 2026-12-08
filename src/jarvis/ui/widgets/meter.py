"""Meter: a labelled value with a thin bar. Shows "unavailable" (and an empty bar) when the
sensor gave no reading, instead of a made-up number."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

UNAVAILABLE = "unavailable"


def level_state(percent: float | None, warn: float = 80.0, bad: float = 92.0) -> str:
    if percent is None or percent < warn:
        return "ok"
    return "warn" if percent < bad else "bad"


class Meter(QWidget):
    def __init__(self, name: str, parent: QWidget | None = None, *,
                 warn: float = 80.0, bad: float = 92.0) -> None:
        super().__init__(parent)
        self.warn, self.bad = warn, bad
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(3)
        row = QHBoxLayout()
        self.name_label = QLabel(name.upper(), self)
        self.name_label.setObjectName("muted")
        self.value_label = QLabel(UNAVAILABLE, self)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        row.addWidget(self.name_label)
        row.addWidget(self.value_label, 1)
        col.addLayout(row)
        self.bar = QProgressBar(self)
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        col.addWidget(self.bar)

    def set_value(self, percent: float | None, text: str | None = None) -> None:
        """percent drives the bar (None = unavailable); text is what the label shows."""
        if percent is None:
            self.bar.setValue(0)
            self.value_label.setText(text or UNAVAILABLE)
        else:
            p = max(0.0, min(100.0, percent))
            self.bar.setValue(round(p * 10))
            self.value_label.setText(text if text is not None else f"{p:.0f}%")
        state = level_state(percent, self.warn, self.bad)
        if self.bar.property("state") != state:
            self.bar.setProperty("state", state)
            self.bar.style().unpolish(self.bar)
            self.bar.style().polish(self.bar)

    @property
    def text(self) -> str:
        return self.value_label.text()

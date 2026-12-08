"""Main window shell. Pages arrive in M3; for now it shows real core status."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMainWindow, QVBoxLayout, QWidget

from jarvis import __version__

if TYPE_CHECKING:
    from jarvis.services import Services

WINDOW_TITLE = "J.A.R.V.I.S."


def status_text(services: Services | None) -> str:
    if services is None:
        return f"v{__version__} · core services not started"
    audit = "audit chain verified" if services.audit_check.ok else (
        f"AUDIT CHAIN BROKEN at entry {services.audit_check.first_bad_id}"
    )
    return f"v{__version__} · core online · {audit} ({services.audit_check.entries} entries)"


class MainWindow(QMainWindow):
    def __init__(self, services: Services | None = None) -> None:
        super().__init__()
        self.services = services
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1440, 900)
        self.setMinimumSize(1100, 700)

        central = QWidget(self)
        layout = QVBoxLayout(central)
        title = QLabel("J.A.R.V.I.S.", central)
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label = QLabel(status_text(services), central)
        self.status_label.setObjectName("status")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if services is not None and not services.audit_check.ok:
            self.status_label.setProperty("warning", True)
        layout.addStretch(1)
        layout.addWidget(title)
        layout.addWidget(self.status_label)
        layout.addStretch(1)
        self.setCentralWidget(central)

        self.setStyleSheet(
            """
            QMainWindow, QWidget { background: #05080f; color: #cfe8ff; }
            QLabel#title { font-size: 48px; letter-spacing: 12px; color: #3ad8ff; }
            QLabel#status { font-size: 13px; color: #5d7a99; }
            QLabel#status[warning="true"] { color: #ff4d5e; }
            """
        )

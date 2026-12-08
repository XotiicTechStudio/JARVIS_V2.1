"""Main window shell. M1: an empty, themed window; pages arrive in M3."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMainWindow, QVBoxLayout, QWidget

from jarvis import __version__

WINDOW_TITLE = "J.A.R.V.I.S."


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1440, 900)
        self.setMinimumSize(1100, 700)

        central = QWidget(self)
        layout = QVBoxLayout(central)
        title = QLabel("J.A.R.V.I.S.", central)
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        status = QLabel(f"v{__version__} · scaffold · no services running yet", central)
        status.setObjectName("status")
        status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        layout.addWidget(title)
        layout.addWidget(status)
        layout.addStretch(1)
        self.setCentralWidget(central)

        self.setStyleSheet(
            """
            QMainWindow, QWidget { background: #05080f; color: #cfe8ff; }
            QLabel#title { font-size: 48px; letter-spacing: 12px; color: #3ad8ff; }
            QLabel#status { font-size: 13px; color: #5d7a99; }
            """
        )

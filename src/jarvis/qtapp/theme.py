"""The Windows app's look for the native (Mac) app: deep red-black background, glowing red
frames with bracket corners, a framed side menu, bright red selected tab, glowing titles."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

BG = QColor(18, 4, 8)
PANEL_TOP = QColor(48, 8, 15, 200)
PANEL_BOTTOM = QColor(16, 3, 7, 215)
FRAME = QColor(255, 72, 96, 200)
GLOW = QColor(232, 16, 44)
BRACKET = QColor(255, 208, 214)
TEXT = "#ffe9ec"
TEXT2 = "#ffc2ca"
MUTED = "#c98a94"
OK = "#2ee08a"
WARN = "#ffb547"
BAD = "#ff5a6e"
ACCENT = "#ff2442"

QSS = f"""
* {{ color: {TEXT}; font-size: 13px; }}
QWidget#root {{ background: transparent; }}
QLabel[muted="true"] {{ color: {MUTED}; font-size: 12px; }}
QLabel[h="title"] {{ font-size: 30px; font-weight: 700; color: #ffe3e7; }}
QLabel[h="panel"] {{ font-size: 13px; font-weight: 700; letter-spacing: 1px; color: #ffffff; }}
QLabel[h="stat"] {{ font-size: 24px; font-weight: 700; color: #ffffff; }}
QPushButton {{ background: rgba(40, 6, 12, 150); border: 1px solid rgba(255, 90, 110, 140);
  border-radius: 8px; padding: 7px 14px; color: {TEXT}; }}
QPushButton:hover {{ background: rgba(232, 16, 44, 75); border-color: #ff6b7e; }}
QPushButton:pressed {{ background: rgba(232, 16, 44, 120); }}
QPushButton:disabled {{ color: {MUTED}; border-color: rgba(255, 90, 110, 60); }}
QPushButton[primary="true"] {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
  stop:0 #ff2442, stop:1 #d10f2a); border-color: #ff8090; color: white; font-weight: 600; }}
QPushButton[nav="true"] {{ text-align: left; padding: 10px 14px; border: 1px solid transparent;
  background: transparent; border-radius: 8px; font-size: 13.5px; }}
QPushButton[nav="true"]:hover {{ background: rgba(232, 16, 44, 50); }}
QPushButton[nav="true"]:checked {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
  stop:0 #ff1f3d, stop:1 #c20b25); border-color: #ff6b7e; color: white; font-weight: 600; }}
QPushButton[chrome="true"] {{ background: transparent; border: none; padding: 4px 10px;
  font-size: 15px; }}
QPushButton[chrome="true"]:hover {{ background: rgba(232, 16, 44, 90); }}
QLineEdit, QPlainTextEdit, QTextEdit, QListWidget, QComboBox {{
  background: rgba(10, 2, 4, 160); border: 1px solid rgba(255, 90, 110, 80); border-radius: 8px;
  padding: 6px 8px; selection-background-color: rgba(232, 16, 44, 120); }}
QLineEdit:focus, QPlainTextEdit:focus {{ border-color: #ff6b7e; }}
QListWidget::item {{ padding: 6px; border-radius: 6px; }}
QListWidget::item:selected {{ background: rgba(232, 16, 44, 90); }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: rgba(255, 77, 99, 70); border-radius: 4px;
  min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid #ff6b7e;
  border-radius: 4px; background: rgba(10, 2, 4, 160); }}
QCheckBox::indicator:checked {{ background: #ff2442; }}
QToolTip {{ background: #1a0509; color: {TEXT}; border: 1px solid #ff6b7e; }}
"""


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["SF Pro Text", "Segoe UI", "Helvetica Neue", "Arial"])
    font.setPointSizeF(10.5)
    app.setFont(font)
    app.setStyleSheet(QSS)

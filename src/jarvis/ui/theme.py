"""Visual theme: palette, fonts and the app stylesheet (one place to restyle everything)."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

BG = "#03060c"
BG_2 = "#071120"
PANEL = "rgba(9, 22, 40, 0.78)"
PANEL_HOVER = "rgba(14, 34, 60, 0.85)"
BORDER = "rgba(58, 216, 255, 0.20)"
BORDER_STRONG = "rgba(58, 216, 255, 0.55)"
ACCENT = "#3ad8ff"
ACCENT_2 = "#1f7dff"
TEXT = "#d4ecff"
MUTED = "#6a86a6"
OK = "#3dffb0"
WARN = "#ffb547"
DANGER = "#ff4d5e"


def heading_family() -> str:
    families = set(QFontDatabase.families())
    for name in ("Bahnschrift", "Segoe UI Variable Display", "Segoe UI"):
        if name in families:
            return name
    return QApplication.font().family()


def body_family() -> str:
    families = set(QFontDatabase.families())
    for name in ("Segoe UI Variable Text", "Segoe UI"):
        if name in families:
            return name
    return QApplication.font().family()


def stylesheet() -> str:
    h = heading_family()
    return f"""
    QWidget {{ color: {TEXT}; font-family: "{body_family()}"; font-size: 10pt; }}
    QMainWindow, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{
        background: transparent; }}
    QToolTip {{ background: {BG_2}; color: {TEXT}; border: 1px solid {BORDER_STRONG}; }}

    /* header */
    QWidget#header {{ background: rgba(3, 9, 18, 0.85); border-bottom: 1px solid {BORDER}; }}
    QLabel#brand {{ font-family: "{h}"; font-size: 17pt; letter-spacing: 6px; color: {ACCENT}; }}
    QLabel#chip {{ font-family: "{h}"; font-size: 9pt; letter-spacing: 1px; color: {MUTED};
        border: 1px solid {BORDER}; border-radius: 10px; padding: 3px 10px; }}
    QLabel#chip[state="ok"] {{ color: {OK}; border-color: rgba(61,255,176,0.35); }}
    QLabel#chip[state="warn"] {{ color: {WARN}; border-color: rgba(255,181,71,0.45); }}
    QLabel#chip[state="bad"] {{ color: {DANGER}; border-color: rgba(255,77,94,0.55); }}
    QPushButton#alerts {{ font-family: "{h}"; font-size: 9pt; letter-spacing: 1px; color: {MUTED};
        border: 1px solid {BORDER}; border-radius: 10px; padding: 3px 12px; background: transparent; }}
    QPushButton#alerts:hover {{ color: {TEXT}; border-color: {BORDER_STRONG}; }}
    QPushButton#alerts[state="warn"] {{ color: {WARN}; border-color: rgba(255,181,71,0.55); }}
    QPushButton#alerts[state="bad"] {{ color: {DANGER}; border-color: rgba(255,77,94,0.65); }}
    QFrame#popup {{ background: {BG_2}; border: 1px solid {BORDER_STRONG}; border-radius: 10px; }}
    QLabel#clock {{ font-family: "{h}"; font-size: 13pt; letter-spacing: 2px; color: {TEXT}; }}

    /* navigation rail */
    QWidget#navRail {{ background: rgba(4, 12, 24, 0.82); border-right: 1px solid {BORDER}; }}
    QPushButton#navButton {{ font-family: "{h}"; font-size: 9.5pt; letter-spacing: 2px;
        text-align: left; padding: 9px 16px; border: none; border-left: 2px solid transparent;
        color: {MUTED}; background: transparent; }}
    QPushButton#navButton:hover {{ color: {TEXT}; background: rgba(58,216,255,0.06); }}
    QPushButton#navButton:checked {{ color: {ACCENT}; border-left: 2px solid {ACCENT};
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 rgba(58,216,255,0.16), stop:1 rgba(58,216,255,0.0)); }}
    QLabel#navGroup {{ font-family: "{h}"; font-size: 8pt; letter-spacing: 3px; color: #36506e;
        padding: 12px 16px 4px 18px; }}

    /* glass panels */
    QFrame#glass {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 10px; }}
    QLabel#panelTitle {{ font-family: "{h}"; font-size: 9pt; letter-spacing: 3px; color: {ACCENT};
        background: transparent; }}
    QLabel#pageTitle {{ font-family: "{h}"; font-size: 20pt; letter-spacing: 6px; color: {TEXT}; }}
    QLabel#muted {{ color: {MUTED}; background: transparent; }}
    QLabel#bigValue {{ font-family: "{h}"; font-size: 22pt; color: {TEXT}; background: transparent; }}

    QPushButton {{ font-family: "{h}"; letter-spacing: 1px; color: {TEXT};
        background: rgba(58,216,255,0.08); border: 1px solid {BORDER_STRONG}; border-radius: 6px;
        padding: 6px 14px; }}
    QPushButton:hover {{ background: rgba(58,216,255,0.18); }}
    QPushButton:checked {{ color: {BG}; background: {ACCENT}; border-color: {ACCENT}; }}
    QPushButton:pressed {{ background: rgba(58,216,255,0.28); }}
    QPushButton:disabled {{ color: {MUTED}; border-color: {BORDER}; background: transparent; }}
    QPushButton#danger {{ border-color: rgba(255,77,94,0.6); background: rgba(255,77,94,0.08); }}
    QPushButton#danger:hover {{ background: rgba(255,77,94,0.2); }}

    QTableView, QTreeView, QListView {{ background: transparent; border: none;
        gridline-color: rgba(58,216,255,0.08); selection-background-color: rgba(58,216,255,0.2);
        alternate-background-color: rgba(58,216,255,0.03); }}
    QTableView::item {{ border: none; padding: 2px 4px; }}
    QTableView::item:selected {{ background: rgba(58,216,255,0.18); color: {TEXT}; }}
    QHeaderView, QTableCornerButton::section {{ background: transparent; border: none; }}
    QHeaderView::section {{ background: transparent; color: {MUTED}; border: none;
        border-bottom: 1px solid {BORDER}; padding: 6px; font-family: "{h}"; letter-spacing: 1px; }}
    QFrame#bubbleUser {{ background: rgba(58,216,255,0.07); border: 1px solid {BORDER};
        border-radius: 10px; margin-left: 120px; }}
    QFrame#bubbleJarvis {{ background: rgba(3,10,20,0.55); border: 1px solid {BORDER_STRONG};
        border-left: 3px solid {ACCENT}; border-radius: 10px; margin-right: 60px; }}
    QPlainTextEdit {{ background: rgba(3,8,16,0.8); border: 1px solid {BORDER}; border-radius: 8px;
        padding: 6px 8px; selection-background-color: {ACCENT_2}; }}
    QPlainTextEdit:focus {{ border-color: {BORDER_STRONG}; }}
    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{ font-family: "{h}"; letter-spacing: 2px; color: {MUTED}; background: transparent;
        padding: 8px 16px; border: none; border-bottom: 2px solid transparent; }}
    QTabBar::tab:selected {{ color: {ACCENT}; border-bottom: 2px solid {ACCENT}; }}
    QTabBar::tab:hover {{ color: {TEXT}; }}
    QCheckBox {{ spacing: 8px; font-family: "{h}"; letter-spacing: 1px; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {BORDER_STRONG};
        border-radius: 4px; background: rgba(3,8,16,0.8); }}
    QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
    QLineEdit, QComboBox, QSpinBox {{ background: rgba(3,8,16,0.8); border: 1px solid {BORDER};
        border-radius: 6px; padding: 5px 8px; selection-background-color: {ACCENT_2}; }}
    QLineEdit:focus, QComboBox:focus {{ border-color: {BORDER_STRONG}; }}
    QProgressBar {{ background: rgba(58,216,255,0.07); border: 1px solid {BORDER};
        border-radius: 3px; max-height: 6px; min-height: 6px; text-align: right; }}
    QProgressBar::chunk {{ background: {ACCENT}; border-radius: 2px; }}
    QProgressBar[state="warn"]::chunk {{ background: {WARN}; }}
    QProgressBar[state="bad"]::chunk {{ background: {DANGER}; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: rgba(58,216,255,0.25); border-radius: 4px;
        min-height: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar:horizontal {{ height: 0; }}
    """


def apply_theme(app: QApplication) -> None:
    app.setFont(QFont(body_family(), 10))
    pal = app.palette()
    pal.setColor(QPalette.ColorRole.Highlight, QColor(58, 216, 255, 55))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(TEXT))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet())

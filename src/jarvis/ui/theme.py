"""Design system v2: tokens (colour, type, spacing, radii) and the app stylesheet.

Rules: solid dark surfaces (no glass), hairline borders, one accent used sparingly for state and
focus, sentence-case titles, a 4/8 px spacing grid. One place to restyle everything.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

# Surfaces, darkest to lightest.
BG = "#050a13"          # window
RAIL = "#07101d"        # nav rail, title bar
SURFACE = "#0a1626"     # cards
SURFACE_2 = "#0e1d32"   # inputs, raised controls
SURFACE_3 = "#13284a"   # hover
BORDER = "#132a47"      # hairlines
BORDER_STRONG = "#1d4677"
# Text.
TEXT = "#e7ecf3"
TEXT_2 = "#a7bbd4"
MUTED = "#5f7898"
# Accent: electric blue for primary actions, cyan for live state. Used sparingly.
ACCENT = "#3cc0ff"
ACCENT_2 = "#1f78f0"
ACCENT_SOFT = "rgba(60, 192, 255, 0.14)"
OK = "#3fcf8e"
WARN = "#f2b246"
DANGER = "#f0596c"
# Back-compat names used by older widgets.
BG_2 = SURFACE_2
PANEL = SURFACE

SPACE = 8
RADIUS = 8


def _pick(*names: str) -> str:
    families = set(QFontDatabase.families())
    for name in names:
        if name in families:
            return name
    return QApplication.font().family()


def heading_family() -> str:
    return _pick("Segoe UI Variable Display", "Segoe UI Semibold", "Segoe UI")


def body_family() -> str:
    return _pick("Segoe UI Variable Text", "Segoe UI")


def mono_family() -> str:
    return _pick("Cascadia Mono", "Consolas")


def stylesheet() -> str:
    h = heading_family()
    return f"""
    QWidget {{ color: {TEXT}; font-family: "{body_family()}"; font-size: 10pt; }}
    QMainWindow, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{
        background: transparent; }}
    QToolTip {{ background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER_STRONG};
        padding: 4px 6px; }}

    /* title bar */
    QWidget#header {{ background: {RAIL}; border-bottom: 1px solid {BORDER}; }}
    QLabel#brand {{ font-family: "{h}"; font-size: 13pt; font-weight: 600; letter-spacing: 3px;
        color: {TEXT}; }}
    QLabel#chip {{ font-size: 9pt; color: {TEXT_2}; background: {SURFACE};
        border: 1px solid {BORDER}; border-radius: 11px; padding: 3px 10px; }}
    QLabel#chip[state="ok"] {{ color: {OK}; }}
    QLabel#chip[state="warn"] {{ color: {WARN}; }}
    QLabel#chip[state="bad"] {{ color: {DANGER}; border-color: rgba(240,89,108,0.45); }}
    QPushButton#alerts {{ font-size: 9pt; color: {TEXT_2}; background: {SURFACE};
        border: 1px solid {BORDER}; border-radius: 11px; padding: 3px 12px; }}
    QPushButton#alerts:hover {{ color: {TEXT}; background: {SURFACE_3}; }}
    QPushButton#alerts[state="warn"] {{ color: {WARN}; }}
    QPushButton#alerts[state="bad"] {{ color: {DANGER}; border-color: rgba(240,89,108,0.45); }}
    QFrame#popup {{ background: {SURFACE}; border: 1px solid {BORDER_STRONG};
        border-radius: {RADIUS}px; }}
    QLabel#clock {{ font-family: "{h}"; font-size: 10.5pt; color: {TEXT_2}; }}

    /* navigation rail */
    QWidget#navRail {{ background: {RAIL}; border-right: 1px solid {BORDER}; }}
    QPushButton#navButton {{ font-size: 10pt; text-align: left; padding: 8px 12px;
        margin: 1px 10px; border: none; border-radius: 6px; color: {TEXT_2};
        background: transparent; }}
    QPushButton#navButton:hover {{ color: {TEXT}; background: {SURFACE_2}; }}
    QPushButton#navButton:checked {{ color: white; font-weight: 600;
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1f78f0, stop:1 #1660cc); }}
    QLabel#navGroup {{ font-size: 8pt; font-weight: 600; letter-spacing: 1.5px; color: {MUTED};
        padding: 14px 22px 4px 22px; }}

    /* cards */
    QFrame#glass {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0c1a2e, stop:1 {SURFACE}); border: 1px solid {BORDER_STRONG};
        border-radius: {RADIUS}px; }}
    QLabel#panelTitle {{ font-family: "{h}"; font-size: 11pt; font-weight: 600; color: {TEXT};
        background: transparent; }}
    QLabel#pageTitle {{ font-family: "{h}"; font-size: 18pt; font-weight: 600; color: {TEXT}; }}
    QLabel#muted {{ color: {MUTED}; background: transparent; }}
    QLabel#bigValue {{ font-family: "{h}"; font-size: 20pt; font-weight: 600; color: {TEXT};
        background: transparent; }}

    /* home */
    QLabel#heroTitle {{ font-family: "{h}"; font-size: 24pt; font-weight: 600;
        letter-spacing: 2px; color: {TEXT}; }}
    QLabel#heroState {{ font-family: "{h}"; font-size: 13pt; color: {ACCENT}; }}
    QLabel#heroQuote {{ font-size: 11pt; color: {TEXT}; }}
    QFrame#hairline {{ background: {BORDER}; border: none; }}
    QPushButton#segment {{ padding: 5px 14px; border-radius: 0; background: {SURFACE_2}; }}
    QPushButton#segment:checked {{ background: {ACCENT_SOFT}; border-color: {ACCENT};
        color: {TEXT}; }}
    QPushButton#link {{ background: transparent; border: none; color: {ACCENT}; padding: 2px 4px; }}
    QPushButton#link:hover {{ color: {TEXT}; }}
    QPushButton#quick {{ text-align: left; padding: 8px 14px; background: {SURFACE};
        border: 1px solid {BORDER_STRONG}; border-radius: {RADIUS}px; color: {TEXT}; }}
    QPushButton#quick:hover {{ background: {SURFACE_2}; border-color: {BORDER_STRONG}; }}
    QListWidget#activityList::item {{ padding: 6px 2px; border-bottom: 1px solid {BORDER}; }}

    /* buttons: secondary by default, #primary for the one main action, #danger */
    QPushButton {{ color: {TEXT}; background: {SURFACE_2}; border: 1px solid {BORDER_STRONG};
        border-radius: 6px; padding: 6px 14px; }}
    QPushButton:hover {{ background: {SURFACE_3}; }}
    QPushButton:pressed {{ background: {BORDER}; }}
    QPushButton:checked {{ color: {TEXT}; background: {ACCENT_SOFT}; border-color: {ACCENT}; }}
    QPushButton:disabled {{ color: {MUTED}; background: transparent; border-color: {BORDER}; }}
    QPushButton#primary {{ color: white; background: {ACCENT_2}; border-color: {ACCENT_2};
        font-weight: 600; }}
    QPushButton#primary:hover {{ background: #3b8cff; }}
    QPushButton#primary:disabled {{ color: {MUTED}; background: {SURFACE_2};
        border-color: {BORDER}; }}
    QPushButton#chipButton {{ font-size: 9pt; padding: 4px 10px; border-radius: 12px;
        color: {TEXT_2}; background: {SURFACE_2}; }}
    QPushButton#chipButton:hover {{ color: {TEXT}; border-color: {ACCENT}; }}
    QLineEdit#commandInput {{ font-size: 13pt; padding: 8px 10px; background: transparent;
        border: none; }}
    QListWidget#commandList {{ background: transparent; border: none; outline: none; }}
    QListWidget#commandList::item {{ padding: 6px 8px; border-radius: 8px; color: {TEXT_2}; }}
    QListWidget#commandList::item:selected {{ background: {ACCENT_SOFT}; color: {TEXT}; }}
    QLabel#bubbleReply {{ color: {TEXT}; font-size: 10.5pt; padding: 2px; }}
    QPushButton#danger {{ color: {DANGER}; border-color: rgba(240,89,108,0.45); }}
    QPushButton#danger:hover {{ background: rgba(240,89,108,0.12); }}

    QTableView, QTreeView, QListView {{ background: transparent; border: none;
        gridline-color: {BORDER}; selection-background-color: {ACCENT_SOFT};
        alternate-background-color: rgba(255,255,255,0.015); }}
    QTableView::item {{ border: none; border-bottom: 1px solid {BORDER}; padding: 4px 6px; }}
    QTableView::item:selected {{ background: {ACCENT_SOFT}; color: {TEXT}; }}
    QHeaderView, QTableCornerButton::section {{ background: transparent; border: none; }}
    QHeaderView::section {{ background: transparent; color: {MUTED}; border: none;
        border-bottom: 1px solid {BORDER_STRONG}; padding: 6px; font-size: 8.5pt;
        font-weight: 600; letter-spacing: 0.5px; }}

    QFrame#bubbleUser {{ background: {SURFACE_2}; border: 1px solid {BORDER};
        border-radius: 10px; margin-left: 120px; }}
    QFrame#bubbleJarvis {{ background: {SURFACE}; border: 1px solid {BORDER};
        border-left: 2px solid {ACCENT}; border-radius: 10px; margin-right: 60px; }}

    QPlainTextEdit, QTextEdit {{ background: {SURFACE_2}; border: 1px solid {BORDER};
        border-radius: 8px; padding: 6px 8px; selection-background-color: {ACCENT_2}; }}
    QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {ACCENT}; }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {SURFACE_2};
        border: 1px solid {BORDER}; border-radius: 6px; padding: 5px 8px;
        selection-background-color: {ACCENT_2}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {ACCENT}; }}
    QComboBox QAbstractItemView {{ background: {SURFACE_2}; border: 1px solid {BORDER_STRONG};
        selection-background-color: {ACCENT_SOFT}; }}

    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{ color: {TEXT_2}; background: transparent; padding: 8px 14px;
        border: none; border-bottom: 2px solid transparent; font-weight: 600; }}
    QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}
    QTabBar::tab:hover {{ color: {TEXT}; }}

    QCheckBox {{ spacing: 8px; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {BORDER_STRONG};
        border-radius: 4px; background: {SURFACE_2}; }}
    QCheckBox::indicator:checked {{ background: {ACCENT_2}; border-color: {ACCENT_2}; }}

    QProgressBar {{ background: {SURFACE_2}; border: none; border-radius: 3px;
        max-height: 6px; min-height: 6px; text-align: right; }}
    QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
    QProgressBar[state="warn"]::chunk {{ background: {WARN}; }}
    QProgressBar[state="bad"]::chunk {{ background: {DANGER}; }}

    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {BORDER_STRONG}; border-radius: 4px;
        min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: #3a4864; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar:horizontal {{ height: 0; }}
    """


def apply_theme(app: QApplication) -> None:
    app.setFont(QFont(body_family(), 10))
    pal = app.palette()
    pal.setColor(QPalette.ColorRole.Window, QColor(BG))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(69, 196, 255, 40))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(TEXT))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet())

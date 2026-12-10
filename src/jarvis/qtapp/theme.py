"""The Windows app's look for the native (Mac) app: deep red-black background, glowing red
frames with bracket corners, a framed side menu, bright red selected tab, glowing titles."""

from __future__ import annotations

import re

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

# Colour templates (same as the Windows app's Appearance): key, name, hue, intensity, background
TEMPLATES = [("crimson", "Crimson", 352, 1.0, 1.0), ("arc", "Arc Blue", 205, 1.0, 1.0),
             ("emerald", "Emerald", 148, 0.95, 0.6), ("gold", "Gold", 40, 1.0, 0.5),
             ("violet", "Violet", 278, 1.0, 0.8), ("ember", "Ember", 18, 1.1, 0.6),
             ("stealth", "Stealth", 205, 0.12, 0.3)]
BASE_HUE = 352  # the app is drawn in crimson; other themes turn every colour from there


def settings() -> QSettings:
    return QSettings("XotiicTech", "JARVIS")


def _load() -> tuple[str, float, float, float]:
    key = str(settings().value("theme", "crimson"))
    for k, _n, hue, sat, bg in TEMPLATES:
        if k == key:
            return k, float(hue), float(sat), float(bg)
    return "crimson", 352.0, 1.0, 1.0


THEME, HUE, SAT, BGSAT = _load()


def T(c: QColor) -> QColor:
    """A crimson colour in the chosen theme (crimson = unchanged)."""
    if THEME == "crimson":
        return QColor(c)
    h, s, v, a = c.hsvHueF(), c.hsvSaturationF(), c.valueF(), c.alphaF()
    h = (max(0.0, h) * 360 - BASE_HUE + HUE) % 360
    s = min(1.0, s * (BGSAT if v < 0.3 else SAT))
    return QColor.fromHsvF(h / 360, s, v, a)


def rgb(r: int, g: int, b: int, a: int = 255) -> QColor:
    return T(QColor(r, g, b, max(0, min(255, a))))


def _qss(text: str) -> str:
    """Every colour in a style sheet, turned into the chosen theme."""
    if THEME == "crimson":
        return text

    def hexc(m: re.Match[str]) -> str:
        return T(QColor(m.group(0))).name()

    def rgba(m: re.Match[str]) -> str:
        r, g, b, a = (int(x) for x in m.groups())
        c = T(QColor(r, g, b))
        return f"rgba({c.red()}, {c.green()}, {c.blue()}, {a})"

    text = re.sub(r"#[0-9a-fA-F]{6}\b", hexc, text)
    return re.sub(r"rgba\((\d+), (\d+), (\d+), (\d+)\)", rgba, text)


def set_theme(key: str) -> None:
    """Saves the theme; it loads when JARVIS restarts (like the Windows app)."""
    if key in {k for k, *_ in TEMPLATES}:
        settings().setValue("theme", key)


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

BG, PANEL_TOP, PANEL_BOTTOM, FRAME, GLOW, BRACKET = (T(c) for c in (BG, PANEL_TOP, PANEL_BOTTOM,
                                                                     FRAME, GLOW, BRACKET))
TEXT, TEXT2, MUTED, ACCENT = (T(QColor(c)).name() for c in (TEXT, TEXT2, MUTED, ACCENT))
QSS = _qss(QSS)


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["SF Pro Text", "Segoe UI", "Helvetica Neue", "Arial"])
    font.setPointSizeF(10.5)
    app.setFont(font)
    app.setStyleSheet(QSS)

"""The Windows app's look for the native (Mac) app: deep red-black background, glowing red
frames with bracket corners, a framed side menu, bright red selected tab, glowing titles."""

from __future__ import annotations

import colorsys
import re

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

# Colour templates (same as the Windows app's Appearance): key, name, hue, intensity, background
TEMPLATES = [("crimson", "Crimson", 352, 1.05, 0.12), ("arc", "Arc Blue", 205, 1.0, 1.0),
             ("emerald", "Emerald", 148, 0.95, 0.4), ("gold", "Gold", 40, 1.0, 0.3),
             ("violet", "Violet", 278, 1.0, 0.6), ("ember", "Ember", 18, 1.1, 0.3),
             ("stealth", "Stealth", 205, 0.12, 0.2)]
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


def W(c: QColor | str) -> QColor:
    """The Windows app's colour maths (Controls/Th.cs): it is drawn in arc blue and a theme moves
    every blue to its own hue; other colours (green OK, orange warnings, white) stay."""
    c = QColor(c)
    if abs(HUE - 205) < 0.5 and abs(SAT - 1) < 0.01 and abs(BGSAT - 1) < 0.01:
        return c
    h, s, v = colorsys.rgb_to_hsv(c.redF(), c.greenF(), c.blueF())
    h *= 360
    if h < 178 or h > 252 or s < 0.08:
        return c
    nh = (HUE + (h - 205) * 0.4 + 360) % 360
    ns = min(1.0, max(0.0, s * (BGSAT if v < 0.32 else SAT)))
    r, g, b = colorsys.hsv_to_rgb(nh / 360, ns, v)
    return QColor.fromRgbF(r, g, b, c.alphaF())


def q(c: QColor | str) -> str:
    """A Windows colour ("#AARRGGBB" or "#RRGGBB"), themed, for a style sheet."""
    t = W(c)
    return f"rgba({t.red()}, {t.green()}, {t.blue()}, {t.alpha()})"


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

# Windows colours (Themes/Theme.xaml), themed
W_BG, W_TEXT, W_TEXT2, W_MUTED = W("#02060F"), W("#F2F7FF"), W("#A9BEDD"), W("#6681A8")
W_ACCENT, W_GLOW, W_EDGE = W("#38B6FF"), W("#1E90FF"), W("#E02677E8")
W_ICON = W("#7FC8FF")
CPU, GPU, RAMC, DISK = W("#3DA5FF"), W("#33E07A"), W("#B266FF"), W("#38D8F0")
_C = [W(x).name() for x in ("#FFFFFF", "#E3EEFB", "#93AED2", "#D6E5F7")]
CHROME = (f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {_C[0]}, stop:0.45 {_C[1]}, "
          f"stop:0.56 {_C[2]}, stop:1 {_C[3]})")

QSS = f"""
* {{ color: {W_TEXT.name()}; font-size: 13px; }}
QWidget#root {{ background: transparent; }}
QLabel[muted="true"] {{ color: {W_TEXT2.name()}; font-size: 11.5px; }}
QLabel[faint="true"] {{ color: {W_MUTED.name()}; font-size: 11.5px; }}
QLabel[accent="true"] {{ color: {W_ACCENT.name()}; }}
QLabel[h="title"] {{ font-size: 28px; font-weight: 600; color: {CHROME}; }}
QLabel[h="subtitle"] {{ font-size: 13px; color: {W_TEXT2.name()}; }}
QLabel[h="panel"] {{ font-size: 15px; font-weight: 600; color: {W_TEXT.name()}; }}
QLabel[h="stat"] {{ font-size: 24px; font-weight: 600; color: #ffffff; }}
QLabel[h="caps"] {{ font-size: 10.5px; font-weight: 600; color: {W_ACCENT.name()}; }}
QPushButton {{ background: {q("#CC0A1A36")}; border: 1px solid {q("#E02677E8")};
  border-radius: 7px; padding: 7px 14px; color: {W_TEXT.name()}; }}
QPushButton:hover {{ border-color: {W_ACCENT.name()}; }}
QPushButton:pressed {{ background: {q("#CC123060")}; }}
QPushButton:disabled {{ color: {q("#73F2F7FF")}; border-color: {q("#702677E8")};
  background: {q("#660A1A36")}; }}
QPushButton[primary="true"] {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
  stop:0 {W("#2A8BFF").name()}, stop:1 {W("#1660D8").name()}); border-color: {q("#802E8BFF")};
  color: white; font-weight: 600; }}
QPushButton[nav="true"] {{ text-align: left; padding: 8px 12px; border: 1px solid transparent;
  background: transparent; border-radius: 6px; font-size: 13px; color: {W_TEXT2.name()}; }}
QPushButton[nav="true"]:hover {{ background: {q("#3315306A")}; color: {W_TEXT.name()}; }}
QPushButton[nav="true"]:checked {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
  stop:0 {W("#1F78F0").name()}, stop:1 {W("#1556C0").name()}); border-color: {q("#802E8BFF")};
  color: white; font-weight: 600; }}
QPushButton[chrome="true"] {{ background: transparent; border: none; border-radius: 5px;
  padding: 0; min-width: 44px; max-width: 44px; min-height: 34px; max-height: 34px; }}
QPushButton[chrome="true"]:hover {{ background: {q("#3315306A")}; }}
QPushButton[close="true"]:hover {{ background: #C42B3B; }}
QPushButton[link="true"] {{ background: transparent; border: none; padding: 0;
  color: {W_ACCENT.name()}; font-size: 12px; }}
QPushButton[link="true"]:hover {{ color: white; }}
QPushButton[tile="true"] {{ background: transparent; border: none; padding: 0; }}
QLineEdit, QPlainTextEdit, QTextEdit {{ background: {q("#CC050C1A")};
  border: 1px solid {q("#552E6BC0")}; border-radius: 7px; padding: 7px 9px; font-size: 13.5px;
  selection-background-color: {q("#991F78F0")}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {W_ACCENT.name()}; }}
QListWidget {{ background: {q("#CC050C1A")}; border: 1px solid {q("#552E6BC0")};
  border-radius: 7px; padding: 4px; }}
QListWidget::item {{ padding: 6px; border-radius: 6px; }}
QListWidget::item:selected {{ background: {q("#991F78F0")}; }}
QComboBox {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f0f0f0, stop:1 #e5e5e5);
  color: black; border: 1px solid #acacac; border-radius: 2px; padding: 5px 8px; }}
QComboBox:hover {{ border-color: #7eb4ea; }}
QComboBox QAbstractItemView {{ background: white; color: black;
  selection-background-color: #cce8ff; selection-color: black; border: 1px solid #acacac; }}
QComboBox QAbstractItemView::item {{ color: black; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 6px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {q("#552E6BC0")}; border-radius: 3px;
  min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 6px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {q("#552E6BC0")}; border-radius: 3px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page
  {{ height: 0; width: 0; background: none; }}
QSlider::groove:horizontal {{ height: 4px; background: {q("#552E6BC0")}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {W_ACCENT.name()}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {W_ACCENT.name()}; width: 10px; margin: -6px 0;
  border-radius: 3px; }}
QToolTip {{ background: {q("#F0081430")}; color: {W_TEXT.name()};
  border: 1px solid {q("#E02677E8")}; }}
QMenu {{ background: {q("#F0081430")}; border: 1px solid {q("#E02677E8")}; padding: 4px; }}
QMenu::item {{ padding: 6px 16px; border-radius: 4px; }}
QMenu::item:selected {{ background: {q("#991F78F0")}; }}
"""

BG, PANEL_TOP, PANEL_BOTTOM, FRAME, GLOW, BRACKET = (T(c) for c in (BG, PANEL_TOP, PANEL_BOTTOM,
                                                                     FRAME, GLOW, BRACKET))
TEXT, TEXT2, MUTED, ACCENT = (T(QColor(c)).name() for c in (TEXT, TEXT2, MUTED, ACCENT))


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["SF Pro Text", "Segoe UI Variable Text", "Segoe UI", "Helvetica Neue",
                      "Arial"])
    font.setPixelSize(13)
    app.setFont(font)
    from jarvis.qtapp.toggle import ToggleStyle

    app.setStyle(ToggleStyle("Fusion"))
    app.setStyleSheet(QSS)

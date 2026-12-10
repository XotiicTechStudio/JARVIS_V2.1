# ruff: noqa: E501  (icon path data)
"""Line icons for the Mac app, drawn to match the Windows app's (which uses a Windows-only icon
font). Each is a small hand-made 24x24 SVG; `pixmap`/`qicon` colour it in any colour."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_P = {
    "home": '<path d="M3.5 11 12 4l8.5 7"/><path d="M5.5 9.5V20h5v-5.5h3V20h5V9.5"/>',
    "chat": '<path d="M12 3.5a8.5 8.5 0 0 0-7.4 12.7L3.5 20.5l4.4-1.1A8.5 8.5 0 1 0 12 3.5z"/>'
            '<path d="M8.5 10.5h7M8.5 13.5h4.5"/>',
    "shield": '<path d="M12 3 4.5 6v5.5c0 4.6 3.1 8.2 7.5 9.5 4.4-1.3 7.5-4.9 7.5-9.5V6z"/>',
    "people": '<circle cx="9" cy="8.5" r="3.2"/><path d="M3 19.5c.4-3.4 2.9-5.5 6-5.5s5.6 2.1 6 5.5'
              '"/><circle cx="16.5" cy="9.5" r="2.6"/><path d="M16 14.2c2.8 0 4.6 1.9 5 4.8"/>',
    "tasks": '<path d="M3.5 6.5 5 8l2.5-3M3.5 12.5 5 14l2.5-3M3.5 18.5 5 20l2.5-3"/>'
             '<path d="M11 6.5h9.5M11 12.5h9.5M11 18.5h9.5"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/>',
    "discord": '<path d="M7 6.5c1.6-.8 3.3-1.2 5-1.2s3.4.4 5 1.2c1.7 2.6 2.6 5.6 2.5 9.3-1.4 1.1-3 '
               '1.9-4.7 2.4l-1-1.8m-3.6 0-1 1.8c-1.7-.5-3.3-1.3-4.7-2.4C4.4 12.1 5.3 9.1 7 6.5z"/>'
               '<circle cx="9.3" cy="12.3" r="1.2"/><circle cx="14.7" cy="12.3" r="1.2"/>',
    "bolt": '<path d="M13.5 2.5 5 13.5h6l-1 8 8.5-11h-6z"/>',
    "monitor": '<rect x="3" y="4" width="18" height="12.5" rx="1.5"/><path d="M8.5 20.5h7M12 16.5v4'
               '"/>',
    "folder": '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2.5h8.5A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1'
              '-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z"/>',
    "books": '<path d="M4 4.5h3v15H4zM8.5 4.5h3v15h-3z"/><path d="m13.5 5.3 2.9-.8 3.9 14.5-2.9.8z"/>',
    "history": '<path d="M4 12a8 8 0 1 0 2.4-5.7"/><path d="M4 4.5v3.8h3.8"/><path d="M12 8v4.3l3 '
               '1.9"/>',
    "gear": '<circle cx="12" cy="12" r="3"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4'
            'M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M5.5 18.5l1.7-1.7M16.8 7.2l1.7-1.7"/>'
            '<circle cx="12" cy="12" r="6.8"/>',
    "sync": '<path d="M19.5 9A8 8 0 0 0 5 7.5M4.5 15A8 8 0 0 0 19 16.5"/><path d="M5 3.5v4h4M19 '
            '20.5v-4h-4"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "send": '<path d="M3.5 4.5 21 12 3.5 19.5l2.5-7.5z"/><path d="M6 12h7"/>',
    "power": '<path d="M12 3v8"/><path d="M7 6.2a7.5 7.5 0 1 0 10 0"/>',
    "brain": '<path d="M9 4.5a3 3 0 0 0-3 3 3 3 0 0 0-1.5 5.3A3 3 0 0 0 7 17.5a3 3 0 0 0 5 1.5V6a3 '
             '3 0 0 0-3-1.5zM15 4.5a3 3 0 0 1 3 3 3 3 0 0 1 1.5 5.3 3 3 0 0 1-2.5 4.7 3 3 0 0 1-5 '
             '1.5"/>',
    "palette": '<path d="M12 3.5a8.5 8.5 0 1 0 0 17c1.2 0 1.6-1 1.1-1.9-.6-1-.1-2.3 1.2-2.3h2.2a3.5 '
               '3.5 0 0 0 3.5-3.6C20 7.3 16.4 3.5 12 3.5z"/><circle cx="7.8" cy="11" r="1"/>'
               '<circle cx="10.5" cy="7.5" r="1"/><circle cx="15" cy="8" r="1"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0'
            '-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "cloud": '<path d="M7 18.5a4.5 4.5 0 0 1-.6-9 6 6 0 0 1 11.5 1.5A4 4 0 0 1 17.5 18.5z"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12'
           ' 18v3"/>',
    "face": '<circle cx="12" cy="12" r="8.5"/><circle cx="9" cy="10.5" r=".8"/><circle cx="15" '
            'cy="10.5" r=".8"/><path d="M8.8 14.5c1.8 1.7 4.6 1.7 6.4 0"/>',
    "game": '<path d="M7 8h10a4 4 0 0 1 4 4.5l-.6 3.4a2.3 2.3 0 0 1-4 1L14.5 15h-5l-1.9 1.9a2.3 2.3 '
            '0 0 1-4-1L3 12.5A4 4 0 0 1 7 8z"/><path d="M7.5 10.5v3M6 12h3"/>',
    "robot": '<rect x="5" y="8" width="14" height="10.5" rx="2"/><path d="M12 4.5V8M9.5 12.5v1M14.5'
             ' 12.5v1M9.5 16h5"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "close": '<path d="m6 6 12 12M18 6 6 18"/>',
    "trash": '<path d="M4.5 6.5h15M9.5 6.5V4h5v2.5M6.5 6.5l1 13.5h9l1-13.5"/>',
    "refresh": '<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3"/><path d="M19.5 4v4h-4"/>',
    "dock": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="12" cy="12" r="3.5"/>',
    "min": '<path d="M5 12h14"/>',
    "max": '<rect x="5.5" y="5.5" width="13" height="13"/>',
    "restore": '<rect x="5.5" y="8.5" width="10" height="10"/><path d="M8.5 8.5v-3h10v10h-3"/>',
    "chip": '<rect x="6" y="6" width="12" height="12" rx="1.5"/><path d="M9 3v3M15 3v3M9 18v3M15 '
            '18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>',
    "approve": '<path d="M12 3 4.5 6v5.5c0 4.6 3.1 8.2 7.5 9.5 4.4-1.3 7.5-4.9 7.5-9.5V6z"/>'
               '<path d="m8.5 12 2.5 2.5 4.5-5"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.5v.5"/>',
    "warn": '<path d="M12 3.5 2.5 20h19z"/><path d="M12 10v4.5M12 17v.5"/>',
    "download": '<path d="M12 4v11M7 10.5l5 5 5-5M5 19.5h14"/>',
    "upload": '<path d="M12 15.5V4.5M7 9l5-5 5 5M5 19.5h14"/>',
    "edit": '<path d="M4.5 19.5 5.5 15 16 4.5l3.5 3.5L9 18.5z"/>',
    "star": '<path d="m12 3.5 2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.8-5.2 2.8 1-5.8-4.3-4.1 5.9-.9z"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "globe": '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.4 2.4 3.5 5.2 3.5 8.5s'
             '-1.1 6.1-3.5 8.5c-2.4-2.4-3.5-5.2-3.5-8.5s1.1-6.1 3.5-8.5z"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="10" rx="1.5"/><path d="M8 10.5V7.5a4 4 0 0 1 8'
            ' 0v3"/>',
    "play": '<path d="M7 4.5v15l12-7.5z"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="1"/>',
    "volume": '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4.5 4.5 0 0 1 0 6M18 6.5a'
              '8 8 0 0 1 0 11"/>',
    "chart": '<path d="M3.5 20.5h17"/><path d="M6.5 16.5v-5M11 16.5V7M15.5 16.5v-7M20 16.5V4.5"/>',
    "file": '<path d="M6 3.5h8l4 4v13H6z"/><path d="M14 3.5v4h4"/>',
    "bell": '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
}


def names() -> list[str]:
    return sorted(_P)


def _svg(name: str, color: str, width: float) -> bytes:
    body = _P.get(name, _P["info"])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
            f'stroke="{color}" stroke-width="{width}" stroke-linecap="round" '
            f'stroke-linejoin="round">{body}</svg>').encode()


@lru_cache(maxsize=512)
def pixmap(name: str, color: str = "#ffffff", size: int = 16, width: float = 1.7,
           ratio: float = 2.0) -> QPixmap:
    """The icon at `size` logical pixels (drawn at 2x so it's sharp on Retina screens)."""
    px = QPixmap(int(size * ratio), int(size * ratio))
    px.fill(Qt.GlobalColor.transparent)
    r = QSvgRenderer(QByteArray(_svg(name, QColor(color).name(), width)))
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p, QRectF(0, 0, px.width(), px.height()))
    p.end()
    px.setDevicePixelRatio(ratio)
    return px


def qicon(name: str, color: str = "#ffffff", on_color: str | None = None,
          size: int = 16) -> QIcon:
    """An icon; with `on_color` a checked button shows it in that colour (like the Windows nav)."""
    icon = QIcon()
    icon.addPixmap(pixmap(name, color, size), QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(pixmap(name, on_color or color, size), QIcon.Mode.Normal, QIcon.State.On)
    return icon


ICON_SIZE = QSize(16, 16)

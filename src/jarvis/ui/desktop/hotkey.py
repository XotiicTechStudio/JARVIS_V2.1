"""A system-wide hotkey (works while other apps have focus), via Windows RegisterHotKey.
On other systems, or if another app already owns the combination, it reports that instead of
failing."""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QByteArray, QObject, Signal
from PySide6.QtWidgets import QApplication

log = logging.getLogger(__name__)

MODS = {"ctrl": 0x0002, "alt": 0x0001, "shift": 0x0004, "win": 0x0008}
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
NAMED_KEYS = {"space": 0x20, "enter": 0x0D, "tab": 0x09, "home": 0x24, "end": 0x23,
              "insert": 0x2D, "pause": 0x13} | {f"f{i}": 0x6F + i for i in range(1, 13)}


def parse(text: str) -> tuple[int, int] | None:
    """'Ctrl+Alt+J' -> (modifier flags, virtual-key code). Needs at least one modifier (except
    F-keys) so a plain letter can never be stolen from every app."""
    parts = [p.strip().lower() for p in text.split("+") if p.strip()]
    if not parts:
        return None
    *mods, key = parts
    flags = 0
    for m in mods:
        if m not in MODS:
            return None
        flags |= MODS[m]
    if len(key) == 1 and key.isalnum():
        vk = ord(key.upper())
    elif key in NAMED_KEYS:
        vk = NAMED_KEYS[key]
    else:
        return None
    if flags == 0 and not key.startswith("f"):
        return None
    return flags, vk


class GlobalHotkey(QObject, QAbstractNativeEventFilter):
    activated = Signal()
    _next_id = 0xB000

    def __init__(self, parent: QObject | None = None) -> None:
        QObject.__init__(self, parent)
        QAbstractNativeEventFilter.__init__(self)
        GlobalHotkey._next_id += 1
        self.id = GlobalHotkey._next_id
        self.combo = ""
        self.registered = False
        self.error = ""
        self._installed = False

    def register(self, combo: str) -> bool:
        self.unregister()
        self.combo = combo
        if not combo:
            self.error = "off"
            return False
        parsed = parse(combo)
        if parsed is None:
            self.error = f"'{combo}' is not a valid shortcut"
            return False
        if sys.platform != "win32":
            self.error = "global shortcuts are only supported on Windows"
            return False
        flags, vk = parsed
        user32 = ctypes.windll.user32  # type: ignore[attr-defined,unused-ignore]
        if not user32.RegisterHotKey(None, self.id, flags | MOD_NOREPEAT, vk):
            self.error = f"{combo} is already used by another app"
            log.warning("hotkey %s unavailable", combo)
            return False
        if not self._installed:
            app = QApplication.instance()
            if app is not None:
                app.installNativeEventFilter(self)
                self._installed = True
        self.registered = True
        self.error = ""
        return True

    def unregister(self) -> None:
        if self.registered and sys.platform == "win32":
            ctypes.windll.user32.UnregisterHotKey(None, self.id)  # type: ignore[attr-defined,unused-ignore]
        self.registered = False

    def nativeEventFilter(self, event_type: QByteArray | bytes | bytearray | memoryview,
                          message: int) -> object:
        raw = event_type.data() if isinstance(event_type, QByteArray) else bytes(event_type)
        if self.registered and raw == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == self.id:
                self.activated.emit()
                return True, 0
        return False, 0

    def close(self) -> None:
        self.unregister()
        app = QApplication.instance()
        if self._installed and app is not None:
            app.removeNativeEventFilter(self)
            self._installed = False

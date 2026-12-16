"""The assistant's name in the Mac/Linux app, the same rule as the Windows app (Services/Brand.cs)
and the web panel: J.A.R.V.I.S. is the default and changes nothing; with another name every
"JARVIS" / "J.A.R.V.I.S." the user sees becomes it. Program names and paths keep "JARVIS"."""

from __future__ import annotations

import re
from typing import Any

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QAbstractButton, QApplication, QGroupBox, QLabel, QWidget

DEFAULT = "J.A.R.V.I.S."
_WORD = re.compile(r"(?<![\w\\/.-])JARVIS(?![\w\\/]|\.exe|\.app| Files| Build| Code|-Setup)")
_ACRONYM = re.compile(r"^([A-Za-z]\.)+[A-Za-z]?\.?$")
_VALID = re.compile(r"^[\w .'-]{1,30}$")


def short(display: str) -> str:
    s = display.strip()
    return s.replace(".", "").upper() if _ACRONYM.match(s) else s


def choice_label(text: str) -> bool:
    """Labels that name the original as a choice ("Keep J.A.R.V.I.S. (default)", "J.A.R.V.I.S.
    (the original)") stay as they are."""
    return "J.A.R.V.I.S. (" in text or text.startswith("Keep J.A.R.V.I.S.")


class Brand(QObject):
    """Installed once on the QApplication: renames each widget's text when it is shown."""

    def __init__(self, app: QApplication) -> None:
        super().__init__(app)
        from jarvis.qtapp.theme import settings

        saved = str(settings().value("assistant_name", DEFAULT) or DEFAULT)
        self.display = saved if _VALID.match(saved) else DEFAULT
        app.installEventFilter(self)

    @property
    def name(self) -> str:
        return short(self.display)

    def say(self, text: str) -> str:
        if self.display == DEFAULT or not text or "J" not in text or choice_label(text):
            return text
        return _WORD.sub(self.name, text.replace(DEFAULT, self.display))

    def set(self, display: str) -> None:
        """Saves the new name (from the engine's persona) and renames what is on screen."""
        from jarvis.qtapp.theme import settings

        display = (display or "").strip()
        if not _VALID.match(display) or display == self.display:
            return
        old_display, old_name = self.display, self.name
        self.display = display
        settings().setValue("assistant_name", display)
        for w in QApplication.allWidgets():
            self._swap(w, old_display, old_name)

    def _swap(self, w: QWidget, old_display: str, old_name: str) -> None:
        def sub(t: str) -> str:
            if choice_label(t):
                return t
            if old_display == DEFAULT:
                return self.say(t)
            t = t.replace(old_display, self.display)
            return re.sub(rf"\b{re.escape(old_name)}\b", self.name, t) if len(old_name) > 1 else t
        self._apply(w, sub)

    def _apply(self, w: Any, sub: Any) -> None:
        if isinstance(w, (QLabel, QAbstractButton)):
            t = w.text()
            if t and "\\" not in t and (n := sub(t)) != t:
                w.setText(n)
        elif isinstance(w, QGroupBox):
            t = w.title()
            if t and (n := sub(t)) != t:
                w.setTitle(n)
        if w.isWindow():
            t = w.windowTitle()
            if t and (n := sub(t)) != t:
                w.setWindowTitle(n)
        tip = w.toolTip()
        if tip and (n := sub(tip)) != tip:
            w.setToolTip(n)

    def eventFilter(self, obj: QObject, ev: QEvent) -> bool:  # noqa: N802 (Qt name)
        if self.display != DEFAULT and ev.type() == QEvent.Type.Show and isinstance(obj, QWidget):
            self._apply(obj, self.say)
            for child in obj.findChildren(QWidget):
                self._apply(child, self.say)
        return False

    def refresh_soon(self, root: QWidget) -> None:
        """For text a page sets after it is shown (data that arrives later)."""
        if self.display == DEFAULT:
            return

        def walk() -> None:
            for child in root.findChildren(QWidget):
                self._apply(child, self.say)
        QTimer.singleShot(600, walk)
        QTimer.singleShot(2500, walk)


_brand: Brand | None = None


def install(app: QApplication) -> Brand:
    global _brand
    _brand = Brand(app)
    return _brand


def get() -> Brand | None:
    return _brand

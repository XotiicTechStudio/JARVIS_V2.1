"""Qt widget hosting the QML presence view (reactor / hologram) with a transparent background."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtQuickWidgets import QQuickWidget
from PySide6.QtWidgets import QWidget

from jarvis.ui.avatar_geometry import avatar_buckets, silhouette_path
from jarvis.ui.presence_bridge import PresenceBridge

QML_DIR = Path(__file__).resolve().parent.parent / "qml"
MODES = ("reactor", "hologram")


class PresenceView(QQuickWidget):
    def __init__(self, bridge: PresenceBridge, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.bridge = bridge
        fmt = QSurfaceFormat()
        fmt.setSamples(4)
        self.setFormat(fmt)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setClearColor(Qt.GlobalColor.transparent)
        self.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
        ctx = self.rootContext()
        ctx.setContextProperty("presence", bridge)
        ctx.setContextProperty("avatarGeometry", list(avatar_buckets()))
        ctx.setContextProperty("avatarSilhouette", silhouette_path())
        self.setSource(QUrl.fromLocalFile(str(QML_DIR / "Presence.qml")))

    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            raise ValueError(f"unknown presence mode {mode!r}")
        root = self.rootObject()
        if root is not None:
            root.setProperty("mode", mode)

    def mode(self) -> str:
        root = self.rootObject()
        return str(root.property("mode")) if root is not None else ""

    def set_animated(self, on: bool) -> None:
        root = self.rootObject()
        if root is not None:
            root.setProperty("animate", on)

    def qml_errors(self) -> list[str]:
        return [e.toString() for e in self.errors()]

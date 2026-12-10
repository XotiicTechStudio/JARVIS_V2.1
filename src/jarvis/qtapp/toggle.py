"""Every checkbox drawn as the Windows app's toggle switch (a 38x20 track with a round knob)."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QProxyStyle, QStyle, QStyleOption, QWidget


class ToggleStyle(QProxyStyle):
    def pixelMetric(self, metric: QStyle.PixelMetric, option: Any = None,  # noqa: N802
                    widget: Any = None) -> int:
        if metric == QStyle.PixelMetric.PM_IndicatorWidth:
            return 38
        if metric == QStyle.PixelMetric.PM_IndicatorHeight:
            return 20
        if metric == QStyle.PixelMetric.PM_CheckBoxLabelSpacing:
            return 10
        return super().pixelMetric(metric, option, widget)

    def drawPrimitive(self, element: QStyle.PrimitiveElement, option: QStyleOption,  # noqa: N802
                      painter: QPainter, widget: QWidget | None = None) -> None:
        if element != QStyle.PrimitiveElement.PE_IndicatorCheckBox:
            super().drawPrimitive(element, option, painter, widget)
            return
        from jarvis.qtapp.theme import W

        on = bool(option.state & QStyle.StateFlag.State_On)
        enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
        r = QRectF(option.rect)
        track = QRectF(r.x() + 0.5, r.center().y() - 10, 37, 20)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not enabled:
            painter.setOpacity(0.45)
        if on:
            for w, a in ((7, 40), (4, 70)):  # soft glow
                c = W("#1E90FF")
                c.setAlpha(a)
                painter.setPen(QPen(c, w))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(track, 10, 10)
            g = QLinearGradient(track.topLeft(), track.bottomLeft())
            g.setColorAt(0, W("#2A8BFF"))
            g.setColorAt(1, W("#1660D8"))
            painter.setBrush(QBrush(g))
            painter.setPen(QPen(W("#FF4FC3FF"), 1))
        else:
            painter.setBrush(W("#33204A80"))
            painter.setPen(QPen(W("#802E6BC0"), 1))
        painter.drawRoundedRect(track, 10, 10)
        knob = 14
        x = track.right() - 3 - knob if on else track.left() + 3
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("white") if on else W("#8FA9CC"))
        painter.drawEllipse(QRectF(x, track.center().y() - knob / 2, knob, knob))
        painter.restore()

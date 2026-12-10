"""Memory: what JARVIS remembers, as a list (Windows layout) or as a live memory map: his core in
the middle, the topics his memories share around it, and every memory linked to its topics.
Everything shown comes from the saved notes (memory.map); nothing is invented."""

from __future__ import annotations

import math
import random
import time
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from jarvis.qtapp import icons
from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.pages import Page, button, clear
from jarvis.qtapp.theme import W_ACCENT, W, q
from jarvis.qtapp.widgets import Panel, empty_state, label

KIND_COLORS = {"fact": "#4FC3FF", "preference": "#2EE08A", "person": "#FFB347", "note": "#C792EA"}
SOURCE_TEXT = {"user": "you added it", "chat": "you said “remember”", "auto": "he learned it"}


class MemoryMap(QWidget):
    """The graph. Layout is computed once per data load (seeded, so it doesn't jump), then
    gently animated: the core pulses and signals travel along the links."""

    picked = Signal(object)  # the memory dict clicked, or None

    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumHeight(360)
        self.topics: list[dict[str, Any]] = []
        self.mems: list[dict[str, Any]] = []
        self.pos_t: dict[str, QPointF] = {}   # normalised -1..1
        self.pos_m: dict[int, QPointF] = {}
        self.hover: int | None = None
        self.sel: int | None = None
        self.hover_topic: str | None = None
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)

    def showEvent(self, e: Any) -> None:  # noqa: N802
        self._timer.start(33)
        super().showEvent(e)

    def hideEvent(self, e: Any) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(e)

    # --- layout ---------------------------------------------------------------------------
    def set_data(self, data: dict[str, Any]) -> None:
        self.topics = [t for t in data.get("topics") or [] if isinstance(t, dict)]
        self.mems = [m for m in data.get("memories") or [] if isinstance(m, dict)][:300]
        rnd = random.Random(7)  # noqa: S311 (layout only)
        n = max(1, len(self.topics))
        self.pos_t = {}
        for i, t in enumerate(self.topics):
            a = 2 * math.pi * i / n - math.pi / 2
            r = 0.42 if i % 2 == 0 else 0.55
            self.pos_t[t["key"]] = QPointF(math.cos(a) * r, math.sin(a) * r)
        self.pos_m = {}
        loose = [m for m in self.mems if not any(k in self.pos_t for k in m.get("topics", []))]
        spot = {int(m["id"]): i for i, m in enumerate(loose)}
        for m in self.mems:
            ts = [self.pos_t[k] for k in m.get("topics", []) if k in self.pos_t]
            if ts:  # between its topics, pushed outwards a little
                cx = sum(p.x() for p in ts) / len(ts)
                cy = sum(p.y() for p in ts) / len(ts)
                d = math.hypot(cx, cy) or 1.0
                out = 1.0 + 0.45 / max(1, len(ts))
                p = QPointF(cx / d * min(0.95, d * out) + rnd.uniform(-.09, .09),
                            cy / d * min(0.95, d * out) + rnd.uniform(-.09, .09))
            else:  # no shared topic: spread around the outer ring
                a = 2 * math.pi * spot[int(m["id"])] / max(1, len(loose)) + rnd.uniform(-.05, .05)
                r = rnd.uniform(0.8, 0.96)
                p = QPointF(math.cos(a) * r, math.sin(a) * r)
            self.pos_m[int(m["id"])] = p
        self._relax()
        self.update()

    def _relax(self) -> None:
        """A few passes pushing memory dots apart so they don't sit on top of each other."""
        ids = list(self.pos_m)
        for _ in range(30):
            for i, a in enumerate(ids):
                pa = self.pos_m[a]
                dx = dy = 0.0
                for b in ids[i + 1:]:
                    pb = self.pos_m[b]
                    vx, vy = pa.x() - pb.x(), pa.y() - pb.y()
                    d2 = vx * vx + vy * vy
                    if d2 < 0.006:
                        f = (0.006 - d2) * 4
                        dx, dy = dx + vx * f + 0.001, dy + vy * f
                        self.pos_m[b] = QPointF(pb.x() - vx * f, pb.y() - vy * f)
                x, y = pa.x() + dx, pa.y() + dy
                r = math.hypot(x, y)
                if r > 0.97:
                    x, y = x / r * 0.97, y / r * 0.97
                self.pos_m[a] = QPointF(x, y)

    # --- geometry -------------------------------------------------------------------------
    def _to_px(self, p: QPointF) -> QPointF:
        """-1..1 to pixels: an ellipse that uses the panel's width (it's wider than tall)."""
        w, h = self.width(), self.height() - 22  # room for the legend
        sy = h * 0.46
        sx = min(w * 0.47, sy * 2.1)
        return QPointF(w / 2 + p.x() * sx, h / 2 + p.y() * sy)

    def _hit(self, pt: QPointF) -> tuple[int | None, str | None]:
        best, bd = None, 14.0 ** 2
        for mid, p in self.pos_m.items():
            c = self._to_px(p)
            d = (c.x() - pt.x()) ** 2 + (c.y() - pt.y()) ** 2
            if d < bd:
                best, bd = mid, d
        if best is not None:
            return best, None
        for key, p in self.pos_t.items():
            c = self._to_px(p)
            if (c.x() - pt.x()) ** 2 + (c.y() - pt.y()) ** 2 < 22 ** 2:
                return None, key
        return None, None

    def mouseMoveEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        self.hover, self.hover_topic = self._hit(e.position())
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.hover is not None
                       else Qt.CursorShape.ArrowCursor)
        self.setToolTip(next((m["text"] for m in self.mems if m["id"] == self.hover), ""))

    def mousePressEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        mid, key = self._hit(e.position())
        self.sel = mid
        self.picked.emit(next((m for m in self.mems if m["id"] == mid), None))
        if key is not None:
            self.hover_topic = key

    # --- drawing --------------------------------------------------------------------------
    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = time.monotonic() - self._t0
        acc = W_ACCENT
        center = self._to_px(QPointF(0, 0))
        focus = self.hover if self.hover is not None else self.sel
        focus_topics = set(next((m.get("topics", []) for m in self.mems if m["id"] == focus),
                                []))
        if self.hover_topic:
            focus_topics.add(self.hover_topic)

        # faint orbit rings
        for r in (0.42, 0.55, 0.86):
            rp = self._to_px(QPointF(r, 0)).x() - center.x()
            ry = self._to_px(QPointF(0, r)).y() - center.y()
            p.setPen(QPen(QColor(acc.red(), acc.green(), acc.blue(), 26), 1, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(center, rp, ry)

        # core -> topic spokes
        for key, tp in self.pos_t.items():
            c = self._to_px(tp)
            lit = key in focus_topics
            p.setPen(QPen(QColor(acc.red(), acc.green(), acc.blue(), 120 if lit else 45),
                          1.6 if lit else 1))
            p.drawLine(center, c)

        # memory -> topic links (and a travelling signal on each)
        for m in self.mems:
            mid = int(m["id"])
            mp = self._to_px(self.pos_m.get(mid, QPointF()))
            col = QColor(KIND_COLORS.get(str(m.get("kind")), "#4FC3FF"))
            for k in m.get("topics", []):
                if k not in self.pos_t:
                    continue
                tp = self._to_px(self.pos_t[k])
                lit = mid == focus or k == self.hover_topic
                col.setAlpha(170 if lit else 40)
                p.setPen(QPen(col, 1.4 if lit else 0.8))
                p.drawLine(mp, tp)
                ph = (t * 0.35 + (mid * 0.137) % 1.0) % 1.0
                dot = QPointF(tp.x() + (mp.x() - tp.x()) * ph, tp.y() + (mp.y() - tp.y()) * ph)
                col.setAlpha(200 if lit else 90)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                p.drawEllipse(dot, 1.6, 1.6)

        # the core
        pulse = 0.5 + 0.5 * math.sin(t * 2.0)
        g = QRadialGradient(center, 46 + 6 * pulse)
        g.setColorAt(0, QColor(255, 255, 255, 230))
        g.setColorAt(0.25, QColor(acc.red(), acc.green(), acc.blue(), 220))
        g.setColorAt(1, QColor(acc.red(), acc.green(), acc.blue(), 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(center, 46 + 6 * pulse, 46 + 6 * pulse)
        p.setPen(QPen(QColor(acc.red(), acc.green(), acc.blue(), 200), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(center, 22, 22)
        f = QFont(self.font())
        f.setPixelSize(10)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("white"))
        p.drawText(QRectF(center.x() - 40, center.y() - 7, 80, 14),
                   Qt.AlignmentFlag.AlignCenter, "JARVIS")

        # topics
        f.setPixelSize(11)
        p.setFont(f)
        for tpc in self.topics:
            key = tpc["key"]
            c = self._to_px(self.pos_t[key])
            lit = key in focus_topics
            rr = 5 + min(7, int(tpc.get("count", 1)))
            p.setPen(QPen(QColor(acc.red(), acc.green(), acc.blue(), 255 if lit else 170), 1.4))
            p.setBrush(QColor(10, 14, 24, 230))
            p.drawEllipse(c, rr, rr)
            label_text = str(tpc["name"])
            fm = p.fontMetrics()
            tw = fm.horizontalAdvance(label_text) + 12
            box = QRectF(c.x() - tw / 2, c.y() + rr + 3, tw, 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 150 if lit else 110))
            p.drawRoundedRect(box, 8, 8)
            p.setPen(QColor(255, 255, 255, 255 if lit else 190))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, label_text)

        # memories
        for m in self.mems:
            mid = int(m["id"])
            c = self._to_px(self.pos_m.get(mid, QPointF()))
            col = QColor(KIND_COLORS.get(str(m.get("kind")), "#4FC3FF"))
            big = mid == focus
            r = 6.5 if big else 4.2
            if big or m.get("pinned"):
                halo = QColor(col)
                halo.setAlpha(70)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(halo)
                p.drawEllipse(c, r + 5, r + 5)
            p.setPen(QPen(QColor(255, 255, 255, 220 if big else 90), 1))
            p.setBrush(col)
            p.drawEllipse(c, r, r)

        # legend
        f.setPixelSize(11)
        f.setBold(False)
        p.setFont(f)
        x = 10.0
        for k, hexc in KIND_COLORS.items():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(hexc))
            p.drawEllipse(QPointF(x + 5, self.height() - 12), 4, 4)
            p.setPen(QColor(255, 255, 255, 170))
            p.drawText(QPointF(x + 13, self.height() - 8), k)
            x += 26 + p.fontMetrics().horizontalAdvance(k)
        p.end()


class MemoryPage(Page):
    title = "Memory"
    subtitle = "What JARVIS remembers about you. Pinned notes go into every conversation."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        top = QHBoxLayout()
        top.setContentsMargins(10, 0, 10, 4)
        top.setSpacing(12)
        self.add = QLineEdit()
        self.add.setPlaceholderText("Something JARVIS should remember…")
        self.add.setMaxLength(500)
        self.add.setMinimumHeight(36)
        self.add.returnPressed.connect(self._add)
        self.pin = QCheckBox("Pin (always remembered)")
        add_btn = button("Remember", True)
        add_btn.setIcon(icons.qicon("plus", "#ffffff", size=12))
        add_btn.setMinimumHeight(36)
        add_btn.clicked.connect(self._add)
        top.addWidget(self.add, 1)
        top.addWidget(self.pin)
        top.addWidget(add_btn)
        self.content.addLayout(top)

        right = QWidget()
        rl = QHBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        self.list_btn, self.map_btn = self._seg("List", "file"), self._seg("Map", "brain")
        self.list_btn.clicked.connect(lambda: self._view(0))
        self.map_btn.clicked.connect(lambda: self._view(1))
        rl.addWidget(self.list_btn)
        rl.addWidget(self.map_btn)
        rl.addSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search memories…")
        self.search.setFixedWidth(220)
        self._t = QTimer(self)
        self._t.setSingleShot(True)
        self._t.timeout.connect(self.shown)
        self.search.textChanged.connect(lambda: self._t.start(250))
        rl.addWidget(self.search)
        p = Panel("Memories", right=right)
        self.stack = QStackedWidget()
        # list view
        self.list = QVBoxLayout()
        self.list.setSpacing(6)
        self.list.setContentsMargins(0, 0, 6, 0)
        inner = QWidget()
        inner.setLayout(self.list)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(inner)
        self.stack.addWidget(scroll)
        # map view
        mapw = QWidget()
        ml = QVBoxLayout(mapw)
        ml.setContentsMargins(0, 0, 0, 0)
        self.map = MemoryMap()
        self.map.picked.connect(self._picked)
        ml.addWidget(self.map, 1)
        self.detail = label("Click a dot to see that memory. Lines join memories to the topics "
                            "they share.", muted=True)
        self.del_btn = button("Forget this")
        self.del_btn.setVisible(False)
        self.del_btn.clicked.connect(lambda: self._delete(self._sel))
        dl = QHBoxLayout()
        dl.addWidget(self.detail, 1)
        dl.addWidget(self.del_btn)
        ml.addLayout(dl)
        self.stack.addWidget(mapw)
        p.body.addWidget(self.stack, 1)
        self.content.addWidget(p, 1)
        self._sel: Any = None
        self._view(0)

    def _seg(self, text: str, icon: str) -> QPushButton:
        b = button(text)
        b.setCheckable(True)
        b.setIcon(icons.qicon(icon, W_ACCENT.name(), "#ffffff", size=13))
        return b

    def _view(self, i: int) -> None:
        self.stack.setCurrentIndex(i)
        self.list_btn.setChecked(i == 0)
        self.map_btn.setChecked(i == 1)
        on = f"background: {q('#CC1550B8')}; color: white;"
        self.list_btn.setStyleSheet(on if i == 0 else "")
        self.map_btn.setStyleSheet(on if i == 1 else "")
        self.search.setVisible(i == 0)
        self.shown()

    def shown(self) -> None:
        if self.stack.currentIndex() == 1:
            self.bridge.call("memory.map", done=self._show_map)
        else:
            self.bridge.call("memory.search", {"query": self.search.text().strip()},
                             done=self._show)

    def _show_map(self, r: Any, e: str | None) -> None:
        if e:
            self.detail.setText("Could not load the map: " + e)
            return
        if isinstance(r, dict):
            self.map.set_data(r)
            n = len(r.get("memories") or [])
            self.detail.setText(f"{n} memories, {len(r.get('topics') or [])} topics. Click a "
                                "dot to see that memory." if n else
                                "Nothing remembered yet: the map grows as he learns about you.")
            self.del_btn.setVisible(False)

    def _picked(self, m: Any) -> None:
        self._sel = m.get("id") if isinstance(m, dict) else None
        self.del_btn.setVisible(self._sel is not None)
        if isinstance(m, dict):
            pin = "Pinned. " if m.get("pinned") else ""
            self.detail.setText(f"{m.get('text')}\n{pin}{str(m.get('kind')).capitalize()}, "
                                f"{SOURCE_TEXT.get(str(m.get('source')), '')}.")

    def _show(self, r: Any, e: str | None) -> None:
        clear(self.list)
        if e or not r:
            self.list.addStretch(1)
            if e:
                self.list.addWidget(label(e, muted=True))
            elif self.search.text().strip():
                self.list.addWidget(empty_state("search", "Nothing found",
                                                "No memory matches that search."))
            else:
                self.list.addWidget(empty_state(
                    "books", "Nothing remembered yet", "Add a note above, or tell JARVIS in "
                    "chat: “remember that I prefer short answers”."))
            self.list.addStretch(2)
            return
        for m in r:
            self.list.addWidget(self._row(m))
        self.list.addStretch(1)

    def _row(self, m: dict[str, Any]) -> QWidget:
        w = QWidget()
        w.setObjectName("mem")
        col = KIND_COLORS.get(str(m.get("kind")), "#4FC3FF")
        w.setStyleSheet(f"QWidget#mem {{ background: {q('#E0060E1E')}; border: 1px solid "
                        f"{q('#802677E8')}; border-left: 3px solid {col}; border-radius: 6px; }}"
                        " QLabel { background: transparent; border: none; }")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(12, 8, 8, 8)
        text = QVBoxLayout()
        text.setSpacing(1)
        t = label(str(m.get("text", "")))
        text.addWidget(t)
        meta = f"{str(m.get('kind', '')).capitalize()} · " \
               f"{SOURCE_TEXT.get(str(m.get('source')), '')}"
        mm = label(("📌 Pinned · " if m.get("pinned") else "") + meta, muted=True)
        mm.setStyleSheet("font-size: 11px;")
        text.addWidget(mm)
        lay.addLayout(text, 1)
        d = button("Delete")
        d.setIcon(icons.qicon("trash", W("#FF5A6E").name(), size=12))
        mid = m.get("id")
        d.clicked.connect(lambda _=False, i=mid: self._delete(i))
        lay.addWidget(d, 0, Qt.AlignmentFlag.AlignVCenter)
        return w

    def _delete(self, mid: Any) -> None:
        if mid is None or QMessageBox.question(self, "JARVIS", "Delete this memory?") != \
                QMessageBox.StandardButton.Yes:
            return
        self.bridge.call("memory.delete", {"id": mid},
                         done=lambda r, e: self.toast(e) if e else self.shown())

    def _add(self) -> None:
        text = self.add.text().strip()
        if not text:
            return

        def added(r: Any, e: str | None) -> None:
            if e:
                self.toast(e)
                return
            self.add.clear()
            self.pin.setChecked(False)
            self.shown()

        self.bridge.call("memory.add", {"text": text, "pinned": self.pin.isChecked()},
                         done=added)

"""The native app's pages. Each one asks the engine for its data through the bridge and shows
it with the Windows app's look. Text from the engine is always shown as plain text."""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.widgets import Panel, label

STATE_TEXT = {"listening": "Listening for his name", "awake": "Yes?", "hearing": "Hearing you…",
              "follow": "Still listening…", "thinking": "Thinking…", "speaking": "Speaking",
              "off": "Voice off", "error": "Microphone problem", "idle": ""}


def button(text: str, primary: bool = False, tip: str = "") -> QPushButton:
    b = QPushButton(text)
    if primary:
        b.setProperty("primary", True)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def row(*widgets: QWidget, stretch: bool = True) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(8)
    for w in widgets:
        lay.addWidget(w)
    if stretch:
        lay.addStretch(1)
    return lay


def clear(lay: Any) -> None:
    while lay.count():
        item = lay.takeAt(0)
        if item.widget() is not None:
            item.widget().deleteLater()
        elif item.layout() is not None:
            clear(item.layout())


def pct(v: Any) -> str:
    return f"{round(v)}%" if isinstance(v, (int, float)) else "–"


class Page(QWidget):
    """A page: big glowing title, a subtitle, then its content in `.content`."""

    title = ""
    subtitle = ""

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__()
        self.bridge = bridge
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        if self.title:  # the Windows page header: big chrome title, subtitle under it
            head = QVBoxLayout()
            head.setContentsMargins(12, 8, 0, 4)
            head.setSpacing(0)
            head.addWidget(label(self.title, "title", wrap=False))
            if self.subtitle:
                head.addWidget(label(self.subtitle, "subtitle", wrap=False))
            outer.addLayout(head)
        self.content = QVBoxLayout()
        self.content.setSpacing(2)
        outer.addLayout(self.content, 1)
        bridge.got.connect(self.on_event)

    def shown(self) -> None:
        """Called each time the page is opened."""

    def on_event(self, name: str, data: Any) -> None:
        """Engine events (all pages get them)."""

    def toast(self, text: str) -> None:
        w = self.window()
        if hasattr(w, "toast"):
            w.toast(text)


# ---------------------------------------------------------------------------------- home
# ---------------------------------------------------------------------------------- chat
# ---------------------------------------------------------------------------------- approvals
class ApprovalsPage(Page):
    title = "Approvals"
    subtitle = "Things JARVIS wants to do that need your OK. He can't approve them himself."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        self.panel = Panel("Waiting for you")
        self.items = QVBoxLayout()
        self.panel.body.addLayout(self.items)
        self.content.addWidget(self.panel)
        self.content.addStretch(1)

    def shown(self) -> None:
        self.bridge.call("approvals.pending", done=self._show)

    def _show(self, r: Any, e: str | None) -> None:
        clear(self.items)
        if e:
            self.items.addWidget(label(e, muted=True))
            return
        if not r:
            self.items.addWidget(label("Nothing waiting.", muted=True))
            return
        for a in r:
            card = Panel(f"{a.get('risk', '')} risk · {a.get('requester', '')}")
            card.body.addWidget(label(str(a.get("summary") or a.get("action", ""))))
            card.body.addWidget(label(json.dumps(a.get("details") or {}, indent=1)[:600],
                                      muted=True))
            yes, no = button("Approve", True), button("Deny")
            aid = a.get("id")
            yes.clicked.connect(lambda _=False, i=aid: self._decide(i, True))
            no.clicked.connect(lambda _=False, i=aid: self._decide(i, False))
            card.body.addLayout(row(yes, no))
            self.items.addWidget(card)

    def _decide(self, aid: Any, ok: bool) -> None:
        def done(r: Any, e: str | None) -> None:
            if e:
                self.toast(e)
            self.shown()

        self.bridge.call("approvals.decide", {"approval_id": aid, "approve": ok}, done=done)

    def on_event(self, name: str, d: Any) -> None:
        if name in ("approvals", "approval.needed") and self.isVisible():
            self.shown()


# ---------------------------------------------------------------------------------- memory
class MemoryPage(Page):
    title = "Memory"
    subtitle = "What JARVIS remembers about you. Only lasting facts are kept."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        p = Panel("Notes")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search memory…")
        self._t = QTimer(self)
        self._t.setSingleShot(True)
        self._t.timeout.connect(self.shown)
        self.search.textChanged.connect(lambda: self._t.start(250))
        self.add = QLineEdit()
        self.add.setPlaceholderText("Add a note for him to remember…")
        self.add.returnPressed.connect(self._add)
        add_btn = button("Remember", True)
        add_btn.clicked.connect(self._add)
        p.body.addWidget(self.search)
        p.body.addLayout(row(self.add, add_btn, stretch=False))
        self.list = QVBoxLayout()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner.setLayout(self.list)
        scroll.setWidget(inner)
        p.body.addWidget(scroll, 1)
        self.content.addWidget(p, 1)

    def shown(self) -> None:
        self.bridge.call("memory.search", {"query": self.search.text().strip()},
                         done=self._show)

    def _show(self, r: Any, e: str | None) -> None:
        clear(self.list)
        if e or not r:
            self.list.addWidget(label(e or "Nothing found.", muted=True))
            self.list.addStretch(1)
            return
        for m in r:
            text = ("📌 " if m.get("pinned") else "") + str(m.get("text", ""))
            mid = m.get("id")
            d = button("Delete")
            d.clicked.connect(lambda _=False, i=mid: self._delete(i))
            lab = label(text)
            lab.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            self.list.addLayout(row(lab, d, stretch=False))
        self.list.addStretch(1)

    def _delete(self, mid: Any) -> None:
        if QMessageBox.question(self, "JARVIS", "Delete this memory?") != \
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
            self.shown()

        self.bridge.call("memory.add", {"text": text}, done=added)


# ---------------------------------------------------------------------------------- setup
class SetupPage(Page):
    title = "Setup Guide"
    subtitle = "Three things get JARVIS fully running. Every download asks you first."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        self.steps = QVBoxLayout()
        self.content.addLayout(self.steps)
        self.content.addStretch(1)
        self.scan: dict[str, Any] = {}
        self.voice_ok = False
        self.progress = label("", muted=True)

    def shown(self) -> None:
        def got(r: Any, e: str | None) -> None:
            self.scan = r if isinstance(r, dict) else {}
            self.bridge.call("voice.status", done=lambda v, e2: self._show(v, e or e2))

        self.bridge.call("setup.scan", done=got)

    def _show(self, v: Any, e: str | None) -> None:
        clear(self.steps)
        if e:
            self.steps.addWidget(label(e, muted=True))
            return
        o = self.scan.get("ollama") or {}
        installed = self.scan.get("installed") or []
        best = self.scan.get("best") or {}
        self.voice_ok = all(((v or {}).get("files") or {}).values()) if isinstance(v, dict) \
            else False

        s1 = Panel("1  Ollama: runs his AI brain")
        if o.get("online"):
            s1.body.addWidget(label(f"✓ Running (version {o.get('version', '?')})."))
        elif o.get("installed"):
            b = button("Start Ollama", True)
            b.clicked.connect(lambda: self.bridge.call("ollama.start", done=lambda r, e:
                                                       QTimer.singleShot(4000, self.shown)))
            s1.body.addWidget(label("Installed but not running."))
            s1.body.addLayout(row(b))
        else:
            b = button("Get Ollama", True, "Opens Ollama's official download page")
            b.clicked.connect(lambda: self.bridge.call("setup.get_ollama"))
            again = button("Check again")
            again.clicked.connect(self.shown)
            s1.body.addWidget(label("Not installed. Get it from its official page, open it once, "
                                    "then press Check again."))
            s1.body.addLayout(row(b, again))
        self.steps.addWidget(s1)

        s2 = Panel("2  AI brain: the model he thinks with")
        if installed:
            s2.body.addWidget(label("✓ Installed: " + ", ".join(map(str, installed))))
        elif not o.get("online"):
            s2.body.addWidget(label("Do step 1 first.", muted=True))
        elif best:
            b = button(f"Download {best.get('name')}", True)
            b.clicked.connect(lambda: self._pull(best))
            s2.body.addWidget(label(f"Recommended for this computer: {best.get('name')} "
                                    f"(about {best.get('size_gb')} GB)."))
            s2.body.addLayout(row(b))
        self.steps.addWidget(s2)

        s3 = Panel("3  Voice files: wake word, hearing and his voice (about 200 MB)")
        if self.voice_ok:
            s3.body.addWidget(label("✓ All voice files are here."))
        else:
            b = button("Download", True)
            b.clicked.connect(self._voice)
            s3.body.addLayout(row(b))
        self.steps.addWidget(s3)
        self.steps.addWidget(self.progress)

    def _pull(self, best: dict[str, Any]) -> None:
        if QMessageBox.question(self, "JARVIS", f"Download {best.get('name')}? It is about "
                                f"{best.get('size_gb')} GB.") != QMessageBox.StandardButton.Yes:
            return
        self.bridge.call("models.pull", {"name": best.get("name")})
        self.progress.setText("Starting the download…")

    def _voice(self) -> None:
        if QMessageBox.question(self, "JARVIS", "Download the voice files (about 200 MB)?") \
                != QMessageBox.StandardButton.Yes:
            return
        self.bridge.call("voice.download")
        self.progress.setText("Starting the download…")

    def on_event(self, name: str, d: Any) -> None:
        if not isinstance(d, dict):
            return
        if name == "pull.progress":
            f = d.get("fraction")
            self.progress.setText(f"{d.get('status', '')} {round(f * 100)}%" if f
                                  else str(d.get("status", "")))
        elif name == "pull.done":
            self.progress.setText("Brain downloaded.")
            self.bridge.call("models.set", {"name": d.get("name")})
            self.shown()
        elif name in ("pull.error",):
            self.progress.setText("Failed: " + str(d.get("message", "")))
        elif name == "voice.download":
            if d.get("finished"):
                self.progress.setText("Voice files downloaded.")
                self.shown()
            elif d.get("error"):
                self.progress.setText("Failed: " + str(d.get("error")))
            elif d.get("total"):
                self.progress.setText(f"{d.get('file', '')} "
                                      f"{round(100 * d.get('done', 0) / d['total'])}%")

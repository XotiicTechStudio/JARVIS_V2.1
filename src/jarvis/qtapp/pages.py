"""The native app's pages. Each one asks the engine for its data through the bridge and shows
it with the Windows app's look. Text from the engine is always shown as plain text."""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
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
class ChatPage(Page):
    title = "Chat"
    subtitle = "Talk to JARVIS. Everything stays on this computer."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        lay = QHBoxLayout()
        left = Panel("Conversations")
        self.new = button("New chat", True)
        self.new.clicked.connect(self._new)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.itemClicked.connect(lambda it: self.open(int(it.data(Qt.ItemDataRole.UserRole))))
        left.body.addWidget(self.new)
        left.body.addWidget(self.list, 1)
        left.setFixedWidth(260)
        lay.addWidget(left)
        right = Panel()
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        right.body.addWidget(self.log, 1)
        self.handoff = button("Send to my other PC",
                              tip="Carry on this chat on your linked PC (Settings > Linked PCs)")
        self.handoff.clicked.connect(self._handoff)
        right.body.addLayout(row(self.handoff))
        self.input = QLineEdit()
        self.input.setPlaceholderText("Message JARVIS…  (Enter to send)")
        self.input.returnPressed.connect(self.send)
        self.send_btn = button("Send", True)
        self.send_btn.clicked.connect(self.send)
        right.body.addLayout(row(self.input, self.send_btn, stretch=False))
        lay.addWidget(right, 1)
        self.content.addLayout(lay, 1)
        self.cid: int | None = None
        self._rid = 0
        self._answer = ""
        self._base = ""

    def shown(self) -> None:
        self.reload()

    def reload(self) -> None:
        def show(r: Any, e: str | None) -> None:
            if e:
                self.toast(e)
                return
            self.list.clear()
            for c in r or []:
                it = QListWidgetItem(str(c.get("title") or "Conversation"))
                it.setData(Qt.ItemDataRole.UserRole, c.get("id"))
                self.list.addItem(it)
                if c.get("id") == self.cid:
                    it.setSelected(True)
            if self.cid is None and r:
                self.open(int(r[0]["id"]))

        self.bridge.call("chat.conversations", done=show)

    def open(self, cid: int) -> None:
        self.cid = cid

        def show(r: Any, e: str | None) -> None:
            if e:
                self.toast(e)
                return
            lines = []
            for m in r or []:
                if m.get("role") in ("user", "assistant"):
                    who = "You" if m["role"] == "user" else "JARVIS"
                    lines.append(f"{who}:  {m.get('content') or ''}")
            self.log.setPlainText("\n\n".join(lines))
            self._scroll()

        self.bridge.call("chat.messages", {"conversation_id": cid}, done=show)

    def _handoff(self) -> None:
        """Sends this chat to a linked PC (JARVIS there gets it as a new chat)."""
        from PySide6.QtWidgets import QMenu

        if self.cid is None:
            self.toast("Open or start a chat first.")
            return
        cid = self.cid

        def send_to(peer: dict[str, Any]) -> None:
            self.bridge.call("link.handoff", {"id": peer["id"], "conversation_id": cid},
                             done=lambda r, e: self.toast(e or f"Sent {r.get('sent')} messages "
                                                          f"to {peer['name']}."))

        def got(r: Any, e: str | None) -> None:
            peers = r.get("peers") if isinstance(r, dict) else None
            if e or not peers:
                self.toast(e or "No PC is linked yet: link one in Settings > Linked PCs.")
                return
            if len(peers) == 1:
                send_to(peers[0])
                return
            menu = QMenu(self)
            for p in peers:
                menu.addAction(f"{p['name']} ({p['os']})").triggered.connect(
                    lambda _=False, peer=p: send_to(peer))
            menu.exec(self.handoff.mapToGlobal(self.handoff.rect().bottomLeft()))

        self.bridge.call("link.status", done=got)

    def _new(self) -> None:
        def made(r: Any, e: str | None) -> None:
            if e:
                self.toast(e)
                return
            self.cid = r["id"] if isinstance(r, dict) else int(r)
            self.log.clear()
            self.reload()

        self.bridge.call("chat.new", done=made)

    def send(self) -> None:
        text = self.input.text().strip()
        if not text or self._rid:
            return
        self.input.clear()

        def go(cid: int) -> None:
            self.cid = cid
            cur = self.log.toPlainText()
            self._base = (cur + "\n\n" if cur else "") + f"You:  {text}\n\nJARVIS:  "
            self._answer = ""
            self.log.setPlainText(self._base + "…")
            self.send_btn.setEnabled(False)
            self._rid = self.bridge.call("chat.send", {"conversation_id": cid, "text": text},
                                         done=lambda r, e: self._finish(e))

        if self.cid is None:
            self.bridge.call("chat.new", done=lambda r, e: self.toast(e) if e
                             else go(r["id"] if isinstance(r, dict) else int(r)))
        else:
            go(self.cid)

    def _finish(self, err: str | None) -> None:
        if err:
            self.log.setPlainText(self._base + (self._answer + "\n\n" if self._answer else "")
                                  + "Error: " + err)
        self._rid = 0
        self.send_btn.setEnabled(True)
        self.reload()

    def _scroll(self) -> None:
        sb = self.log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def on_event(self, name: str, d: Any) -> None:
        if name == "link.handoff" and isinstance(d, dict):
            self.reload()  # a chat from the other PC: list it now
            return
        if not isinstance(d, dict) or not self._rid or d.get("request") != self._rid:
            return
        if name == "chat.chunk":
            self._answer += str(d.get("text", ""))
            self.log.setPlainText(self._base + self._answer)
            self._scroll()
        elif name == "chat.tool":
            self._answer += f"\n⚙ {d.get('name') or d.get('tool') or 'working'}\n"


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

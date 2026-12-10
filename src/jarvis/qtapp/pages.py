"""The native app's pages. Each one asks the engine for its data through the bridge and shows
it with the Windows app's look. Text from the engine is always shown as plain text."""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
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
from jarvis.qtapp.widgets import HoloView, Panel, Stat, label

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
        outer.setContentsMargins(6, 0, 6, 6)
        outer.setSpacing(6)
        outer.addWidget(label(self.title, "title"))
        if self.subtitle:
            outer.addWidget(label(self.subtitle, muted=True))
        self.content = QVBoxLayout()
        self.content.setSpacing(10)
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
class HomePage(Page):
    title = "J.A.R.V.I.S."
    subtitle = "System online. Click him to talk, or say his name."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        grid = QHBoxLayout()
        left = QVBoxLayout()
        self.holo = HoloView("face")
        self.holo.setMinimumSize(380, 380)
        self.holo.clicked.connect(lambda: self.bridge.call("voice.listen"))
        left.addWidget(self.holo, 1)
        self.status = label("", muted=False)
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.status)
        self.face_btn, self.reactor_btn = button("Face", True), button("Reactor")
        self.face_btn.clicked.connect(lambda: self._mode("face"))
        self.reactor_btn.clicked.connect(lambda: self._mode("reactor"))
        sw = row(self.face_btn, self.reactor_btn, stretch=False)
        sw.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addLayout(sw)
        grid.addLayout(left, 3)

        side = QVBoxLayout()
        sysp = Panel("System")
        g = QGridLayout()
        self.gauges: dict[str, Stat] = {}
        for i, k in enumerate(("cpu", "ram", "gpu", "vram")):
            self.gauges[k] = Stat(k.upper(), "–")
            g.addWidget(self.gauges[k], i // 2, i % 2)
        sysp.body.addLayout(g)
        side.addWidget(sysp)
        boot = Panel("Start-up")
        self.boot = QVBoxLayout()
        boot.body.addLayout(self.boot)
        side.addWidget(boot)
        quick = Panel("Quick ask")
        self.ask = QLineEdit()
        self.ask.setPlaceholderText("Ask JARVIS anything…")
        self.ask.returnPressed.connect(self._ask)
        self.answer = label("", muted=False)
        quick.body.addWidget(self.ask)
        quick.body.addWidget(self.answer)
        side.addWidget(quick)
        side.addStretch(1)
        grid.addLayout(side, 2)
        self.content.addLayout(grid, 1)
        self._cid: int | None = None
        self._rid = 0

    def _mode(self, m: str) -> None:
        self.holo.set_mode(m)
        self.face_btn.setProperty("primary", m == "face")
        self.reactor_btn.setProperty("primary", m == "reactor")
        for b in (self.face_btn, self.reactor_btn):
            b.style().unpolish(b)
            b.style().polish(b)

    def _ask(self) -> None:
        text = self.ask.text().strip()
        if not text:
            return
        self.ask.clear()
        self.answer.setText("…")

        def send(cid: int) -> None:
            self._cid = cid
            self._text = ""
            self._rid = self.bridge.call("chat.send", {"conversation_id": cid, "text": text})

        if self._cid is None:
            self.bridge.call("chat.new", done=lambda r, e: self.answer.setText(e) if e
                             else send(r["id"] if isinstance(r, dict) else int(r)))
        else:
            send(self._cid)

    def on_event(self, name: str, d: Any) -> None:
        life = self.holo.life
        if name == "metrics" and isinstance(d, dict):
            for k, st in self.gauges.items():
                st.set(pct(d.get(k)))
        elif name == "boot" and isinstance(d, dict):
            ok = d.get("ok") is not False
            self.boot.addWidget(label(("▸ " if ok else "✕ ") + str(d.get("text") or
                                                                  d.get("step", ""))))
        elif name == "voice.level" and isinstance(d, dict):
            life.voice(d.get("env") or [], d.get("step") or 0.05)
        elif name == "voice.state" and isinstance(d, dict):
            life.set_state(str(d.get("state", "idle")))
            self.status.setText(STATE_TEXT.get(str(d.get("state")), str(d.get("state", ""))))
        elif name == "voice.heard" and isinstance(d, dict):
            self.status.setText("“" + str(d.get("text", "")) + "”")
        elif name == "chat.chunk" and isinstance(d, dict) and d.get("request") == self._rid:
            self._text += str(d.get("text", ""))
            self.answer.setText(self._text)
        elif name == "chat.error" and isinstance(d, dict) and d.get("request") == self._rid:
            self.answer.setText("Error: " + str(d.get("message", "")))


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


# ---------------------------------------------------------------------------------- discord
class DiscordPage(Page):
    title = "Discord"
    subtitle = ("Run the bot: put it in your call, stop it, ignore people. In Discord, people "
                "can only ask questions and search the web, never use this computer.")

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        p = Panel("Bot control")
        self.state = label("…")
        p.body.addWidget(self.state)
        join, leave, stop = button("Join my call", True), button("Leave call"), \
            button("Stop talking")
        self.mute = button("Mute in Discord", tip="He stays in the call but says nothing there")
        self.mute.clicked.connect(lambda: self._do("discord.mute"))
        join.clicked.connect(lambda: self._do("discord.join"))
        leave.clicked.connect(lambda: self._do("discord.leave"))
        stop.clicked.connect(lambda: self._do("discord.stop"))
        p.body.addLayout(row(join, leave, stop, self.mute))
        p.body.addWidget(label("In the call", "panel"))
        self.people = QVBoxLayout()
        p.body.addLayout(self.people)
        p.body.addWidget(label("Ignored", "panel"))
        self.ignored = QVBoxLayout()
        p.body.addLayout(self.ignored)
        self.heard = label("", muted=True)
        p.body.addWidget(self.heard)
        self.content.addWidget(p)
        self.content.addStretch(1)

    def shown(self) -> None:
        self.bridge.call("discord.status", done=self._show)

    def _do(self, method: str) -> None:
        self.bridge.call(method, done=lambda r, e: self.toast(e) if e else self._show(r, None))

    def _ignore(self, uid: str, name: str, on: bool) -> None:
        if on and QMessageBox.question(
                self, "JARVIS", f"Ignore {name}? He won't hear or answer them until you "
                                "unignore them.") != QMessageBox.StandardButton.Yes:
            return
        self.bridge.call("discord.ignore", {"id": uid, "name": name, "on": on},
                         done=lambda r, e: self.toast(e) if e else self._show(r, None))

    def _show(self, s: Any, e: str | None) -> None:
        if e or not isinstance(s, dict):
            self.state.setText(e or "")
            return
        names = {"in-call": "In the call: " + str(s.get("channel", "")),
                 "online": f"Online as {s.get('bot', '')}. Press Join my call to bring him in.",
                 "connecting": "Connecting to Discord…",
                 "error": "Problem: " + str(s.get("error", ""))}
        self.state.setText(names.get(str(s.get("state")), "Off" if s.get("configured")
                                     else "Not set up (add the bot token on Windows or in .env)"))
        self.mute.setText("Unmute in Discord" if s.get("muted") else "Mute in Discord")
        clear(self.people)
        for m in s.get("members") or []:
            uid, name = str(m.get("id")), str(m.get("name", ""))
            b = button("Ignore " + name)
            b.clicked.connect(lambda _=False, i=uid, n=name: self._ignore(i, n, True))
            self.people.addLayout(row(label(str(m.get("name", ""))), b))
        if not s.get("members"):
            self.people.addWidget(label("Nobody else here.", muted=True))
        clear(self.ignored)
        for m in s.get("ignored") or []:
            uid, name = str(m.get("id")), str(m.get("name", ""))
            b = button("Unignore")
            b.clicked.connect(lambda _=False, i=uid, n=name: self._ignore(i, n, False))
            self.ignored.addLayout(row(label(str(m.get("name", ""))), b))
        if not s.get("ignored"):
            self.ignored.addWidget(label("Nobody.", muted=True))
        heard = list(s.get("heard") or [])[-5:]
        self.heard.setText(("Last heard:\n" + "\n".join(map(str, heard))) if heard else "")

    def on_event(self, name: str, d: Any) -> None:
        if name in ("discord.bot", "discord.heard") and self.isVisible():
            self.shown()


# ---------------------------------------------------------------------------------- system
class SystemPage(Page):
    title = "System"
    subtitle = "His brain, his voice, full PC control and what he has done."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        top = QHBoxLayout()
        self.models = Panel("AI brain")
        self.models_text = label("", muted=False)
        self.models.body.addWidget(self.models_text)
        self.voice = Panel("Voice")
        self.voice_text = label("", muted=False)
        self.voice.body.addWidget(self.voice_text)
        top.addWidget(self.models)
        top.addWidget(self.voice)
        self.content.addLayout(top)
        ctl = Panel("PC control")
        self.full = QCheckBox("Full control (he can use apps, type and click; risky steps "
                              "still ask you)")
        self.full.clicked.connect(self._full)
        ctl.body.addWidget(self.full)
        self.sound = button("Mute his voice", tip="Silences him on this computer (he still "
                            "answers on screen). Discord has its own mute.")
        self.sound.clicked.connect(lambda: self.bridge.call("voice.speaker_mute",
                                                            done=self._sound))
        ctl.body.addLayout(row(self.sound))
        self.content.addWidget(ctl)
        act = Panel("Activity log")
        self.activity = QPlainTextEdit()
        self.activity.setReadOnly(True)
        act.body.addWidget(self.activity, 1)
        self.content.addWidget(act, 1)

    def shown(self) -> None:
        def models(m: Any, e: str | None) -> None:
            if e or not isinstance(m, dict):
                self.models_text.setText(e or "")
                return
            status = (f"Online (Ollama {m.get('version', '')})" if m.get("online")
                      else "Offline: " + str(m.get("error") or "start Ollama"))
            self.models_text.setText(
                f"Status: {status}\nMain brain: {m.get('main') or '–'}\n"
                f"Fun brain: {m.get('fun') or '–'}\nInstalled: {len(m.get('installed') or [])}")

        def voice(v: Any, e: str | None) -> None:
            self._sound(v, None)
            if e or not isinstance(v, dict):
                self.voice_text.setText(e or "")
                return
            files = all((v.get("files") or {}).values())
            self.voice_text.setText(
                f"State: {STATE_TEXT.get(str(v.get('state')), v.get('state'))}\n"
                f"Voice files: {'Ready' if files else 'Missing (download in Setup)'}\n"
                f"Wake word: {'On' if v.get('wake_enabled') else 'Off'}\n"
                f"Mic: {'Muted' if v.get('mic_muted') else 'On'}")

        def acts(r: Any, e: str | None) -> None:
            lines = [f"{str(a.get('ts', ''))[:19].replace('T', ' ')}  {a.get('actor', '')}  "
                     f"{a.get('action', '')}  {a.get('outcome', '')}" for a in (r or [])]
            self.activity.setPlainText(e or "\n".join(lines))

        self.bridge.call("models.list", done=models)
        self.bridge.call("voice.status", done=voice)
        self.bridge.call("pc.full_control", done=lambda r, e: self.full.setChecked(
            bool(isinstance(r, dict) and r.get("on"))))
        self.bridge.call("activity.recent", done=acts)

    def _sound(self, v: Any, e: str | None) -> None:
        if e:
            self.toast(e)
        elif isinstance(v, dict):
            self.sound.setText("Unmute his voice" if v.get("speaker_muted") else "Mute his voice")

    def _full(self) -> None:
        want = self.full.isChecked()
        def done(r: Any, e: str | None) -> None:
            if e:
                self.toast(e)
            self.full.setChecked(bool(isinstance(r, dict) and r.get("on")))

        self.bridge.call("pc.full_control", {"on": want}, done=done)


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


PAGES: list[tuple[str, str, type[Page]]] = [
    ("home", "Home", HomePage), ("chat", "Chat", ChatPage),
    ("approvals", "Approvals", ApprovalsPage), ("memory", "Memory", MemoryPage),
    ("discord", "Discord", DiscordPage), ("system", "System", SystemPage),
    ("setup", "Setup", SetupPage),
]

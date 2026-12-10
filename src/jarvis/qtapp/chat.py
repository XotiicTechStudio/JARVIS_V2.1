"""Chat, laid out like the Windows app: conversation cards on the left; on the right the chat's
title and brain, Send to my other PC, the Unfiltered/Funny switches, message bubbles (his with
the reactor mark), live tool steps, and a message box (Enter sends, Shift+Enter = new line)."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from jarvis.qtapp import icons
from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.home import ago
from jarvis.qtapp.pages import Page, button, clear
from jarvis.qtapp.theme import W_ACCENT, W, q
from jarvis.qtapp.widgets import GLOW_PAD, Panel, empty_state, label

TOOLS = {
    "open_app": "Opening the app", "open_website": "Opening the website",
    "web_search": "Searching the web", "set_volume": "Changing the volume",
    "media_control": "Media controls", "set_timer": "Setting a timer",
    "get_time": "Checking the time", "system_status": "Reading system status",
    "lock_pc": "Locking the PC", "power": "Waiting for your approval",
    "cancel_shutdown": "Cancelling the shutdown", "read_webpage": "Reading a web page",
    "browser_search": "Opening a search", "type_text": "Typing", "press_keys": "Pressing keys",
    "mouse_click": "Clicking", "mouse_scroll": "Scrolling", "screenshot": "Taking a screenshot",
    "write_note": "Writing a note", "open_any_app": "Opening the app",
    "focus_window": "Switching window", "discord_message": "Messaging on Discord",
    "list_own_code": "Reading my own code", "read_own_code": "Reading my own code",
    "write_code": "Writing code", "propose_self_fix": "Working on a fix to myself",
    "apply_self_fix": "Waiting for your approval", "run_code": "Waiting for your approval",
}


def tool_label(tool: Any) -> str:
    return TOOLS.get(str(tool or ""), "Working")


@lru_cache(maxsize=4)
def reactor_mark(size: int = 30) -> QPixmap:
    """His small reactor next to his messages (drawn once, not animated per message)."""
    from jarvis.qtapp.holo import Life, draw_reactor

    px = QPixmap(size * 2, size * 2)
    px.fill(QColor(0, 0, 0, 0))
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    life = Life()
    life.online = True
    draw_reactor(p, size, size, size * 2, life, True)
    p.end()
    px.setDevicePixelRatio(2)
    return px


class Card(QFrame):
    """A conversation card: title and how long ago (the Windows GlowButton)."""

    clicked = Signal()

    def __init__(self, title: str, when: str, selected: bool) -> None:
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        bg = q("#CC1550B8") if selected else q("#E0060E1E")
        self.setObjectName("card")
        self.setStyleSheet(f"QFrame#card {{ background: {bg}; border: 1px solid {q('#E02677E8')};"
                           f" border-radius: 7px; }} QFrame#card:hover {{ border-color: "
                           f"{W_ACCENT.name()}; }} QLabel {{ background: transparent; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(1)
        t = QLabel(title)
        t.setTextFormat(Qt.TextFormat.PlainText)
        t.setMinimumWidth(10)
        self._full = title
        self.title = t
        lay.addWidget(t)
        w = label(when, wrap=False)
        w.setProperty("faint", True)
        w.setStyleSheet("font-size: 11px;")
        lay.addWidget(w)

    def resizeEvent(self, e: Any) -> None:  # noqa: N802
        fm = self.title.fontMetrics()
        self.title.setText(fm.elidedText(self._full, Qt.TextElideMode.ElideRight,
                                         max(20, self.width() - 26)))
        super().resizeEvent(e)

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class Composer(QPlainTextEdit):
    """The message box: Enter sends, Shift+Enter starts a new line."""

    submit = Signal()

    def keyPressEvent(self, e: QKeyEvent) -> None:  # noqa: N802
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and \
                not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.submit.emit()
            return
        super().keyPressEvent(e)


def bubble(mine: bool, text: str) -> tuple[QWidget, QLabel]:
    body = QLabel(text)
    body.setTextFormat(Qt.TextFormat.PlainText)
    body.setWordWrap(True)
    body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    body.setMaximumWidth(640)
    if mine:
        bg = (f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {W('#2A8BFF').name()}, "
              f"stop:1 {W('#1660D8').name()})")
        border, corners = q("#904FC3FF"), ("12px", "12px", "2px", "12px")
    else:
        bg, border, corners = q("#D00A1A36"), q("#E02677E8"), ("12px", "12px", "12px", "2px")
    tl, tr, br, bl = corners
    body.setStyleSheet(f"background: {bg}; border: 1px solid {border}; color: white; "
                       f"font-size: 13.5px; padding: 10px 14px; border-top-left-radius: {tl}; "
                       f"border-top-right-radius: {tr}; border-bottom-right-radius: {br}; "
                       f"border-bottom-left-radius: {bl};")
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 6, 0, 6)
    lay.setSpacing(8)
    if mine:
        lay.addSpacing(80)
        lay.addStretch(1)
        lay.addWidget(body)
    else:
        mark = QLabel()
        mark.setPixmap(reactor_mark())
        mark.setFixedSize(30, 30)
        mark.setAlignment(Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setContentsMargins(0, 8, 0, 0)
        col.addWidget(mark)
        col.addStretch(1)
        lay.addLayout(col)
        lay.addWidget(body)
        lay.addStretch(1)
        lay.addSpacing(80)
    return row, body


class ChatPage(Page):
    title = "Chat"
    subtitle = "Talk to JARVIS. He remembers what you ask him to."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        lay = QHBoxLayout()
        lay.setSpacing(2)
        new = button("New", tip="Start a new conversation")
        new.setIcon(icons.qicon("plus", W_ACCENT.name(), size=12))
        new.setIconSize(QSize(12, 12))
        new.clicked.connect(self._new)
        left = Panel("Conversations", icon="chat", right=new)
        left.setFixedWidth(270 + 2 * GLOW_PAD)
        self.convs = QVBoxLayout()
        self.convs.setSpacing(6)
        self.convs.setContentsMargins(0, 0, 4, 0)
        holder = QWidget()
        holder.setLayout(self.convs)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(holder)
        left.body.addWidget(scroll, 1)
        lay.addWidget(left)

        right = Panel()
        head = QHBoxLayout()
        names = QVBoxLayout()
        names.setSpacing(0)
        self.chat_title = label("New conversation", "panel", wrap=False)
        self.chat_title.setStyleSheet("font-size: 16px;")
        self.brain = label("", muted=True, wrap=False)
        names.addWidget(self.chat_title)
        names.addWidget(self.brain)
        head.addLayout(names, 1)
        self.handoff = button("Send to my other PC",
                              tip="Carry on this chat on your linked PC (Settings > Linked PCs)")
        self.handoff.clicked.connect(self._handoff)
        head.addWidget(self.handoff)
        head.addSpacing(18)
        self.unfiltered, self.funny = QCheckBox("Unfiltered"), QCheckBox("Funny")
        self.unfiltered.setToolTip("Frank talk, cussing, mature topics. Never changes what "
                                   "JARVIS is allowed to do.")
        self.funny.setToolTip("Sarcasm, roasts and jokes with every answer.")
        self.unfiltered.clicked.connect(lambda: self._style("unfiltered", self.unfiltered))
        self.funny.clicked.connect(lambda: self._style("funny", self.funny))
        head.addWidget(self.unfiltered)
        head.addSpacing(18)
        head.addWidget(self.funny)
        right.body.addLayout(head)
        right.body.addSpacing(4)
        self.msgs = QVBoxLayout()
        self.msgs.setContentsMargins(0, 0, 8, 0)
        self.msgs.setSpacing(0)
        th = QWidget()
        th.setLayout(self.msgs)
        self.msg_scroll = QScrollArea()
        self.msg_scroll.setWidgetResizable(True)
        self.msg_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.msg_scroll.setWidget(th)
        right.body.addWidget(self.msg_scroll, 1)
        comp = QHBoxLayout()
        comp.setSpacing(10)
        self.input = Composer()
        self.input.setPlaceholderText("Message JARVIS… (Enter to send, Shift+Enter for a new "
                                      "line)")
        self.input.setFixedHeight(50)
        self.input.submit.connect(self.send)
        self.input.textChanged.connect(self._grow)
        self.send_btn = button("Send", True)
        self.send_btn.setIcon(icons.qicon("send", "#ffffff", size=14))
        self.send_btn.setIconSize(QSize(14, 14))
        self.send_btn.setFixedSize(80, 50)
        self.send_btn.clicked.connect(self.send)
        comp.addWidget(self.input, 1)
        comp.addWidget(self.send_btn)
        right.body.addSpacing(10)
        right.body.addLayout(comp)
        lay.addWidget(right, 1)
        self.content.addLayout(lay, 1)
        self.cid: int | None = None
        self._rid = 0
        self._streaming: QLabel | None = None
        self._loading = False
        self._welcome()

    # --- helpers --------------------------------------------------------------------------
    def _grow(self) -> None:
        h = int(self.input.document().size().height() * self.input.fontMetrics().height())
        self.input.setFixedHeight(max(50, min(140, h + 22)))

    def _welcome(self) -> None:
        clear(self.msgs)
        self.msgs.addStretch(1)
        self.msgs.addWidget(empty_state("chat", "How can I help you, sir?",
                                          "Ask anything. Say “remember that …” and JARVIS will "
                                          "keep it in Memory."))
        self.msgs.addStretch(3)
        self._has_welcome = True

    def _add(self, mine: bool, text: str) -> QLabel:
        if getattr(self, "_has_welcome", False):
            clear(self.msgs)
            self.msgs.addStretch(1)
            self._has_welcome = False
        row, body = bubble(mine, text)
        self.msgs.addWidget(row)
        return body

    def _down(self) -> None:
        QTimer.singleShot(30, lambda: self.msg_scroll.verticalScrollBar().setValue(
            self.msg_scroll.verticalScrollBar().maximum()))

    # --- data -----------------------------------------------------------------------------
    def shown(self) -> None:
        self.bridge.call("status", done=lambda r, e: self.brain.setText(
            "Engine offline: " + e if e else f"Brain: {r.get('brain')}"
            if isinstance(r, dict) else ""))

        def styles(r: Any, e: str | None) -> None:
            if isinstance(r, dict):
                self._loading = True
                self.unfiltered.setChecked(bool(r.get("unfiltered")))
                self.funny.setChecked(bool(r.get("funny")))
                self._loading = False

        self.bridge.call("chat.styles", done=styles)
        self.reload()

    def _style(self, name: str, box: QCheckBox) -> None:
        if self._loading:
            return

        def done(r: Any, e: str | None) -> None:
            if e:
                box.setChecked(not box.isChecked())
                self.toast(e)

        self.bridge.call("chat.set_style", {"name": name, "on": box.isChecked()}, done=done)

    def reload(self) -> None:
        def show(r: Any, e: str | None) -> None:
            if e or not isinstance(r, list):
                return
            clear(self.convs)
            if not r:
                n = label("No conversations yet.", muted=True)
                self.convs.addWidget(n)
            for c in r:
                if not isinstance(c, dict):
                    continue
                cid, title = int(c.get("id") or 0), str(c.get("title") or "Conversation")
                card = Card(title, ago(c.get("updated_at")), cid == self.cid)
                card.clicked.connect(lambda i=cid, t=title: self.open(i, t))
                self.convs.addWidget(card)
            self.convs.addStretch(1)

        self.bridge.call("chat.conversations", done=show)

    def open(self, cid: int, title: str = "Conversation") -> None:
        self.cid = cid
        self.chat_title.setText(title)

        def show(r: Any, e: str | None) -> None:
            clear(self.msgs)
            self.msgs.addStretch(1)
            self._has_welcome = False
            if e:
                self._add(False, "Could not load this conversation: " + e)
                return
            for m in r or []:
                if isinstance(m, dict) and m.get("role") in ("user", "assistant"):
                    self._add(m["role"] == "user", str(m.get("content") or ""))
            self._down()

        self.bridge.call("chat.messages", {"conversation_id": cid}, done=show)
        self.reload()

    def _new(self) -> None:
        self.cid = None
        self.chat_title.setText("New conversation")
        self._welcome()
        self.reload()
        self.input.setFocus()

    def _handoff(self) -> None:
        """Sends this chat to a linked PC (JARVIS there gets it as a new chat)."""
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

    def send(self) -> None:
        text = self.input.toPlainText().strip()
        if not text or self._streaming is not None:
            return
        self.input.clear()
        self.send_btn.setEnabled(False)

        def go(cid: int) -> None:
            if self.cid != cid:
                self.cid = cid
                self.chat_title.setText("New conversation")
            self._add(True, text)
            self._streaming = self._add(False, "…")
            self._down()
            self._rid = self.bridge.call("chat.send", {"conversation_id": cid, "text": text},
                                         done=lambda r, e: self._finish(e))

        if self.cid is None:
            def made(r: Any, e: str | None) -> None:
                if e:
                    self.toast(e)
                    self.send_btn.setEnabled(True)
                    return
                go(r["id"] if isinstance(r, dict) else int(r))

            self.bridge.call("chat.new", done=made)
        else:
            go(self.cid)

    def _finish(self, err: str | None) -> None:
        if err and self._streaming is not None:
            self._streaming.setText("I couldn't answer: " + err)
        self._streaming = None
        self._rid = 0
        self.send_btn.setEnabled(True)
        self.input.setFocus()
        self.reload()

    def on_event(self, name: str, d: Any) -> None:
        if name == "link.handoff":
            self.reload()  # a chat from the other PC: list it now
            return
        if name == "chat.style" and isinstance(d, dict):  # switched anywhere: show it here
            box = {"unfiltered": self.unfiltered, "funny": self.funny}.get(str(d.get("name")))
            if box is not None:
                self._loading = True
                box.setChecked(bool(d.get("on")))
                self._loading = False
            return
        s = self._streaming
        if s is None or not isinstance(d, dict) or d.get("request") != self._rid:
            return
        cur = "" if s.text() == "…" else s.text()
        if name == "chat.tool" and d.get("state") == "running":
            s.setText(cur + f"[{tool_label(d.get('tool'))}…]\n")
            self._down()
        elif name == "chat.chunk":
            s.setText(cur + str(d.get("text", "")))
            self._down()
        elif name == "chat.error":
            s.setText("I couldn't answer: " + str(d.get("message", "")))

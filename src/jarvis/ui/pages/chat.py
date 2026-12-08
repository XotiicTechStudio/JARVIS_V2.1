"""JARVIS Chat: conversations on the left, the conversation on the right, streaming replies."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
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

from jarvis.core.chat import MAX_INPUT, MessageView
from jarvis.models.ollama import OllamaError
from jarvis.models.router import ModelStatusChanged
from jarvis.ui import theme
from jarvis.ui.asyncutil import schedule
from jarvis.ui.widgets.glass import GlassPanel

if TYPE_CHECKING:
    from jarvis.services import Services

STATUS_NOTE = {"stopped": "stopped by you", "error": "failed"}


class Bubble(QFrame):
    def __init__(self, role: str, text: str = "", meta: str = "",
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.role = role
        self.setObjectName("bubbleUser" if role == "user" else "bubbleJarvis")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        col = QVBoxLayout(self)
        col.setContentsMargins(14, 10, 14, 10)
        col.setSpacing(4)
        who = QLabel("YOU" if role == "user" else "J.A.R.V.I.S.", self)
        who.setObjectName("panelTitle")
        col.addWidget(who)
        self.body = QLabel(self)
        self.body.setWordWrap(True)
        self.body.setTextFormat(Qt.TextFormat.MarkdownText if role != "user"
                                else Qt.TextFormat.PlainText)
        self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                          | Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self.body.setOpenExternalLinks(False)  # links are shown, never opened automatically
        self.body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        col.addWidget(self.body)
        self.meta = QLabel(meta, self)
        self.meta.setObjectName("muted")
        col.addWidget(self.meta)
        self.set_text(text)
        self.set_meta(meta)

    def set_text(self, text: str) -> None:
        self.body.setText(text)

    def text(self) -> str:
        return self.body.text()

    def set_meta(self, meta: str) -> None:
        self.meta.setText(meta)
        self.meta.setVisible(bool(meta))


def meta_for(m: MessageView) -> str:
    when = m.ts.replace(tzinfo=UTC).astimezone().strftime("%H:%M")
    if m.role == "user":
        return when
    bits = [when, m.model or ""]
    if m.tokens_per_s:
        bits.append(f"{m.tokens_per_s:.0f} tok/s")
    if m.status in STATUS_NOTE:
        bits.append(STATUS_NOTE[m.status])
    return " · ".join(b for b in bits if b)


class ChatInput(QPlainTextEdit):
    """Enter sends, Shift+Enter adds a new line."""

    def __init__(self, on_send: object, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._on_send = on_send
        self.setPlaceholderText("Message JARVIS…  (Enter to send, Shift+Enter for a new line)")
        self.setFixedHeight(84)
        self.installEventFilter(self)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt override)
        if (obj is self and event.type() == QEvent.Type.KeyPress
                and isinstance(event, QKeyEvent)
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self._on_send()  # type: ignore[operator]
            return True
        return super().eventFilter(obj, event)


class ChatPage(QWidget):
    def __init__(self, services: Services | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.services = services
        self.conversation_id: int | None = None
        self.bubbles: list[Bubble] = []
        self._task: asyncio.Task[None] | None = None
        row = QHBoxLayout(self)
        row.setContentsMargins(24, 20, 24, 20)
        row.setSpacing(16)
        row.addWidget(self._list_panel())
        row.addWidget(self._chat_panel(), 1)
        if services is not None:
            services.bus.subscribe(ModelStatusChanged, self._on_model)
            schedule(self.reload_list(select_first=True))
        self._update_controls()

    # --- layout ---------------------------------------------------------------------
    def _list_panel(self) -> GlassPanel:
        p = GlassPanel("Conversations", self)
        p.setFixedWidth(280)
        self.new_btn = QPushButton("NEW CHAT", p)
        self.new_btn.clicked.connect(lambda: schedule(self.new_chat()))
        p.body.addWidget(self.new_btn)
        self.conv_list = QListWidget(p)
        self.conv_list.itemClicked.connect(
            lambda item: schedule(self.open(int(item.data(Qt.ItemDataRole.UserRole)))))
        p.body.addWidget(self.conv_list, 1)
        self.delete_btn = QPushButton("DELETE CHAT", p)
        self.delete_btn.setObjectName("danger")
        self.delete_btn.clicked.connect(self._confirm_delete)
        p.body.addWidget(self.delete_btn)
        return p

    def _chat_panel(self) -> GlassPanel:
        p = GlassPanel("JARVIS", self)
        self.title = p.title_label
        self.model_label = QLabel("", p)
        self.model_label.setObjectName("muted")
        p.header.addWidget(self.model_label)
        self.scroller = QScrollArea(p)
        self.scroller.setWidgetResizable(True)
        self.scroller.setFrameShape(QFrame.Shape.NoFrame)
        holder = QWidget(self.scroller)
        self.msg_box = QVBoxLayout(holder)
        self.msg_box.setContentsMargins(0, 0, 8, 0)
        self.msg_box.setSpacing(10)
        self.empty = QLabel("Ask JARVIS anything. Conversations are saved on this PC.", holder)
        self.empty.setObjectName("muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.msg_box.addWidget(self.empty)
        self.msg_box.addStretch(1)
        self.scroller.setWidget(holder)
        p.body.addWidget(self.scroller, 1)

        self.error = QLabel("", p)
        self.error.setWordWrap(True)
        self.error.setStyleSheet(f"color: {theme.DANGER};")
        self.error.hide()
        p.body.addWidget(self.error)
        bottom = QHBoxLayout()
        self.input = ChatInput(lambda: schedule(self.send()), p)
        bottom.addWidget(self.input, 1)
        self.send_btn = QPushButton("SEND", p)
        self.send_btn.clicked.connect(lambda: schedule(self.send()))
        self.stop_btn = QPushButton("STOP", p)
        self.stop_btn.setObjectName("danger")
        self.stop_btn.clicked.connect(self.stop)
        side = QVBoxLayout()
        side.addWidget(self.send_btn)
        side.addWidget(self.stop_btn)
        bottom.addLayout(side)
        p.body.addLayout(bottom)
        return p

    # --- state ----------------------------------------------------------------------
    @property
    def busy(self) -> bool:
        return self._task is not None and not self._task.done()

    def _update_controls(self) -> None:
        ready = self.services is not None and self.services.models.status.ready
        self.send_btn.setEnabled(ready and not self.busy)
        self.stop_btn.setVisible(self.busy)
        self.send_btn.setVisible(not self.busy)
        self.new_btn.setEnabled(not self.busy)
        self.delete_btn.setEnabled(self.conversation_id is not None and not self.busy)
        self.conv_list.setEnabled(not self.busy)
        if self.services is None:
            self.model_label.setText("offline")
            return
        st = self.services.models.status
        self.model_label.setText(st.model if st.ready else (st.error or "model offline"))

    async def _on_model(self, _e: object) -> None:
        self._update_controls()

    def show_error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))

    # --- conversations --------------------------------------------------------------
    async def reload_list(self, select_first: bool = False) -> None:
        if self.services is None:
            return
        convs = await self.services.chat.conversations()
        self.conv_list.clear()
        for c in convs:
            when = c.updated_at.replace(tzinfo=UTC).astimezone().strftime("%d %b %H:%M")
            item = QListWidgetItem(f"{c.title}\n{when}")
            item.setData(Qt.ItemDataRole.UserRole, c.id)
            self.conv_list.addItem(item)
            if c.id == self.conversation_id:
                item.setSelected(True)
        if select_first and convs and self.conversation_id is None:
            await self.open(convs[0].id)

    async def new_chat(self) -> None:
        if self.services is None or self.busy:
            return
        self.conversation_id = await self.services.chat.new_conversation()
        await self.open(self.conversation_id)
        await self.reload_list()
        self.input.setFocus()

    async def open(self, conversation_id: int) -> None:
        if self.services is None or self.busy:
            return
        self.conversation_id = conversation_id
        self.clear_bubbles()
        for m in await self.services.chat.messages(conversation_id):
            self.add_bubble(m.role, m.content, meta_for(m))
        title = next((self.conv_list.item(i).text().split("\n")[0]
                      for i in range(self.conv_list.count())
                      if self.conv_list.item(i).data(Qt.ItemDataRole.UserRole)
                      == conversation_id), "JARVIS")
        self.title.setText(title.upper())
        self.show_error("")
        self._update_controls()

    def _confirm_delete(self) -> None:
        if self.conversation_id is None:
            return
        answer = QMessageBox.question(
            self, "Delete chat", "Delete this conversation and all its messages? "
            "This cannot be undone.")
        if answer == QMessageBox.StandardButton.Yes:
            schedule(self.delete_current())

    async def delete_current(self) -> None:
        if self.services is None or self.conversation_id is None:
            return
        await self.services.chat.delete(self.conversation_id)
        self.conversation_id = None
        self.clear_bubbles()
        self.title.setText("JARVIS")
        await self.reload_list(select_first=True)
        self._update_controls()

    # --- messages -------------------------------------------------------------------
    def clear_bubbles(self) -> None:
        for b in self.bubbles:
            b.hide()
            self.msg_box.removeWidget(b)
            b.deleteLater()
        self.bubbles.clear()
        self.empty.show()

    def add_bubble(self, role: str, text: str, meta: str = "") -> Bubble:
        b = Bubble(role, text, meta, self.scroller.widget())
        self.msg_box.insertWidget(self.msg_box.count() - 1, b)
        self.bubbles.append(b)
        self.empty.hide()
        QTimer.singleShot(0, self._scroll_to_end)
        return b

    def _scroll_to_end(self) -> None:
        bar = self.scroller.verticalScrollBar()
        bar.setValue(bar.maximum())

    async def send(self) -> None:
        if self.services is None or self.busy:
            return
        text = self.input.toPlainText().strip()
        if not text:
            return
        if len(text) > MAX_INPUT:
            self.show_error(f"That message is too long ({len(text)} characters, max "
                            f"{MAX_INPUT}).")
            return
        if self.conversation_id is None:
            self.conversation_id = await self.services.chat.new_conversation()
        self.input.clear()
        self.show_error("")
        self._task = asyncio.current_task()
        self._update_controls()
        try:
            await self._stream(self.conversation_id, text)
        finally:
            self._task = None
            self._update_controls()
            await self.reload_list()

    async def _stream(self, conversation_id: int, text: str) -> None:
        assert self.services is not None
        self.add_bubble("user", text, datetime.now().strftime("%H:%M"))
        reply = self.add_bubble("assistant", "", "thinking…")
        parts: list[str] = []
        try:
            async for chunk in self.services.chat.send(conversation_id, text):
                if chunk.content:
                    parts.append(chunk.content)
                    reply.set_text("".join(parts))
                    reply.set_meta("")
                    self._scroll_to_end()
        except asyncio.CancelledError:
            reply.set_meta("stopped by you")
            return
        except OllamaError as e:
            reply.set_meta("failed")
            self.show_error(f"JARVIS could not answer: {e}")
            return
        msgs = await self.services.chat.messages(conversation_id)
        if msgs and msgs[-1].role == "assistant":
            reply.set_meta(meta_for(msgs[-1]))

    def stop(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()

"""Settings panel: cloud brains (Claude, ChatGPT, DeepSeek, any OpenAI-compatible service).
Each person uses their own account and key (saved in .env on this Mac, never shown again)."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QComboBox, QLineEdit, QMessageBox

from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.pages import button, row
from jarvis.qtapp.widgets import Panel, label

USES = (("Main brain", "models.set", ""), ("Fun brain", "models.set_fun", ""),
        ("Coder", "models.set_role", "coder"), ("Vision", "models.set_role", "vision"))


class CloudPanel(Panel):
    def __init__(self, bridge: EngineBridge, toast: Any) -> None:
        super().__init__("Cloud brains (your own account)")
        self.bridge, self.toast = bridge, toast
        self.providers: list[dict[str, Any]] = []
        self.body.addWidget(label("Use your own account with Claude, ChatGPT, DeepSeek and "
                                  "others. You pay them directly.", muted=True))
        self.provider = QComboBox()
        self.provider.currentIndexChanged.connect(lambda _i: self._show_provider())
        self.body.addWidget(self.provider)
        self.info = label("", muted=True)
        self.body.addWidget(self.info)
        page = button("Get a key (opens their website)")
        page.clicked.connect(self._open_page)
        self.body.addLayout(row(page))
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setMaxLength(300)
        self.key.setPlaceholderText("Your API key (hidden, never shown again)")
        self.body.addWidget(self.key)
        self.url = QLineEdit()
        self.url.setMaxLength(300)
        self.url.setPlaceholderText("Service address, e.g. https://openrouter.ai/api/v1")
        self.body.addWidget(self.url)
        save, remove = button("Save key", primary=True), button("Remove key")
        save.clicked.connect(self._save)
        remove.clicked.connect(self._remove)
        self.body.addLayout(row(save, remove))
        self.body.addWidget(label("Pick a cloud brain:", muted=True))
        self.brain = QComboBox()
        self.body.addWidget(self.brain)
        uses = []
        for text, method, role in USES:
            b = button("Use as " + text)
            b.clicked.connect(lambda _c=False, m=method, r=role, t=text: self._use(m, r, t))
            uses.append(b)
        self.body.addLayout(row(*uses[:2]))
        self.body.addLayout(row(*uses[2:]))
        self.note = label("", muted=True)
        self.body.addWidget(self.note)
        self.notice = label("", muted=True)
        self.body.addWidget(self.notice)

    def refresh(self) -> None:
        self.bridge.call("cloud.status", done=self._got)

    def _pid(self) -> str:
        return str(self.provider.currentData() or "claude")

    def _current(self) -> dict[str, Any]:
        return next((p for p in self.providers if p.get("id") == self._pid()), {})

    def _got(self, r: Any, e: str | None) -> None:
        if e or not isinstance(r, dict):
            self.note.setText(e or "")
            return
        keep = self._pid()
        self.providers = [p for p in r.get("providers") or [] if isinstance(p, dict)]
        self.notice.setText(str(r.get("notice", "")))
        self.provider.blockSignals(True)
        self.provider.clear()
        self.brain.clear()
        for p in self.providers:
            on = bool(p.get("configured"))
            self.provider.addItem(str(p.get("label")) + ("  (key saved)" if on else ""),
                                  str(p.get("id")))
            for m in p.get("models") or []:
                self.brain.addItem(str(m))
        i = self.provider.findData(keep)
        self.provider.setCurrentIndex(max(i, 0))
        self.provider.blockSignals(False)
        self._show_provider()

    def _show_provider(self) -> None:
        p = self._current()
        on = bool(p.get("configured"))
        self.info.setText(str(p.get("note", "")) + ("\nKey saved (hidden)." if on
                                                     else "\nNo key yet."))
        custom = self._pid() == "custom"
        self.url.setVisible(custom)
        if custom:
            self.url.setText(str(p.get("base_url") or ""))

    def _open_page(self) -> None:
        url = str(self._current().get("key_page") or "")
        if url.startswith("https://"):
            QDesktopServices.openUrl(QUrl(url))
        else:
            self.note.setText("Get the key from that service's own website.")

    def _save(self) -> None:
        key = self.key.text().strip()
        if not key:
            self.note.setText("Paste your API key first.")
            return
        self.note.setText("Checking the key with the company...")
        self.key.clear()

        def done(r: Any, e: str | None) -> None:
            self.note.setText(e or "Saved. Pick a brain below.")
            if not e:
                self._got(r, None)

        self.bridge.call("cloud.set_key", {"provider": self._pid(), "key": key,
                                           "base_url": self.url.text().strip()}, done=done)

    def _remove(self) -> None:
        if QMessageBox.question(self, "JARVIS", "Remove the saved key for this service? Brains "
                                "that use it stop working until you add one again.") \
                != QMessageBox.StandardButton.Yes:
            return
        def done(r: Any, e: str | None) -> None:
            self.note.setText(e or "Key removed.")
            if not e:
                self._got(r, None)

        self.bridge.call("cloud.remove", {"provider": self._pid()}, done=done)

    def _use(self, method: str, role: str, text: str) -> None:
        name = self.brain.currentText()
        if not name:
            self.note.setText("Save a key first, then pick a brain.")
            return
        params: dict[str, Any] = {"name": name}
        if role:
            params["role"] = role
        self.bridge.call(method, params, done=lambda r, e: self.note.setText(
            e or f"{text}: {name.split('/')[-1]}. Your chats for that job now go to this "
                 "service."))

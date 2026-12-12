"""Settings panels: his hologram face (load it from your other PC) and Linked PCs."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.pages import button, clear, row
from jarvis.qtapp.widgets import Panel, label


class FacePanel(Panel):
    """The picture hologram needs his face (face.png + face.json). It is made on Windows and
    never shipped in the installer, so the Mac gets it from your PC: from a linked PC, or from
    the two files copied over (AirDrop, USB)."""

    def __init__(self, bridge: EngineBridge, toast: Any) -> None:
        super().__init__("Hologram face")
        self.bridge, self.toast = bridge, toast
        self.state = label("", muted=True)
        self.body.addWidget(self.state)
        pick, linked = button("Load face files..."), button("Get it from my linked PC")
        pick.clicked.connect(self._pick)
        linked.clicked.connect(self._linked)
        self.body.addLayout(row(pick, linked))
        self.body.addWidget(label(
            "On your Windows PC the face is in D:\\JARVIS Files\\App\\data\\avatar (face.png and "
            "face.json). Copy both here, or link the PCs below and press Get.", muted=True))

    def refresh(self) -> None:
        self.bridge.call("avatar.info", done=lambda r, e: self.state.setText(
            "His picture face is in use." if isinstance(r, dict) and r.get("available")
            else "No face picture yet: he shows the wireframe head."))

    def _done(self, r: Any, e: str | None) -> None:
        if e:
            self.toast(e)
            return
        self.toast("His face is loaded.")
        self.refresh()

    def _pick(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Pick face.png", "", "face.png (face.png)")
        if path:
            self.bridge.call("avatar.import", {"path": path}, done=self._done)

    def _linked(self) -> None:
        def got(r: Any, e: str | None) -> None:
            peers = r.get("peers") if isinstance(r, dict) else None
            if not peers:
                self.toast("No PC is linked yet: link one below first.")
                return
            self.toast("Getting his face...")
            self.bridge.call("link.get_face", {"id": peers[0]["id"]}, done=self._done)

        self.bridge.call("link.status", done=got)


class LinkPanel(Panel):
    """Linked PCs: off by default; pairing by a one-time code; each PC keeps its own rules."""

    def __init__(self, bridge: EngineBridge, toast: Any) -> None:
        super().__init__("Linked PCs (Windows + Mac)")
        self.bridge, self.toast = bridge, toast
        self.on = QCheckBox("Link this PC with my other PCs (home Wi-Fi or Tailscale)")
        self.on.clicked.connect(lambda v: self._call("link.enable", {"on": bool(v)}))
        self.body.addWidget(self.on)
        self.state = label("", muted=True)
        self.body.addWidget(self.state)
        self.code = label("", "stat")
        self.code.hide()
        self.body.addWidget(self.code)
        show = button("Show a pairing code")
        show.clicked.connect(lambda: self._call("link.pair_start"))
        self.body.addLayout(row(show))
        self.addr, self.pcode = QLineEdit(), QLineEdit()
        self.addr.setPlaceholderText("Other PC's address (leave empty on the same Wi-Fi)")
        self.pcode.setPlaceholderText("Code shown on the other PC")
        join = button("Link", primary=True)
        join.clicked.connect(self._join)
        self.body.addLayout(row(self.addr, self.pcode, join, stretch=False))
        self.tools = QCheckBox("Linked PCs may use safe tools here (never ones needing "
                               "approval)")
        self.tools.clicked.connect(lambda v: self._call("link.tools", {"on": bool(v)}))
        self.body.addWidget(self.tools)
        self.away = label("", "stat")
        self.back = button("Call him back here", primary=True)
        self.back.clicked.connect(lambda: self._call_then_refresh("link.recall"))
        self.away_row = QWidget()
        ar = row(self.away, self.back)
        self.away_row.setLayout(ar)
        self.away_row.hide()
        self.body.addWidget(self.away_row)
        bridge.got.connect(lambda n, _d: self.refresh() if str(n).startswith("presence.") else None)
        self.peers = QWidget()
        self.peer_rows = QVBoxLayout(self.peers)
        self.peer_rows.setContentsMargins(0, 0, 0, 0)
        self.body.addWidget(self.peers)
        self.body.addWidget(label(
            "On the same Wi-Fi nothing else is needed: turn this on on both PCs, show a code on "
            "one and type only the code on the other (it finds the PC by itself). Everything "
            "between them is encrypted. For PCs in different places, install Tailscale on both "
            "and type the 100.x.y.z address. A linked PC can ask him things, "
            "hand over a chat and take JARVIS himself (Send JARVIS); it can never approve "
            "anything here.", muted=True))

    def refresh(self) -> None:
        self.bridge.call("link.status", done=self._show)

    def _call(self, method: str, params: dict[str, Any] | None = None) -> None:
        self.bridge.call(method, params or {}, done=self._show)

    def _call_then_refresh(self, method: str, params: dict[str, Any] | None = None) -> None:
        def done(r: Any, e: str | None) -> None:
            if e:
                self.toast(e)
            self.refresh()

        self.bridge.call(method, params or {}, done=done)

    def _join(self) -> None:
        params = {"address": self.addr.text().strip(), "code": self.pcode.text().strip()}

        def done(r: Any, e: str | None) -> None:
            self._show(r, e)
            if not e:
                self.pcode.clear()
                self.toast("Linked.")

        self.bridge.call("link.pair_join", params, done=done)

    def _show(self, r: Any, e: str | None) -> None:
        if e:
            self.toast(e)
            return
        if not isinstance(r, dict):
            return
        self.on.setChecked(bool(r.get("on")))
        self.tools.setChecked(bool(r.get("tools")))
        if r.get("on"):
            self.state.setText(f"On. This PC ({r.get('name')}) is at {r.get('address')}.")
        else:
            self.state.setText(str(r.get("error") or "Off."))
        p = r.get("pairing")
        self.code.setVisible(bool(p))
        if isinstance(p, dict):
            c = str(p.get("code", ""))
            self.code.setText(f"{c[:4]}-{c[4:8]}-{c[8:]}  ({int(p.get('expires_in', 0)) // 60} "
                              "min left)")
        away = r.get("away")
        self.away_row.setVisible(isinstance(away, dict))
        if isinstance(away, dict):
            self.away.setText(f"JARVIS is on {away.get('to')} right now.")
        clear(self.peer_rows)
        for peer in r.get("peers") or []:
            forget = button("Unlink")
            forget.clicked.connect(lambda _=False, i=peer["id"], n=peer["name"]:
                                   self._forget(i, n))
            send = button("Send JARVIS", primary=True,
                          tip=f"He leaves this computer and appears on {peer['name']}")
            send.clicked.connect(lambda _=False, i=peer["id"]:
                                 self._call_then_refresh("link.send_jarvis", {"id": i}))
            self.peer_rows.addLayout(row(label(f"{peer['name']} ({peer['os']})"), send, forget))

    def _forget(self, peer_id: str, name: str) -> None:
        if QMessageBox.question(self, "JARVIS", f"Unlink {name}? It won't be able to reach "
                                "this PC any more.") == QMessageBox.StandardButton.Yes:
            self._call("link.forget", {"id": peer_id})

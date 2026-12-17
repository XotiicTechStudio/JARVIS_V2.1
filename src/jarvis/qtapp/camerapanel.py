"""Settings > Camera on the Mac/Linux app: the same choices as on Windows and the web panel."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QCheckBox

from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.pages import button, row
from jarvis.qtapp.widgets import Panel, label

CHOICES = (("camera_on", "Use the webcam"),
           ("camera_mood", "Read my expressions (tired, stressed, focused, happy...)"),
           ("camera_signs", "Hand signs: thumbs up = yes, down = no, palm = stop"),
           ("camera_presence", "Notice when I leave and come back"),
           ("clap_welcome", "Double clap when I'm back: \"Welcome back, boss\" + news"),
           ("camera_printer_watch", "Watch my 3D printer: warn me if a print fails"))


class CameraPanel(Panel):
    def __init__(self, bridge: EngineBridge, toast: Any) -> None:
        super().__init__("Camera")
        self.bridge, self.toast = bridge, toast
        self.light = label("")
        self.light.setStyleSheet("color: #ff4d4d; font-weight: 600;")
        self.state = label("", muted=True)
        self.body.addWidget(self.light)
        self.boxes: dict[str, QCheckBox] = {}
        for key, text in CHOICES:
            box = QCheckBox(text)
            box.clicked.connect(lambda on, k=key: self._set(k, bool(on)))
            self.boxes[key] = box
            self.body.addWidget(box)
            if key == "camera_on":
                self.body.addWidget(self.state)
        learn, forget = button("Learn my face", True), button("Forget my face")
        learn.clicked.connect(self._learn)
        forget.clicked.connect(lambda: self.bridge.call(
            "camera.forget_face", done=lambda r, e: self._done(r, e, "Your face numbers are "
                                                                     "deleted.")))
        self.body.addLayout(row(learn, forget))
        self.face = label("", muted=True)
        self.body.addWidget(self.face)
        self.body.addWidget(label(
            "Everything stays on this computer: pictures are never saved or sent anywhere, only "
            "your face's numbers (so he knows you in any outfit). The double clap tells you "
            "what NEXORA (weekdays), the agents and JARVIS did while you were gone, and works "
            "without a webcam after 10 quiet minutes. Thumbs up never okays a risky action. "
            "macOS: allow JARVIS under Privacy & Security > Camera.", muted=True))
        bridge.got.connect(self._event)

    def refresh(self) -> None:
        self.bridge.call("camera.status", done=lambda r, e: self.show_view(r))

    def _event(self, name: str, data: object) -> None:
        if name == "camera.status" and isinstance(data, dict):
            self.show_view(data)

    def _set(self, key: str, on: bool) -> None:
        self.bridge.call("camera.set", {key: on},
                         done=lambda r, e: self.toast(e) if e else self.show_view(r))

    def _learn(self) -> None:
        self.face.setText("Look at the camera... (about 6 seconds)")
        self.bridge.call("camera.learn_face", done=lambda r, e: self.face.setText(
            str(e) if e else f"Got it: learned {r.get('looks')} looks of your face."))

    def _done(self, r: Any, e: Any, text: str) -> None:
        if e:
            self.toast(e)
            return
        self.show_view(r)
        self.face.setText(text)

    def show_view(self, v: Any) -> None:
        if not isinstance(v, dict):
            return
        st = v.get("settings") or {}
        for key, box in self.boxes.items():
            box.setChecked(bool(st.get(key)))
        on = bool(v.get("on"))
        self.light.setText("● CAMERA ON" if on else "")
        mood = v.get("mood") or ""
        if v.get("error"):
            text = str(v["error"])
        elif not on:
            text = "Starting the camera..." if st.get("camera_on") else "Off."
        elif v.get("owner_here"):
            text = "You're in view" + (f" and look {mood}." if mood and mood != "neutral"
                                       else ".")
        else:
            text = "Someone is in view (not you)." if v.get("faces") else "Nobody in view."
        self.state.setText(text)
        if not self.face.text() or self.face.text().startswith(("Knows", "Not learned")):
            self.face.setText("Knows your face." if v.get("enrolled") else
                              "Not learned yet: turn the camera on, then Learn my face.")

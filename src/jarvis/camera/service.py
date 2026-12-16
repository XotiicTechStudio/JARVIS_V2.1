"""The camera thread: looks a few times a second while the camera is on.

Frames stay in memory (the last one, for "what's this?"); nothing is saved or uploaded. The
only thing written is the owner's face numbers (faceid). Everything that happens goes out as
events through `on_event(kind, data)`, called from this thread: the caller hops to its loop.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from jarvis.camera import models
from jarvis.camera.faceid import MATCH, FaceID
from jarvis.camera.gestures import HeldSign
from jarvis.camera.mood import MoodReader
from jarvis.camera.presence import Presence

log = logging.getLogger(__name__)

FACE_EVERY = 1.0      # seconds between "who is it" looks
FACE_MUSCLES_EVERY = 0.2
HAND_EVERY = 0.2
MOOD_SAY_EVERY = 5.0  # mood events at most this often (when it changes)


@dataclass
class Options:
    index: int = 0               # which camera
    mood: bool = True
    gestures: bool = True
    presence: bool = True


@dataclass
class Status:
    on: bool = False
    error: str = ""
    camera: int = 0
    owner_here: bool = False
    faces: int = 0
    score: float = 0.0
    mood: str = ""
    mood_detail: str = ""
    enrolled: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


class CameraService:
    def __init__(self, data_dir: Path, on_event: Callable[[str, dict[str, Any]], None]) -> None:
        self.folder = data_dir / "camera"
        self.model_dir = self.folder / "models"
        self.on_event = on_event
        self.options = Options()
        self.faceid = FaceID(self.folder, self.model_dir)
        self.mood = MoodReader()
        self.presence = Presence()
        self.sign = HeldSign()
        self.status = Status(enrolled=self.faceid.enrolled)
        self._lock = threading.Lock()
        self._frame: np.ndarray | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._enroll: list[np.ndarray] | None = None
        self._landmarker: Any = None
        self._hands: Any = None

    # --- on / off ---------------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="camera", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._thread = None
        with self._lock:
            self._frame = None
        self._set(on=False)

    # --- what the rest of JARVIS asks for -------------------------------------------------
    def snapshot_jpeg(self) -> bytes | None:
        """The latest frame as JPEG (memory only), for 'what's this?' and the printer watch."""
        import cv2

        with self._lock:
            f = None if self._frame is None else self._frame.copy()
        if f is None:
            return None
        ok, buf = cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 88])
        return bytes(buf) if ok else None

    def enroll(self, seconds: float = 6.0) -> int:
        """Learns the owner's face from the next few seconds of frames. Blocks; thread only."""
        if not self.running:
            raise RuntimeError("the camera is off")
        with self._lock:
            self._enroll = []
        time.sleep(seconds)
        with self._lock:
            frames, self._enroll = self._enroll or [], None
        got = self.faceid.enroll(frames[:: max(1, len(frames) // 12)])
        self._set(enrolled=self.faceid.enrolled)
        return got

    def forget_face(self) -> None:
        self.faceid.forget()
        self._set(enrolled=False, owner_here=False)

    # --- the loop -----------------------------------------------------------------------------
    def _run(self) -> None:
        import cv2

        problems = models.ensure(self.model_dir)
        if problems:
            self._set(on=False, error="Couldn't get the camera models: " + "; ".join(problems))
            return
        api = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        cap = cv2.VideoCapture(self.options.index, api)
        if not cap.isOpened():
            self._set(on=False, error="No webcam found. Plug one in and turn the camera on "
                                      "again.")
            return
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self._set(on=True, error="", camera=self.options.index)
        self.on_event("camera.on", {"on": True})
        nxt = {"face": 0.0, "muscles": 0.0, "hand": 0.0, "mood": 0.0}
        last_mood = ""
        fails = 0
        try:
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    fails += 1
                    if fails > 30:
                        self._set(error="The webcam stopped sending pictures.")
                        break
                    time.sleep(0.1)
                    continue
                fails = 0
                with self._lock:
                    self._frame = frame
                    if self._enroll is not None and len(self._enroll) < 120:
                        self._enroll.append(frame.copy())
                now = time.monotonic()
                if now >= nxt["face"]:
                    nxt["face"] = now + FACE_EVERY
                    self._look_face(frame)
                if self.options.mood and self.status.owner_here and now >= nxt["muscles"]:
                    nxt["muscles"] = now + FACE_MUSCLES_EVERY
                    m = self._read_mood(frame)
                    if m and m != last_mood and now >= nxt["mood"]:
                        nxt["mood"], last_mood = now + MOOD_SAY_EVERY, m
                        self.on_event("camera.mood", {"mood": m,
                                                      "detail": self.status.mood_detail})
                if self.options.gestures and self.status.owner_here and now >= nxt["hand"]:
                    nxt["hand"] = now + HAND_EVERY
                    self._read_hand(frame)
                time.sleep(0.03)
        except Exception as exc:  # the camera must never take the engine down
            log.exception("camera loop failed")
            self._set(error=f"The camera stopped: {exc}")
        finally:
            cap.release()
            with self._lock:
                self._frame = None
            self._set(on=False)
            self.on_event("camera.on", {"on": False})

    def _look_face(self, frame: np.ndarray) -> None:
        faces, score = self.faceid.who(frame)
        owner = self.faceid.enrolled and score >= MATCH
        self._set(faces=faces, score=round(score, 2), owner_here=owner)
        if self.options.presence:
            event = self.presence.seen(owner)
            if event:
                self.on_event("camera.presence", {"event": event,
                                                  "away_from": self.presence.away_from})

    def _read_mood(self, frame: np.ndarray) -> str:
        import cv2
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        if self._landmarker is None:
            self._landmarker = vision.FaceLandmarker.create_from_options(
                vision.FaceLandmarkerOptions(
                    base_options=BaseOptions(
                        model_asset_path=str(self.model_dir / "face_landmarker.task")),
                    output_face_blendshapes=True, num_faces=1))
        img = mp.Image(image_format=mp.ImageFormat.SRGB,
                       data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        r = self._landmarker.detect(img)
        if not r.face_blendshapes:
            return ""
        raw = {c.category_name: float(c.score) for c in r.face_blendshapes[0]}
        mood = self.mood.update(raw)
        self._set(mood=mood.name, mood_detail=mood.detail)
        return mood.name

    def _read_hand(self, frame: np.ndarray) -> None:
        import cv2
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        if self._hands is None:
            self._hands = vision.GestureRecognizer.create_from_options(
                vision.GestureRecognizerOptions(base_options=BaseOptions(
                    model_asset_path=str(self.model_dir / "gesture_recognizer.task"))))
        img = mp.Image(image_format=mp.ImageFormat.SRGB,
                       data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        r = self._hands.recognize(img)
        label, score = ("", 0.0)
        if r.gestures and r.gestures[0]:
            top = r.gestures[0][0]
            label, score = top.category_name, float(top.score)
        sign = self.sign.update(label, score)
        if sign:
            self.on_event("camera.sign", {"sign": sign})

    def _set(self, **kw: Any) -> None:
        changed = any(getattr(self.status, k) != v for k, v in kw.items() if k != "score")
        for k, v in kw.items():
            setattr(self.status, k, v)
        if changed:
            self.on_event("camera.status", self.view())

    def view(self) -> dict[str, Any]:
        s = self.status
        return {"on": s.on, "error": s.error, "camera": s.camera, "owner_here": s.owner_here,
                "faces": s.faces, "mood": s.mood, "mood_detail": s.mood_detail,
                "enrolled": s.enrolled, "running": self.running,
                "models_ready": not models.missing(self.model_dir)}

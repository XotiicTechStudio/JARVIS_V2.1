"""The camera's model files: downloaded once from their official homes and checked by SHA-256.

All free, all run on this PC: Google MediaPipe (face tracker with 52 expression scores, hand
gestures, Apache-2.0) and OpenCV Zoo (YuNet face finder, SFace face recogniser, Apache-2.0).
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

import httpx

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModelFile:
    name: str
    url: str
    sha256: str
    size: int


MODELS: dict[str, ModelFile] = {m.name: m for m in (
    ModelFile("face_landmarker.task",
              "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
              "face_landmarker/float16/1/face_landmarker.task",
              "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff", 3_758_596),
    ModelFile("gesture_recognizer.task",
              "https://storage.googleapis.com/mediapipe-models/gesture_recognizer/"
              "gesture_recognizer/float16/1/gesture_recognizer.task",
              "97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482", 8_373_440),
    ModelFile("face_detection_yunet_2023mar.onnx",
              "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/"
              "face_detection_yunet_2023mar.onnx",
              "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4", 232_589),
    ModelFile("face_recognition_sface_2021dec.onnx",
              "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/"
              "face_recognition_sface_2021dec.onnx",
              "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79", 38_696_353),
)}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def missing(folder: Path) -> list[ModelFile]:
    return [m for m in MODELS.values() if not (folder / m.name).is_file()]


def ensure(folder: Path) -> list[str]:
    """Downloads what's missing. Returns problems in plain words (empty = all ready)."""
    folder.mkdir(parents=True, exist_ok=True)
    problems = []
    for m in missing(folder):
        part = folder / (m.name + ".part")
        try:
            with httpx.stream("GET", m.url, follow_redirects=True, timeout=60) as r:
                r.raise_for_status()
                got = 0
                with part.open("wb") as f:
                    for chunk in r.iter_bytes():
                        got += len(chunk)
                        if got > m.size * 2:
                            raise ValueError("bigger than expected")
                        f.write(chunk)
            if sha256(part) != m.sha256:
                raise ValueError("checksum didn't match")
            part.replace(folder / m.name)
            log.info("camera model ready: %s", m.name)
        except (httpx.HTTPError, OSError, ValueError) as exc:
            part.unlink(missing_ok=True)
            problems.append(f"{m.name}: {exc}")
    return problems

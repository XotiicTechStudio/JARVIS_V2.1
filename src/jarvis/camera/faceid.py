"""Knowing the owner by face, in any outfit.

The SFace recogniser turns an aligned face into 128 numbers that depend on the face itself
(eyes, nose, jaw, proportions), not on clothes, hats or the background. Only those numbers are
kept (data/camera/owner.npy), never a photo. He learns from several looks (the first setup
takes a few), and keeps adding new looks while he's sure it's you (glasses on, new haircut,
different light), so he keeps knowing you as you change.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

MATCH = 0.40        # cosine score for "that's the owner" (SFace's own cut-off is 0.363)
SURE = 0.55         # this sure: may learn this look too
MAX_LOOKS = 40
KEEP_FIRST = 10
NEW_LOOK = 0.80     # a look this close to one he has isn't new


def best_score(looks: np.ndarray, feature: np.ndarray) -> float:
    if looks.size == 0:
        return 0.0
    a = looks / np.linalg.norm(looks, axis=1, keepdims=True)
    b = feature.reshape(-1) / max(float(np.linalg.norm(feature)), 1e-9)
    return float((a @ b).max())


class FaceID:
    def __init__(self, folder: Path, model_dir: Path) -> None:
        self.path = folder / "owner.npy"
        self.model_dir = model_dir
        self.looks = np.load(self.path) if self.path.is_file() else np.zeros((0, 128),
                                                                            np.float32)
        self._det: Any = None
        self._rec: Any = None
        self._size: tuple[int, int] = (0, 0)

    @property
    def enrolled(self) -> bool:
        return len(self.looks) > 0

    def _models(self, w: int, h: int) -> tuple[Any, Any]:
        import cv2

        if self._det is None:
            self._det = cv2.FaceDetectorYN.create(
                str(self.model_dir / "face_detection_yunet_2023mar.onnx"), "", (w, h), 0.7)
            self._rec = cv2.FaceRecognizerSF.create(
                str(self.model_dir / "face_recognition_sface_2021dec.onnx"), "")
        if self._size != (w, h):
            self._det.setInputSize((w, h))
            self._size = (w, h)
        return self._det, self._rec

    def faces(self, bgr: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
        """Every face in the frame: (box row from YuNet, 128 numbers)."""
        h, w = bgr.shape[:2]
        det, rec = self._models(w, h)
        _, found = det.detect(bgr)
        out = []
        for row in [] if found is None else found:
            feat = rec.feature(rec.alignCrop(bgr, row))
            out.append((row, feat.reshape(-1).astype(np.float32)))
        return out

    def who(self, bgr: np.ndarray) -> tuple[int, float]:
        """(faces in view, best owner score). Learns new looks while sure."""
        found = self.faces(bgr)
        best = 0.0
        for _, feat in found:
            s = best_score(self.looks, feat)
            if s > best:
                best = s
                if s >= SURE:
                    self._maybe_learn(feat)
        return len(found), best

    def enroll(self, frames: list[np.ndarray]) -> int:
        """Learns the owner from frames with exactly one face. Returns looks kept."""
        got = 0
        for f in frames:
            found = self.faces(f)
            if len(found) == 1:
                self._add(found[0][1])
                got += 1
        self.save()
        return got

    def forget(self) -> None:
        self.looks = np.zeros((0, 128), np.float32)
        self.path.unlink(missing_ok=True)

    def _maybe_learn(self, feat: np.ndarray) -> None:
        if best_score(self.looks, feat) < NEW_LOOK:
            self._add(feat)
            self.save()

    def _add(self, feat: np.ndarray) -> None:
        self.looks = np.vstack([self.looks, feat.reshape(1, -1)]).astype(np.float32)
        if len(self.looks) > MAX_LOOKS:  # the first looks (from setup) always stay
            self.looks = np.delete(self.looks, KEEP_FIRST, axis=0)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        np.save(self.path, self.looks)

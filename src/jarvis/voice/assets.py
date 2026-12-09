"""Voice model files: where they come from and where they live (data/voice). Downloads only
happen when the user asks (Setup Guide / Settings); each file is size-checked."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

log = logging.getLogger(__name__)

HF = "https://huggingface.co"
OWW = "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1"


@dataclass(frozen=True)
class Asset:
    key: str
    url: str
    rel: str          # path under data/voice
    min_bytes: int    # sanity check against truncated/HTML downloads
    group: str        # "tts" | "wake" | "stt"


PIPER = f"{HF}/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium"
WHISPER = f"{HF}/Systran/faster-whisper-base.en/resolve/main"

ASSETS: tuple[Asset, ...] = (
    Asset("voice_alan", f"{PIPER}/en_GB-alan-medium.onnx",
          "tts/en_GB-alan-medium.onnx", 50_000_000, "tts"),
    Asset("voice_alan_cfg", f"{PIPER}/en_GB-alan-medium.onnx.json",
          "tts/en_GB-alan-medium.onnx.json", 1_000, "tts"),
    Asset("voice_alan_card", f"{PIPER}/MODEL_CARD",
          "tts/en_GB-alan-medium.MODEL_CARD.txt", 100, "tts"),
    Asset("wake_jarvis", f"{OWW}/hey_jarvis_v0.1.onnx",
          "wake/hey_jarvis_v0.1.onnx", 1_000_000, "wake"),
    Asset("wake_mel", f"{OWW}/melspectrogram.onnx", "wake/melspectrogram.onnx", 800_000, "wake"),
    Asset("wake_embed", f"{OWW}/embedding_model.onnx",
          "wake/embedding_model.onnx", 1_000_000, "wake"),
    *(Asset(f"stt_{n.split('.')[0]}", f"{WHISPER}/{n}", f"stt/base.en/{n}", m, "stt")
      for n, m in (("model.bin", 100_000_000), ("config.json", 100), ("tokenizer.json", 100_000),
                   ("vocabulary.txt", 100_000))),
)


def voice_dir(data_dir: Path) -> Path:
    return data_dir / "voice"


def missing(data_dir: Path, group: str | None = None) -> list[Asset]:
    root = voice_dir(data_dir)
    return [a for a in ASSETS if (group is None or a.group == group)
            and not ((root / a.rel).is_file() and (root / a.rel).stat().st_size >= a.min_bytes)]


def ready(data_dir: Path, group: str) -> bool:
    return not missing(data_dir, group)


def download(data_dir: Path, assets: list[Asset],
             progress: Callable[[str, int, int], None] | None = None,
             client: httpx.Client | None = None) -> dict[str, str]:
    """Downloads each asset to a .part file, checks its size, then moves it into place.
    Returns {key: sha256}. Raises on any failure (partial files are removed)."""
    root = voice_dir(data_dir)
    own = client is None
    c = client or httpx.Client(follow_redirects=True, timeout=60,
                               headers={"User-Agent": "JARVIS-voice-setup"})
    hashes: dict[str, str] = {}
    try:
        for a in assets:
            dest = root / a.rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            part = dest.with_suffix(dest.suffix + ".part")
            h = hashlib.sha256()
            try:
                with c.stream("GET", a.url) as r:
                    r.raise_for_status()
                    total = int(r.headers.get("content-length") or 0)
                    done = 0
                    with part.open("wb") as f:
                        for chunk in r.iter_bytes(1 << 16):
                            f.write(chunk)
                            h.update(chunk)
                            done += len(chunk)
                            if progress:
                                progress(a.key, done, total)
                if done < a.min_bytes:
                    raise ValueError(f"{a.rel}: download too small ({done} bytes)")
                part.replace(dest)
            except BaseException:
                part.unlink(missing_ok=True)
                raise
            hashes[a.key] = h.hexdigest()
            log.info("voice asset %s ok (%d bytes)", a.rel, dest.stat().st_size)
    finally:
        if own:
            c.close()
    return hashes

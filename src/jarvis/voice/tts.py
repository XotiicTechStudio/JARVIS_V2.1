"""Text to speech with a local British voice (Piper, en_GB "Alan"). Nothing leaves the PC."""

from __future__ import annotations

import logging
import re
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger(__name__)

VOICE = "tts/en_GB-alan-medium.onnx"
MAX_CHARS = 700  # long answers: read the start, the rest stays on screen

_MD = re.compile(r"```.*?```", re.S)
_URL = re.compile(r"https?://\S+")
_JUNK = re.compile(r"[*_#`>|~\[\]]+")
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿️]")


def speakable(text: str) -> str:
    """Strips markdown, code, links and emoji so the voice reads only words."""
    t = _MD.sub(" (code is on screen) ", text)
    t = _URL.sub(" (link on screen) ", t)
    t = _EMOJI.sub("", _JUNK.sub(" ", t))
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > MAX_CHARS:
        cut = t.rfind(". ", 0, MAX_CHARS)
        t = t[: cut + 1 if cut > 200 else MAX_CHARS] + " The rest is on screen, sir."
    return t


def espeak_data() -> Path | None:
    """piper's pronunciation data. Passed explicitly: piper's default is the path on the
    machine it was built on, and if espeak can't find it, it ends the whole process."""
    try:
        import piper_tts
    except ImportError:
        return None
    d = Path(piper_tts.__file__).resolve().parent / "espeak-ng-data"
    if (d / "phontab").is_file():
        return d
    log.error("voice disabled: %s is missing (reinstall JARVIS)", d)
    return None



ENV_STEP = 0.05  # seconds per loudness value sent to the reactor


def envelope(audio: np.ndarray, rate: int, step: float = ENV_STEP) -> list[float]:
    """Loudness of the audio, one 0..1 value per step (RMS, scaled so speech is ~0.5-1)."""
    n = max(1, int(rate * step))
    a = np.asarray(audio, dtype=np.float32).reshape(-1)
    if a.size == 0:
        return []
    k = a.size // n
    blocks = a[: k * n].reshape(k, n) if k else a.reshape(1, -1)
    rms = np.sqrt(np.mean(blocks * blocks, axis=1))
    return [round(float(min(1.0, v * 4.0)), 2) for v in rms]

def fit_output(audio: np.ndarray, rate: int, device_rate: int) -> tuple[np.ndarray, int]:
    """Ready to play cleanly: loud peaks are turned down (not clipped, which crackles), and on
    a Mac the voice is resampled to the speaker's own rate (CoreAudio's own conversion from
    22 kHz sounds rough on many outputs)."""
    audio = np.asarray(audio, dtype=np.float32)
    if device_rate > 0 and device_rate != rate and sys.platform == "darwin" and audio.size:
        from math import gcd

        g = gcd(device_rate, rate)
        try:
            from scipy.signal import resample_poly

            audio = resample_poly(audio, device_rate // g, rate // g).astype(np.float32)
        except ImportError:
            t = np.arange(int(len(audio) * device_rate / rate)) * (rate / device_rate)
            audio = np.interp(t, np.arange(len(audio)), audio).astype(np.float32)
        rate = device_rate
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak > 0.97:  # after resampling, which can overshoot a little
        audio = (audio * (0.97 / peak)).astype(np.float32)
    return audio, rate


def _device_rate(sd: Any) -> int:
    try:
        return int(sd.query_devices(kind="output")["default_samplerate"])
    except Exception:  # noqa: BLE001 - no device info: play as it is
        return 0


class Speaker:
    """Loads the voice on first use; `say` blocks until done (run it in a thread)."""

    muted = False  # desktop audio muted: he stays silent on this PC (Discord is separate)

    def __init__(self, voice_dir: Path) -> None:
        self.dir = voice_dir
        self.path = voice_dir / VOICE
        self._voice: object | None = None
        self._load = threading.Lock()
        self._stop = threading.Event()
        self.volume = 0.8
        self.on_play: Callable[[np.ndarray, int], None] | None = None
        # the reactor pulses with his real loudness: one 0..1 value per ENV_STEP seconds
        self.on_envelope: Callable[[list[float]], None] | None = None
        self.speed = 1.0
        self.variation = True  # natural variation between readings (off = repeatable, for tests)

    def use(self, voice: str) -> bool:
        """Switches to another installed voice (id like en_US-amy-medium). False if its file
        isn't downloaded: the current voice stays."""
        path = self.dir / "tts" / f"{voice}.onnx"
        if not path.is_file():
            return False
        with self._load:
            if path != self.path:
                self.path, self._voice = path, None
        return True

    @property
    def available(self) -> bool:
        return self.path.is_file() and espeak_data() is not None

    def _get(self) -> object:
        with self._load:
            if self._voice is None:
                from piper_tts import PiperVoice

                data = espeak_data()
                if data is None:  # espeak would exit the whole process: refuse instead
                    raise RuntimeError("the voice's espeak-ng-data folder is missing")
                self._voice = PiperVoice.load(self.path, espeak_data_dir=data)
                log.info("voice loaded: %s", self.path.name)
            return self._voice

    def synth(self, text: str) -> tuple[np.ndarray, int]:
        from piper_tts.config import SynthesisConfig

        voice = self._get()
        cfg = SynthesisConfig(length_scale=1.0 / max(0.5, self.speed), volume=1.0)
        if not self.variation:
            cfg.noise_scale = cfg.noise_w_scale = 0.0
        parts, rate = [], 22050
        for chunk in voice.synthesize(text, syn_config=cfg):  # type: ignore[attr-defined]
            parts.append(chunk.audio_float_array)
            rate = chunk.sample_rate
        audio = np.concatenate(parts) if parts else np.zeros(1, np.float32)
        return audio.astype(np.float32), rate

    def say(self, text: str) -> bool:
        """Speaks `text`. Returns False if stopped early or nothing to say."""
        text = speakable(text)
        if not text:
            return False
        self._stop.clear()
        return self.play(*self.synth(text))

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    def reset(self) -> None:
        self._stop.clear()

    def play(self, audio: np.ndarray, rate: int) -> bool:
        """Plays audio and waits for it to finish (False if stop() cut it off)."""
        if self.on_envelope is not None:
            self.on_envelope(envelope(np.clip(audio * self.volume, -1, 1), rate))
        return self._play(audio, rate)

    def _play(self, audio: np.ndarray, rate: int) -> bool:
        """Plays audio and waits for it to finish (False if stop() cut it off)."""
        import sounddevice as sd

        if self._stop.is_set():
            return False
        if self.muted:  # his voice is muted on this PC: no sound (his face still moves)
            return not self._stop.wait(len(audio) / rate)
        audio, rate = fit_output(audio * self.volume, rate, _device_rate(sd))
        sd.play(audio, rate)
        if self.on_play is not None:  # the call ear removes his own voice using this
            self.on_play(audio, rate)
        # wait in small steps so stop() can cut it off
        total = len(audio) / rate
        waited = 0.0
        while waited < total + 0.3:
            if self._stop.wait(0.05):
                sd.stop()
                return False
            waited += 0.05
        sd.stop()
        return True

    def stop(self) -> None:
        self._stop.set()

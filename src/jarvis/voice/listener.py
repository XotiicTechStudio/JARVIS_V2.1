"""Hands-free listening: "Hey Jarvis" wake word (openWakeWord), then the spoken request is
recorded until you stop talking and turned into text (faster-whisper on the CPU, so the GPU
stays free for the AI). The microphone audio never leaves the PC and is not saved."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger(__name__)

RATE = 16_000
BLOCK = 1_280          # 80 ms, what openWakeWord expects
WAKE_THRESHOLD = 0.5
MAX_COMMAND_S = 10.0
SILENCE_END_S = 0.9
NO_SPEECH_GIVE_UP_S = 4.0


def rms(block: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(block.astype(np.float32))))) if block.size else 0.0


class CommandRecorder:
    """Collects audio blocks after the wake word until the speaker goes quiet."""

    def __init__(self, noise_floor: float) -> None:
        self.threshold = max(350.0, noise_floor * 3)
        self.blocks: list[np.ndarray] = []
        self.heard_speech = False
        self.silent_s = 0.0
        self.elapsed = 0.0

    def add(self, block: np.ndarray) -> bool:
        """Returns True when the command is complete."""
        step = len(block) / RATE
        self.elapsed += step
        self.blocks.append(block)
        if rms(block) >= self.threshold:
            self.heard_speech, self.silent_s = True, 0.0
        else:
            self.silent_s += step
        if self.elapsed >= MAX_COMMAND_S:
            return True
        if self.heard_speech:
            return self.silent_s >= SILENCE_END_S
        return self.elapsed >= NO_SPEECH_GIVE_UP_S

    def audio(self) -> np.ndarray:
        if not self.blocks:
            return np.zeros(0, np.float32)
        return np.concatenate(self.blocks).astype(np.float32) / 32768.0


class Listener:
    """Runs on its own thread. Callbacks run on that thread; keep them short."""

    def __init__(self, voice_dir: Path, on_state: Callable[[str], None],
                 on_heard: Callable[[str], None]) -> None:
        self.dir = voice_dir
        self.on_state = on_state
        self.on_heard = on_heard
        self._stop = threading.Event()
        self.muted = threading.Event()  # set while JARVIS speaks, so he doesn't hear himself
        self._thread: threading.Thread | None = None
        self._whisper: Any = None
        self.error: str | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self.error = None
        self._thread = threading.Thread(target=self._run, name="jarvis-listener", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
        self._thread = None

    def transcribe(self, audio: np.ndarray) -> str:
        if self._whisper is None:
            from faster_whisper import WhisperModel
            self._whisper = WhisperModel(str(self.dir / "stt" / "base.en"), device="cpu",
                                         compute_type="int8")
        segments, _ = self._whisper.transcribe(audio, language="en", beam_size=1, vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()

    def _run(self) -> None:
        try:
            import sounddevice as sd
            from openwakeword.model import Model

            wake = self.dir / "wake"
            model = Model(wakeword_models=[str(wake / "hey_jarvis_v0.1.onnx")],
                          melspec_model_path=str(wake / "melspectrogram.onnx"),
                          embedding_model_path=str(wake / "embedding_model.onnx"),
                          inference_framework="onnx")
            floor = 200.0
            recorder: CommandRecorder | None = None
            with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK) as mic:
                self.on_state("listening")
                while not self._stop.is_set():
                    data, _ = mic.read(BLOCK)
                    block = data[:, 0].copy()
                    if self.muted.is_set():
                        recorder = None
                        continue
                    if recorder is None:
                        floor = 0.98 * floor + 0.02 * rms(block)
                        scores = model.predict(block)
                        if max(scores.values(), default=0.0) >= WAKE_THRESHOLD:
                            model.reset()
                            recorder = CommandRecorder(floor)
                            self.on_state("awake")
                        continue
                    if recorder.add(block):
                        audio, recorder = recorder.audio(), None
                        self.on_state("thinking")
                        text = self.transcribe(audio)
                        if text:
                            self.on_heard(text)
                        else:
                            self.on_state("listening")
        except Exception as exc:  # no microphone, driver error, missing files...
            log.exception("listener stopped")
            self.error = str(exc)
            self.on_state("error")
        finally:
            if not self.error:
                self.on_state("off")

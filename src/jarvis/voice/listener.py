"""Hands-free listening: "Hey Jarvis" wake word (openWakeWord), then the spoken request is
recorded until you stop talking and turned into text (faster-whisper on the CPU, so the GPU
stays free for the AI). The microphone audio never leaves the PC and is not saved."""

from __future__ import annotations

import logging
import re
import threading
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger(__name__)

RATE = 16_000
BLOCK = 1_280          # 80 ms, what openWakeWord expects
WAKE_THRESHOLD = 0.5   # sure it was "Jarvis"
CANDIDATE = 0.04       # maybe "Jarvis" said quickly ("Jarvis, open Chrome"): Whisper confirms
PREROLL_S = 2.0        # audio kept from before the wake word, so the name is in the recording
MAX_COMMAND_S = 12.0
SILENCE_END_S = 0.9
NO_SPEECH_GIVE_UP_S = 4.0
FOLLOW_UP_S = 6.0      # after an answer, listen this long for a follow-up without the name

_NAME = re.compile(r"^(.*?)\b(?:hey|okay|ok|hi|yo)?[ ,]*"
                   r"\b(jarvis|jarvas|javis|jervis|jarvi|jarves)\b[\s,.!?:;-]*", re.I)


def split_wake(text: str) -> tuple[bool, str]:
    """('Jarvis, open Chrome.') -> (True, 'open Chrome.'). The name may also come mid-sentence
    ('open Chrome, Jarvis'): then the rest of the sentence is the command."""
    m = _NAME.search(text)
    if not m:
        return False, text.strip()
    rest = (m.group(1) + " " + text[m.end():]).strip(" ,.!?")
    return True, rest


def rms(block: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(block.astype(np.float32))))) if block.size else 0.0


class CommandRecorder:
    """Collects audio blocks after the wake word until the speaker goes quiet."""

    def __init__(self, noise_floor: float, preroll: list[np.ndarray] | None = None,
                 give_up_s: float = NO_SPEECH_GIVE_UP_S) -> None:
        self.threshold = max(350.0, noise_floor * 3)
        self.blocks: list[np.ndarray] = list(preroll or [])
        self.heard_speech = bool(preroll)
        self.silent_s = 0.0
        self.elapsed = 0.0
        self.give_up_s = give_up_s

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
        return self.elapsed >= self.give_up_s

    def audio(self) -> np.ndarray:
        if not self.blocks:
            return np.zeros(0, np.float32)
        return np.concatenate(self.blocks).astype(np.float32) / 32768.0


class Listener:
    """Runs on its own thread. Callbacks run on that thread; keep them short.

    on_heard(text, called): text is the request (may be "" when only the name was said)."""

    def __init__(self, voice_dir: Path, on_state: Callable[[str], None],
                 on_heard: Callable[[str], None]) -> None:
        self.dir = voice_dir
        self.on_state = on_state
        self.on_heard = on_heard
        self._stop = threading.Event()
        self.muted = threading.Event()  # set while JARVIS speaks, so he doesn't hear himself
        self._follow = threading.Event()  # listen for a request without the name next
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

    def follow_up(self) -> None:
        """Next thing said (within FOLLOW_UP_S) is a request, no name needed."""
        self._follow.set()

    def transcribe(self, audio: np.ndarray) -> str:
        if self._whisper is None:
            from faster_whisper import WhisperModel
            self._whisper = WhisperModel(str(self.dir / "stt" / "base.en"), device="cpu",
                                         compute_type="int8")
        segments, _ = self._whisper.transcribe(audio, language="en", beam_size=1, vad_filter=True,
                                               initial_prompt="Jarvis")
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
            pre: deque[np.ndarray] = deque(maxlen=int(PREROLL_S * RATE / BLOCK))
            recorder: CommandRecorder | None = None
            sure = follow = False
            with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK) as mic:
                self.on_state("listening")
                while not self._stop.is_set():
                    data, _ = mic.read(BLOCK)
                    block = data[:, 0].copy()
                    if self.muted.is_set():
                        recorder = None
                        pre.clear()
                        continue
                    if recorder is None:
                        if self._follow.is_set():
                            self._follow.clear()
                            recorder = CommandRecorder(floor, give_up_s=FOLLOW_UP_S)
                            sure = follow = True
                            recorder.add(block)
                            continue
                        floor = 0.98 * floor + 0.02 * rms(block)
                        pre.append(block)
                        score = max(model.predict(block).values(), default=0.0)
                        if score >= CANDIDATE:
                            model.reset()
                            sure, follow = score >= WAKE_THRESHOLD, False
                            recorder = CommandRecorder(floor, preroll=list(pre))
                            pre.clear()
                            if sure:
                                self.on_state("awake")
                        continue
                    if recorder.add(block):
                        done, recorder = recorder, None
                        self._finish(done, sure, follow)
        except Exception as exc:  # no microphone, driver error, missing files...
            log.exception("listener stopped")
            self.error = str(exc)
            self.on_state("error")
        finally:
            if not self.error:
                self.on_state("off")

    def _finish(self, rec: CommandRecorder, sure: bool, follow: bool) -> None:
        if follow and not rec.heard_speech:
            self.on_state("listening")  # no follow-up: back to waiting for the name
            return
        if sure:
            self.on_state("thinking")
        text = self.transcribe(rec.audio())
        called, request = split_wake(text)
        if follow:
            called, request = True, (request if called else text.strip(" ,.!?"))
        if not called:  # sound-alikes ("Charvis") can score high: the name must be in the words
            log.debug("wake candidate rejected: %r", text[:60])
            if sure:
                self.on_state("listening")
            return  # not for JARVIS: stay quiet
        self.on_heard(request)

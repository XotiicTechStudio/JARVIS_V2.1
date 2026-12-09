"""Hands-free listening: "Hey Jarvis" wake word (openWakeWord), then the spoken request is
recorded until you stop talking and turned into text (faster-whisper on the CPU, so the GPU
stays free for the AI). The microphone audio never leaves the PC and is not saved."""

from __future__ import annotations

import contextlib
import logging
import queue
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
BARGE_THRESHOLD = 0.75  # while JARVIS talks (his voice is in the room too): be stricter
CANDIDATE = 0.04       # maybe "Jarvis" said quickly ("Jarvis, open Chrome"): Whisper confirms
PREROLL_S = 2.0        # audio kept from before the wake word, so the name is in the recording
MAX_COMMAND_S = 15.0
SILENCE_END_S = 1.6    # a pause this long means you've finished (shorter cut people off)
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
        self.announced = False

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


class _Channel:
    """One ear: its own wake detector, noise floor, pre-roll and recording."""

    def __init__(self, name: str, model: Any) -> None:
        self.name, self.model = name, model
        self.floor = 200.0
        self.pre: deque[np.ndarray] = deque(maxlen=int(PREROLL_S * RATE / BLOCK))
        self.recorder: CommandRecorder | None = None
        self.sure = self.follow = False


class PcAudio:
    """What the PC plays (Discord calls, videos...), captured from the default speakers
    with Windows loopback, as 16 kHz mono blocks. Runs on its own thread."""

    def __init__(self) -> None:
        self._q: queue.Queue[np.ndarray] = queue.Queue(maxsize=100)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.error: str | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="jarvis-pc-audio", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)

    def drain(self) -> list[np.ndarray]:
        out = []
        while True:
            try:
                out.append(self._q.get_nowait())
            except queue.Empty:
                return out

    def _run(self) -> None:
        try:
            import ctypes
            import sys
            import warnings

            if "soundcard" in sys.modules:
                # soundcard sets up Windows audio (COM) only for the thread that first imports
                # it; a later thread must do it itself. Doing it before that first import makes
                # soundcard fail ("Error 0x100000001"), so only here.
                with contextlib.suppress(Exception):
                    ctypes.windll.ole32.CoInitializeEx(None, 0)  # type: ignore[attr-defined]
            import soundcard as sc

            spk = sc.default_speaker()
            loop = sc.get_microphone(id=str(spk.name), include_loopback=True)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # "data discontinuity" while nothing plays
                with loop.recorder(samplerate=RATE, channels=1, blocksize=BLOCK) as rec:
                    while not self._stop.is_set():
                        data = rec.record(numframes=BLOCK)
                        block = (np.clip(data[:, 0], -1, 1) * 32767).astype(np.int16)
                        try:
                            self._q.put_nowait(block)
                        except queue.Full:  # busy transcribing: drop the oldest audio
                            with contextlib.suppress(queue.Empty):
                                self._q.get_nowait()
                            self._q.put_nowait(block)
        except Exception as exc:
            self.error = str(exc)


class Listener:
    """Runs on its own thread. Callbacks run on that thread; keep them short.

    on_heard(text, called): text is the request (may be "" when only the name was said)."""

    def __init__(self, voice_dir: Path, on_state: Callable[[str], None],
                 on_heard: Callable[[str], None],
                 on_interrupt: Callable[[], None] | None = None,
                 on_heard_pc: Callable[[str], None] | None = None) -> None:
        self.dir = voice_dir
        self.on_state = on_state
        self.on_heard = on_heard
        self.on_interrupt = on_interrupt
        self.on_heard_pc = on_heard_pc
        self.hear_pc = threading.Event()  # also listen to what the PC plays (opt-in)
        self._follow_pc = threading.Event()
        # set while JARVIS speaks a sentence without his own name: "Jarvis" then interrupts him
        self.barge = threading.Event()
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

    def follow_up_pc(self) -> None:
        self._follow_pc.set()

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

            mic_ch = _Channel("mic", self._wake_model())
            pc_ch: _Channel | None = None
            pc: PcAudio | None = None
            with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK) as mic:
                self.on_state("listening")
                while not self._stop.is_set():
                    data, _ = mic.read(BLOCK)
                    self._step(mic_ch, data[:, 0].copy())
                    if self.hear_pc.is_set() and pc is None:
                        pc = PcAudio()
                        pc.start()
                        pc_ch = _Channel("pc", self._wake_model())
                    elif not self.hear_pc.is_set() and pc is not None:
                        pc.stop()
                        pc, pc_ch = None, None
                    if pc is not None and pc_ch is not None:
                        if pc.error:
                            log.warning("PC audio stopped: %s", pc.error)
                            self.hear_pc.clear()
                        for block in pc.drain():
                            self._step(pc_ch, block)
            if pc is not None:
                pc.stop()
        except Exception as exc:  # no microphone, driver error, missing files...
            log.exception("listener stopped")
            self.error = str(exc)
            self.on_state("error")
        finally:
            if not self.error:
                self.on_state("off")

    def _wake_model(self) -> Any:
        from openwakeword.model import Model

        wake = self.dir / "wake"
        return Model(wakeword_models=[str(wake / "hey_jarvis_v0.1.onnx")],
                     melspec_model_path=str(wake / "melspectrogram.onnx"),
                     embedding_model_path=str(wake / "embedding_model.onnx"),
                     inference_framework="onnx")

    def _step(self, ch: _Channel, block: np.ndarray) -> None:
        """One 80 ms block from one ear (your mic, or the PC's audio)."""
        follow_flag = self._follow if ch.name == "mic" else self._follow_pc
        if self.muted.is_set():  # JARVIS is talking (and the PC ear hears him loudest)
            ch.recorder = None
            ch.pre.clear()
            if (ch.name == "mic" and self.barge.is_set() and self.on_interrupt is not None):
                score = max(ch.model.predict(block).values(), default=0.0)
                if score >= BARGE_THRESHOLD:
                    ch.model.reset()
                    self.barge.clear()
                    self.on_interrupt()
                    self._follow.set()  # what is said next is the new request
                    self.on_state("awake")
            return
        if ch.recorder is None:
            if follow_flag.is_set():
                follow_flag.clear()
                ch.recorder = CommandRecorder(ch.floor, give_up_s=FOLLOW_UP_S)
                ch.sure = ch.follow = True
                ch.recorder.add(block)
                return
            ch.floor = 0.98 * ch.floor + 0.02 * rms(block)
            ch.pre.append(block)
            score = max(ch.model.predict(block).values(), default=0.0)
            if score >= CANDIDATE:
                ch.model.reset()
                ch.sure, ch.follow = score >= WAKE_THRESHOLD, False
                ch.recorder = CommandRecorder(ch.floor, preroll=list(ch.pre))
                ch.pre.clear()
                if ch.sure:
                    self.on_state("awake")
            return
        rec = ch.recorder
        if rec.add(block):
            done, ch.recorder = rec, None
            self._finish(done, ch.sure, ch.follow, ch.name)
        elif (ch.name == "mic" and (ch.sure or ch.follow) and not rec.announced
              and rec.silent_s == 0.0 and rec.elapsed > 0.3):
            rec.announced = True
            self.on_state("hearing")  # show that he's taking in what you say

    def _finish(self, rec: CommandRecorder, sure: bool, follow: bool, source: str = "mic") -> None:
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
        if source == "pc":
            if self.on_heard_pc is not None:
                self.on_heard_pc(request)
            return
        self.on_heard(request)

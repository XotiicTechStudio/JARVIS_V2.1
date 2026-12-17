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
BARGE_THRESHOLD = 0.45  # while JARVIS talks: a plain "Jarvis" (the model is trained on
                        # "Hey Jarvis") rarely scored the old 0.75 with his voice in the room,
                        # so saying his name didn't stop him. His own sentences that contain
                        # "Jarvis" never arm this (service._barge).
CANDIDATE = 0.04       # maybe "Jarvis" said quickly ("Jarvis, open Chrome"): Whisper confirms
PREROLL_S = 2.0        # audio kept from before the wake word, so the name is in the recording
MAX_COMMAND_S = 15.0
SILENCE_END_S = 1.6    # a pause this long means you've finished (shorter cut people off)
NO_SPEECH_GIVE_UP_S = 5.0  # after "Jarvis", how long he waits for you to start talking
FOLLOW_UP_S = 5.0   # after an answer, listen this long for a follow-up without the name
SCAN_GAP = 6          # blocks of quiet (~0.5 s) that end a piece of call speech
SCAN_MAX = 100        # longest piece (~8 s) ...
SCAN_MAX_MUTED = 60   # ... and while he talks (~4.8 s, so a "Jarvis" cuts in fast)
JOIN_S = 1.0          # a pause shorter than this (on top of SCAN_GAP) = same sentence
MAX_CALL_REQUEST_S = 8.0  # words added to a call request after the name, at most
SENTENCE_END_S = 0.9  # quiet after the last piece before a call request is sent
PC_FOLLOW_S = 8.0   # the call gets 8 s for a follow-up without the name (Discord + Whisper
                    # delay eat ~3 s of it, so it feels like 5)
BARE_NAME_S = 1.5   # "Jarvis" then quiet this long: he says "Yes?" and waits for the question

JARVIS_SPELLINGS = ("jarvis", "jarvas", "javis", "jervis", "jarvi", "jarves", "jarvus",
                    "jarviz", "jarvice", "jarbis")


# names Whisper doesn't know: said in the hint it reads first, and fixed after when misheard
PROMPT = "Jarvis, NEXORA, AnkerMake M5, eufyMake, Agent World."
_MISHEARD = [
    (re.compile(r"\b(?:nick|next|necks|nex|knicks|nik|mix)[\s'-]*"
                r"(?:s?[sz]ora|zorra|sorra|or a|ora)\b"
                r"|\bnexor(?:a|ah)?\b|\bnixora\b|\bnexzora\b", re.I), "NEXORA"),
    (re.compile(r"\banchor ?make\b|\banker make\b", re.I), "AnkerMake"),
]


def fix_words(text: str) -> str:
    for pat, word in _MISHEARD:
        text = pat.sub(word, text)
    return text


def name_pattern(call_name: str) -> re.Pattern[str]:
    """The regex that finds the assistant's name in what was heard (plus common mishearings
    of "Jarvis")."""
    name = call_name.strip().lower()
    words = JARVIS_SPELLINGS if name == "jarvis" else (re.escape(name),)
    return re.compile(r"^(.*?)\b(?:hey|okay|ok|hi|yo)?[ ,]*\b(" + "|".join(words) + r")\b"
                      r"[\s,.!?:;-]*", re.I)


_NAME = name_pattern("jarvis")
CALL_NAME = "jarvis"


def set_call_name(call_name: str) -> None:
    """The name people say to talk to him (the user can rename him)."""
    global _NAME, CALL_NAME
    CALL_NAME = call_name.strip().lower() or "jarvis"
    _NAME = name_pattern(CALL_NAME)


def uses_wake_model() -> bool:
    """The instant wake-word model only knows "Jarvis"; any other name is found by reading
    the words (a little more CPU)."""
    return CALL_NAME == "jarvis"


def worth_answering(text: str) -> bool:
    """A follow-up without the name must be real words: not laughter or one-word noise."""
    words = re.findall(r"[a-z']+", text.lower())
    return len(words) >= 2 and not all(w.startswith(("ha", "lol", "lmao", "heh")) for w in words)


def near_name(text: str, first_only: bool = False) -> tuple[bool, str]:
    """A close mishearing of the name ("Garvis", "Jarviss") as one word: only used when the
    wake-word detector was already sure, so it can't turn random speech into a request.
    Strict enough that "Charvis" and "Travis" don't count."""
    from difflib import SequenceMatcher

    words = re.findall(r"[A-Za-z']+|[^A-Za-z']+", text)
    seen = 0
    for i, w in enumerate(words):
        lw = w.lower().strip("'")
        if lw.isalpha():
            seen += 1
            if first_only and seen > 2:   # only "Garvis, ..." or "hey Garvis, ..."
                break
        if len(lw) >= 4 and SequenceMatcher(None, lw, CALL_NAME).ratio() >= 0.8:
            rest = "".join(words[:i] + words[i + 1:])
            return True, re.sub(r"\s+", " ", rest).strip(" ,.!?")
    return False, text.strip()


def split_wake(text: str) -> tuple[bool, str]:
    """('Jarvis, open Chrome.') -> (True, 'open Chrome.'). The name may also come mid-sentence
    ('open Chrome, Jarvis'): then the rest of the sentence is the command."""
    m = _NAME.search(text)
    if not m:
        return False, text.strip()
    rest = (m.group(1) + " " + text[m.end():]).strip(" ,.!?")
    return True, rest



def refresh_devices(sd: Any) -> None:
    """PortAudio only sees devices that existed when it started: restart it so a headset that
    came back (or the new default mic) can be opened."""
    with contextlib.suppress(Exception):
        sd._terminate()
        sd._initialize()

class AutoGain:
    """Makes a quiet mic loud enough for the wake word and Whisper: follows how loud your
    speech is and boosts it towards a normal level (up to 8x). gain>0 fixes the boost."""

    TARGET = 3500.0

    def __init__(self) -> None:
        self.fixed = 0.0   # 0 = automatic
        self.floor = 200.0
        self.speech = 1500.0
        self.gain = 1.0

    def __call__(self, block: np.ndarray) -> np.ndarray:
        level = rms(block)
        if level < self.floor * 3:  # background: track the noise floor
            self.floor = min(level + 1.0, 0.995 * self.floor + 0.005 * level)
        else:
            self.floor *= 1.001
        if level > max(self.floor * 3, 120):  # someone is talking
            self.speech = 0.9 * self.speech + 0.1 * level
        # automatic boost capped at 3x: more also lifts the call leaking out of headphones
        self.gain = self.fixed if self.fixed > 0 else min(3.0, max(1.0, self.TARGET / self.speech))
        if self.gain == 1.0:
            return block
        return np.clip(block.astype(np.float32) * self.gain, -32768, 32767).astype(np.int16)


def rms(block: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(block.astype(np.float32))))) if block.size else 0.0


class CommandRecorder:
    """Collects audio blocks after the wake word until the speaker goes quiet."""

    def __init__(self, noise_floor: float, preroll: list[np.ndarray] | None = None,
                 give_up_s: float = NO_SPEECH_GIVE_UP_S,
                 is_speech: Callable[[np.ndarray], bool] | None = None) -> None:
        self.threshold = max(350.0, noise_floor * 3)
        self.is_speech = is_speech  # words only (PC audio): game sounds/music don't count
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
        loud = self.is_speech(block) if self.is_speech else rms(block) >= self.threshold
        if loud:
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


class SpeechDetector:
    """Silero VAD (ships with faster-whisper): how likely a block is human speech.
    Game sounds, gunshots and music score near 0; ~0.2 ms per block."""

    def __init__(self) -> None:
        from faster_whisper.vad import get_vad_model
        self._model = get_vad_model()
        self._tail = np.zeros(256, np.float32)
        self.last = 0.0

    def prob(self, block: np.ndarray) -> float:
        x = np.concatenate([self._tail, block.astype(np.float32) / 32768.0])  # 1536 = 3 x 512
        self._tail = x[-256:]
        self.last = float(np.max(self._model(x)))
        return self.last

    def __call__(self, block: np.ndarray) -> bool:
        return self.last >= 0.5


class EchoRef:
    """What JARVIS played lately (16 kHz, with start times). The call ear is the PC's exact
    digital output, so his own voice can be subtracted from it, leaving the other voices."""

    KEEP_S = 30.0

    def __init__(self) -> None:
        self._clips: list[tuple[float, np.ndarray]] = []
        self._lock = threading.Lock()

    def add(self, audio: np.ndarray, rate: int, at: float | None = None) -> None:
        import time

        at = time.monotonic() if at is None else at
        x = np.interp(np.arange(0, len(audio), rate / RATE), np.arange(len(audio)),
                      audio.astype(np.float32)).astype(np.float32)
        with self._lock:
            self._clips = [c for c in self._clips if at - c[0] < self.KEEP_S] + [(at, x)]

    def window(self, start: float, end: float) -> np.ndarray:
        out = np.zeros(max(0, int((end - start) * RATE)), np.float32)
        with self._lock:
            clips = list(self._clips)
        for t, x in clips:
            i = int((t - start) * RATE)
            a, b = max(0, i), min(len(out), i + len(x))
            if a < b:
                out[a:b] += x[a - i:b - i]
        return out


def cancel_echo(seg: np.ndarray, ref: np.ndarray, win: int = 4000) -> np.ndarray:
    """seg minus his own voice: finds where ref lines up (FFT), then per 0.25 s the best
    small shift and gain, and subtracts it."""
    if len(ref) < len(seg) or not np.any(ref):
        return seg
    n = 1 << int(np.ceil(np.log2(len(seg) + len(ref))))
    c = np.fft.irfft(np.conj(np.fft.rfft(seg, n)) * np.fft.rfft(ref, n), n)
    off = int(np.argmax(c[:len(ref) - len(seg) + 1]))  # seg[t] ~ g * ref[t + off]
    out = seg.astype(np.float32).copy()
    for s in range(0, len(seg), win):
        e = min(len(seg), s + win)
        best: tuple[float, np.ndarray] | None = None
        for d in range(-40, 41, 2):
            st = s + off + d
            if st < 0 or st + (e - s) > len(ref):
                continue
            rr = ref[st:st + e - s]
            g = float(np.dot(out[s:e], rr) / (np.dot(rr, rr) + 1e-9))
            res = out[s:e] - g * rr
            en = float(np.dot(res, res))
            if best is None or en < best[0]:
                best = (en, res)
        if best is not None:
            out[s:e] = best[1]
    return out


class _Channel:
    """One ear: its own wake detector, noise floor, pre-roll and recording."""

    def __init__(self, name: str, model: Any) -> None:
        self.name, self.model = name, model
        self.floor = 200.0
        self.pre: deque[np.ndarray] = deque(maxlen=int(PREROLL_S * RATE / BLOCK))
        self.recorder: CommandRecorder | None = None
        self.sure = self.follow = False
        self.speech: SpeechDetector | None = None  # set for the PC ear: words only
        self.since_speech = 99.0                    # seconds since words were last heard
        self.scan: list[np.ndarray] = []            # call speech while JARVIS talks
        self.scan_gap = 0
        self.scan_muted = False
        self.tail: deque[np.ndarray] = deque(maxlen=4)
        self.vad: SpeechDetector | None = None  # mic, custom name: finds speech to read
        self.quiet_blocks = 99


class PcAudio:
    """What the PC plays (Discord calls, videos...), captured with Windows loopback from EVERY
    output device and mixed, as 16 kHz mono blocks. All devices because a Bluetooth headset
    moves call audio to its hands-free output as soon as its mic is in use."""

    RESCAN_S = 5.0

    def __init__(self) -> None:
        self._q: queue.Queue[tuple[str, np.ndarray]] = queue.Queue(maxsize=400)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._pending: dict[str, deque[np.ndarray]] = {}
        self.error: str | None = None
        self.device = ""

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="jarvis-pc-audio", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)

    def drain(self) -> list[np.ndarray]:
        """Blocks so far, devices mixed together."""
        while True:
            try:
                name, block = self._q.get_nowait()
            except queue.Empty:
                break
            self._pending.setdefault(name, deque(maxlen=100)).append(block)
        out: list[np.ndarray] = []
        while True:
            ready = [d.popleft() for d in self._pending.values() if d]
            if not ready:
                return out
            mix = np.sum([b.astype(np.int32) for b in ready], axis=0)
            out.append(np.clip(mix, -32768, 32767).astype(np.int16))

    def _run(self) -> None:
        """Keeps one capture thread per output device; rescans for new/removed devices."""
        try:
            import time

            self._com()
            import soundcard as sc

            workers: dict[str, tuple[threading.Event, threading.Thread]] = {}
            while not self._stop.is_set():
                names = {str(spk.name) for spk in sc.all_speakers()}
                self.device = ", ".join(sorted(names))[:120]
                for gone in set(workers) - names:
                    workers.pop(gone)[0].set()
                for name in names - set(workers):
                    stop = threading.Event()
                    t = threading.Thread(target=self._capture, args=(name, stop),
                                         name="jarvis-pc-audio-dev", daemon=True)
                    t.start()
                    workers[name] = (stop, t)
                time.sleep(self.RESCAN_S)
            for stop, _t in workers.values():
                stop.set()
        except Exception as exc:
            self.error = str(exc)

    @staticmethod
    def _com() -> None:
        import ctypes
        import sys

        if sys.platform == "win32" and "soundcard" in sys.modules:
            # soundcard sets up Windows audio (COM) only for the thread that first imports
            # it; a later thread must do it itself. Doing it before that first import makes
            # soundcard fail ("Error 0x100000001"), so only here.
            with contextlib.suppress(Exception):
                ctypes.windll.ole32.CoInitializeEx(None, 0)  # type: ignore[attr-defined]

    def _capture(self, name: str, stop: threading.Event) -> None:
        import warnings

        try:
            self._com()
            import soundcard as sc

            loop = sc.get_microphone(id=name, include_loopback=True)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # "data discontinuity" while nothing plays
                with loop.recorder(samplerate=RATE, channels=1, blocksize=BLOCK) as rec:
                    while not stop.is_set() and not self._stop.is_set():
                        data = rec.record(numframes=BLOCK)
                        block = (np.clip(data[:, 0], -1, 1) * 32767).astype(np.int16)
                        if not np.any(block):
                            continue  # silent device: don't hold the mix back
                        try:
                            self._q.put_nowait((name, block))
                        except queue.Full:
                            with contextlib.suppress(queue.Empty):
                                self._q.get_nowait()
                            self._q.put_nowait((name, block))
        except Exception as exc:
            log.info("PC audio: %s not captured (%s)", name, exc)


class Listener:
    """Runs on its own thread. Callbacks run on that thread; keep them short.

    on_heard(text, called): text is the request (may be "" when only the name was said)."""

    def __init__(self, voice_dir: Path, on_state: Callable[[str], None],
                 on_heard: Callable[[str], None],
                 on_interrupt: Callable[[], None] | None = None,
                 on_heard_pc: Callable[[str], None] | None = None,
                 on_pc_level: Callable[[bool, float, str], None] | None = None) -> None:
        self.dir = voice_dir
        self.on_state = on_state
        self.on_heard = on_heard
        self.on_interrupt = on_interrupt
        self.on_heard_pc = on_heard_pc
        self.on_barge_pc: Callable[[str], None] | None = None  # a request that cut him off
        self.on_pc_level = on_pc_level  # (ear on?, loudness 0-1) about twice a second
        # every raw mic block (int16), for the double-clap detector; never kept
        self.on_block: Callable[[np.ndarray], None] | None = None
        self.hear_pc = threading.Event()  # also listen to what the PC plays (opt-in)
        self.mic_muted = threading.Event()  # muted: mic audio is read and thrown away
        self._follow_pc = threading.Event()
        self._pc_seq = 0
        self._pc_follow_seq = 0
        self._pc_follow_until = 0.0
        self._pc_jobs: queue.Queue[tuple[int, np.ndarray, float, bool]] | None = None
        self._pc_done = threading.Event()
        self._pc_pending: str | None = None  # a call request still being spoken
        self._pc_pending_end = 0.0
        self._pc_pending_start = 0.0
        self._pc_pending_at = 0.0
        self._whisper_call: Any = None
        self._call_lock = threading.Lock()
        self._whisper_lock = threading.Lock()
        # set while JARVIS speaks a sentence without his own name: "Jarvis" then interrupts him
        self.barge = threading.Event()
        self._stop = threading.Event()
        self.echo = EchoRef()   # what he said, to take his voice out of the call audio
        self.gain = AutoGain()
        # the call audio of the last 30 s (memory only): a "mic" request whose words were just
        # playing in the call leaked from the headphones into the mic, so it's not the user
        self._recent_pc: deque[tuple[float, np.ndarray]] = deque(maxlen=int(30 * RATE / BLOCK))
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
        """The next piece of call speech (within PC_FOLLOW_S) is a request, no name needed."""
        import time

        self._pc_follow_seq = self._pc_seq + 1
        self._pc_follow_until = time.monotonic() + PC_FOLLOW_S
        self.on_state("follow")  # the reactor shows he's still listening

    def follow_up(self) -> None:
        """Next thing said (within FOLLOW_UP_S) is a request, no name needed."""
        self._follow.set()

    def transcribe(self, audio: np.ndarray, careful: bool = False) -> str:
        """Speech to text. careful=True (call audio: compressed, quieter, several voices)
        evens out the loudness and tries several readings (beam search) for accuracy."""
        if careful and len(audio):
            peak = float(np.max(np.abs(audio)))
            if 0.0 < peak < 0.9:
                audio = audio * min(10.0, 0.9 / peak)
        # the mic and the call each have their own copy of the model, so a busy call never
        # makes your own words wait
        with self._call_lock if careful else self._whisper_lock:
            model = self._whisper_call if careful else self._whisper
            if model is None:
                from faster_whisper import WhisperModel
                model = WhisperModel(str(self.dir / "stt" / "base.en"), device="cpu",
                                     compute_type="int8", cpu_threads=4)
                if careful:
                    self._whisper_call = model
                else:
                    self._whisper = model
            segments, _ = model.transcribe(
                audio, language="en", beam_size=1, vad_filter=True, initial_prompt=PROMPT,
                hotwords="Jarvis" if careful else None)
            return fix_words(" ".join(s.text.strip() for s in segments).strip())

    def _run(self) -> None:
        try:
            import time

            import sounddevice as sd

            mic_ch = _Channel("mic", self._wake_model())
            self._pc_jobs, self._pc_done = queue.Queue(maxsize=8), threading.Event()
            worker = threading.Thread(target=self._pc_worker, name="jarvis-call-ear", daemon=True)
            worker.start()
            pc_ch: _Channel | None = None
            pc: PcAudio | None = None
            pc_retry_at = 0.0
            peak, n_pc = 0.0, 0
            lost = 0  # failed tries to (re)open the mic in a row
            while not self._stop.is_set():
                try:
                    with sd.InputStream(samplerate=RATE, channels=1, dtype="int16",
                                        blocksize=BLOCK) as mic:
                        if lost or self.error:
                            log.info("microphone back")
                        lost, self.error = 0, None
                        self.on_state("listening")
                        while not self._stop.is_set():
                            data, _ = mic.read(BLOCK)  # still read: it paces this loop
                            if not self.mic_muted.is_set():  # muted: never processed or kept
                                raw = data[:, 0].copy()
                                if self.on_block is not None:
                                    try:
                                        self.on_block(raw)
                                    except Exception:  # a clap check must never stop hearing
                                        log.exception("mic block hook failed")
                                self._step(mic_ch, self.gain(raw))
                            now = time.monotonic()
                            if self.hear_pc.is_set() and pc is None and now >= pc_retry_at:
                                pc = PcAudio()
                                pc.start()
                                pc_ch = _Channel("pc", None)  # words only: no wake-word model
                                pc_ch.speech = SpeechDetector()
                            elif not self.hear_pc.is_set() and pc is not None:
                                pc.stop()
                                pc, pc_ch = None, None
                                if self.on_pc_level is not None:
                                    self.on_pc_level(False, 0.0, "")
                            if pc is None or pc_ch is None:
                                continue
                            if pc.error:  # headset switched / device gone: retry shortly
                                log.warning("PC audio stopped, retrying in 3 s: %s", pc.error)
                                pc.stop()
                                pc, pc_ch, pc_retry_at = None, None, now + 3.0
                                continue
                            for block in pc.drain():
                                self._recent_pc.append((now, block))
                                self._step(pc_ch, block)
                                if pc_ch.since_speech == 0.0:  # count words, not game noise
                                    peak = max(peak, rms(block))
                                n_pc += 1
                            if n_pc >= 6 and self.on_pc_level is not None:  # ~0.5 s
                                self.on_pc_level(True, min(1.0, peak / 6000.0), pc.device)
                                peak, n_pc = 0.0, 0
                except sd.PortAudioError as exc:
                    # no mic, or it went away (Bluetooth headset switching mode, unplugged):
                    # reopen it instead of going deaf until a restart
                    lost += 1
                    if lost == 1:
                        log.warning("microphone lost, reconnecting: %s", exc)
                        self.error = "Microphone disconnected: reconnecting..."
                        self.on_state("error")
                    self._stop.wait(2.0)
                    refresh_devices(sd)
            if pc is not None:
                pc.stop()
            self._pc_done.set()
            worker.join(timeout=30)  # finish what the call already said
            self._pc_jobs = None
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
        if ch.speech is not None:
            words = ch.speech.prob(block) >= 0.5
            ch.since_speech = 0.0 if words else ch.since_speech + len(block) / RATE
        if ch.speech is not None:  # the call: every stretch of speech is read as words
            self._scan_pc(ch, block)
            return
        if self.muted.is_set():  # JARVIS is talking: your mic can say "Jarvis" to cut him off
            ch.recorder = None
            ch.pre.clear()
            if self.barge.is_set() and self.on_interrupt is not None:
                score = max(ch.model.predict(block).values(), default=0.0)
                if score >= BARGE_THRESHOLD:
                    ch.model.reset()
                    self.barge.clear()
                    self.on_interrupt()
                    follow_flag.set()  # what is said next (on that ear) is the new request
                    self.on_state("awake")
            return
        if ch.recorder is None:
            if follow_flag.is_set():
                follow_flag.clear()
                # you get 5 s for more; the call only gets to finish the same sentence, so
                # every request from the call has "Jarvis" in it
                ch.recorder = CommandRecorder(ch.floor, is_speech=ch.speech,
                                              give_up_s=FOLLOW_UP_S if ch.name == "mic"
                                              else PC_FOLLOW_S)
                ch.sure = ch.follow = True
                ch.recorder.add(block)
                if ch.name == "mic":
                    self.on_state("follow")  # 5 s for more, no name needed; then standby
                return
            ch.floor = 0.98 * ch.floor + 0.02 * rms(block)
            ch.pre.append(block)
            if uses_wake_model():
                score = max(ch.model.predict(block).values(), default=0.0)
            else:  # a custom name: every new stretch of speech is read to look for it
                if ch.vad is None:
                    ch.vad = SpeechDetector()
                talking = ch.vad.prob(block) >= 0.5
                score = CANDIDATE if talking and ch.quiet_blocks >= 6 else 0.0
                ch.quiet_blocks = 0 if talking else ch.quiet_blocks + 1
            if score >= CANDIDATE and ch.speech is not None and ch.since_speech > 1.0:
                return  # PC ear: a "Jarvis"-ish sound with no words around it (game noise)
            if score >= CANDIDATE:
                if uses_wake_model():
                    ch.model.reset()
                ch.sure, ch.follow = score >= WAKE_THRESHOLD, False
                ch.recorder = CommandRecorder(ch.floor, preroll=list(ch.pre),
                                              is_speech=ch.speech)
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

    def _scan_pc(self, ch: _Channel, block: np.ndarray) -> None:
        """Cuts the call's speech into pieces at each short pause and hands each piece to the
        call worker, which reads the words. No wake-word step: Discord's audio often fools it,
        and waiting for the whole call to go quiet made answers slow."""
        import time

        muted = self.muted.is_set()
        if ch.since_speech == 0.0:
            if not ch.scan:
                ch.scan = list(ch.tail)  # audio from just before: keep "Jarvis" whole
                ch.scan_muted = False
            ch.scan.append(block)
            ch.scan_gap = 0
        elif ch.scan:
            ch.scan.append(block)
            ch.scan_gap += 1
        else:
            ch.tail.append(block)
            return
        ch.scan_muted = ch.scan_muted or muted
        longest = SCAN_MAX_MUTED if ch.scan_muted else SCAN_MAX
        if ch.scan_gap < SCAN_GAP and len(ch.scan) < longest:
            return
        pcm, was_muted = np.concatenate(ch.scan), ch.scan_muted
        ch.scan, ch.scan_gap = [], 0
        if was_muted and not self.barge.is_set():
            return  # his own sentence that says "Jarvis": nobody may cut that one off
        self._pc_seq += 1
        job = (self._pc_seq, pcm, time.monotonic(), was_muted)
        if self._pc_jobs is None:
            self._pc_heard(*job)  # no worker thread (tests): right away
            return
        try:
            self._pc_jobs.put_nowait(job)
        except queue.Full:
            log.info("call ear is behind: a piece of call speech was skipped")

    def _pc_worker(self) -> None:
        jobs = self._pc_jobs
        assert jobs is not None
        while True:
            try:
                job = jobs.get(timeout=0.15)
            except queue.Empty:
                done = self._pc_done.is_set()
                self._pc_flush(force=done)
                if done:
                    return
                continue
            try:
                self._pc_heard(*job)
            except Exception:
                log.exception("call ear failed on a piece of speech")

    def _pc_heard(self, seq: int, pcm: np.ndarray, end: float, muted: bool) -> None:
        """One piece of call speech. "Jarvis" in it starts a request (and cuts him off if he
        is talking); the next pieces are added until the speaker stops for a moment, so a
        sentence with pauses in it isn't cut short."""
        import time

        audio = pcm.astype(np.float32) / 32768.0
        if muted:  # take his own voice out first
            audio = cancel_echo(audio, self.echo.window(end - len(audio) / RATE - 1.5, end + 0.5))
        if len(audio) < RATE // 4:
            return
        text = self.transcribe(audio, careful=True)
        start = end - len(pcm) / RATE
        if self._pc_pending is not None:
            wait = PC_FOLLOW_S if not self._pc_pending else JOIN_S
            again, _ = split_wake(text)
            if again and self._pc_pending:
                self._pc_flush(force=True)  # someone else said "Jarvis": a new request
            elif end - self._pc_pending_start > MAX_CALL_REQUEST_S and self._pc_pending:
                self._pc_flush(force=True)  # crosstalk kept it going: send what we have
            elif start - self._pc_pending_end <= wait:  # the same person, still going
                # (after a request has started, skip pieces with his own voice's tail in them)
                if text.strip(" .,!?") and not (muted and self._pc_pending):
                    log.info("heard (pc, more): %r", text[:80])
                    self._pc_pending = (self._pc_pending + " " + text).strip()
                self._pc_pending_end = end
                return
            self._pc_flush(force=True)
        called, request = split_wake(text)
        following = seq >= self._pc_follow_seq and start <= self._pc_follow_until
        if not called and not (following and worth_answering(text)):
            if text.strip():
                if following:  # words aren't logged
                    log.info("call follow-up ignored (%d words: too short)", len(text.split()))
                else:
                    log.debug("call speech without the name: ignored, not kept")
            return
        log.info("heard (pc): %r", text[:80])
        self._pc_follow_until = 0.0  # the window is used up
        if not called:
            request = text.strip(" ,.!?")
        if self.muted.is_set():  # he is still talking: cut him off
            if self.on_interrupt is not None:
                self.on_interrupt()
        self.on_state("awake")
        self._pc_pending, self._pc_pending_end = request.strip(" ,.!?"), end
        self._pc_pending_start = end
        self._pc_pending_at = time.monotonic()

    def _pc_flush(self, force: bool = False) -> None:
        """Sends the call request once its speaker has gone quiet (or gives up on a bare
        "Jarvis" that nobody followed up)."""
        import time

        if self._pc_pending is None:
            return
        now = time.monotonic()
        if not force:
            if self._pc_pending and now - self._pc_pending_at < SENTENCE_END_S:
                return  # still listening for the rest of the sentence
            if not self._pc_pending and now - self._pc_pending_at < BARE_NAME_S:
                return  # "Jarvis" alone: a moment for the question to follow
        request, self._pc_pending = self._pc_pending, None
        # "" = just "Jarvis": he answers "Yes?" and opens the follow-up window for the question
        (self.on_heard_pc or (lambda _t: None))(request)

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
        if not called and sure:  # the detector was sure: a close mishearing of the name counts
            called, request = near_name(text)
        if not called and source == "mic":
            # the detector half-heard the name and Whisper spelled it oddly ("Garvis, ..."):
            # the name said first still counts (these were dropped without a trace before)
            called, request = near_name(text, first_only=True)
        if not called:  # sound-alikes ("Charvis") can score high: the name must be in the words
            if sure and source == "mic":  # your own mic only (never call guests' words)
                log.info("wake word detected but the name wasn't in the words: %r", text[:80])
            else:
                log.info("maybe the name, but not in the words: ignored (%d words)",
                         len(text.split()))
            if sure:
                self.on_state("listening")
            return  # not for JARVIS: stay quiet
        log.info("heard (%s): %r", source, text[:80])
        if source == "mic" and self._leaked_from_call(text, len(rec.audio()) / RATE):
            log.info("mic request was the call leaking into the mic: treated as a call guest")
            source = "pc"
        if source == "pc":
            if self.on_heard_pc is not None:
                self.on_heard_pc(request)
            return
        self.on_heard(request)

    def _leaked_from_call(self, text: str, seconds: float) -> bool:
        """True when the same words were playing in the call while the mic heard them."""
        import time

        if not self._recent_pc:
            return False
        end = time.monotonic()
        blocks = [b for t, b in list(self._recent_pc) if end - seconds - 1.0 <= t <= end + 0.2]
        if not blocks:
            return False
        audio = np.concatenate(blocks)
        if rms(audio) < 120:  # the call was quiet then
            return False
        call = set(re.findall(r"[a-z']+", self.transcribe(audio.astype(np.float32) / 32768.0)
                              .lower()))
        said = [w for w in re.findall(r"[a-z']+", text.lower()) if w not in ("jarvis",)]
        if len(said) < 2:
            return False
        return sum(w in call for w in said) / len(said) >= 0.5

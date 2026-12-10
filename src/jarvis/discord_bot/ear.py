"""The bot's ear: Discord sends each person's voice separately, so every speaker gets their own
speech detection, transcription and sentence assembly. People talking over each other no longer
mix: each one's "Jarvis, ..." is read on its own.

Fed from voice_recv's thread with 48 kHz stereo PCM per user; a worker thread does the reading.
Callbacks run on the worker thread."""

from __future__ import annotations

import logging
import queue
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from jarvis.discord_bot.guard import name_spam
from jarvis.voice.listener import (
    BLOCK,
    JOIN_S,
    MAX_CALL_REQUEST_S,
    PC_FOLLOW_S,
    SENTENCE_END_S,
    SpeechDetector,
    split_wake,
    worth_answering,
)

log = logging.getLogger(__name__)

GAP_S = 0.5     # quiet that ends a piece of someone's speech
MAX_PIECE = 100  # blocks (~8 s)
ECHO_S = 30.0    # his own words heard back within this long are an echo, not a request
_FILLER = {"jarvis", "the", "a", "an", "and", "to", "i", "you", "it", "is"}


def _word_set(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']+", text.lower()) if w not in _FILLER}


def to_16k_mono(pcm: bytes) -> np.ndarray:
    """Discord's 48 kHz stereo int16 -> 16 kHz mono int16 (average 2 channels, then 3 samples)."""
    x = np.frombuffer(pcm, np.int16).astype(np.float32)
    x = x[: len(x) - len(x) % 6].reshape(-1, 2).mean(axis=1)
    return x.reshape(-1, 3).mean(axis=1).astype(np.int16)


@dataclass
class Speaker:
    name: str
    vad: Any = None
    buf: np.ndarray = field(default_factory=lambda: np.zeros(0, np.int16))
    tail: deque[np.ndarray] = field(default_factory=lambda: deque(maxlen=4))
    scan: list[np.ndarray] = field(default_factory=list)
    last_word: float = 0.0
    seq: int = 0
    # sentence assembly (worker thread only)
    pending: str | None = None
    pending_end: float = 0.0
    pending_start: float = 0.0
    pending_at: float = 0.0
    follow_until: float = 0.0
    follow_seq: int = 0


class CallEar:
    pieces = 0  # speech pieces sent to Whisper this call
    words = 0   # ... that came back as words

    def __init__(self, transcribe: Callable[[np.ndarray], str],
                 on_request: Callable[[int, str, str], None],
                 on_called: Callable[[int, str], None] | None = None,
                 vad_factory: Callable[[], Any] = SpeechDetector) -> None:
        self.transcribe = transcribe
        self.on_request = on_request      # (user id, name, request)
        self.on_called = on_called        # someone said "Jarvis" (cut him off if he's talking)
        self._vad_factory = vad_factory
        self.people: dict[int, Speaker] = {}
        self._lock = threading.Lock()
        self._jobs: queue.Queue[tuple[int, int, np.ndarray, float]] = queue.Queue(maxsize=32)
        self._stop = threading.Event()
        self._said: deque[tuple[float, set[str]]] = deque(maxlen=12)  # his own recent words
        self.echoes = 0
        self._thread: threading.Thread | None = None
        self.heard: deque[tuple[str, str]] = deque(maxlen=10)  # (name, text) for the UI

    # --- lifecycle --------------------------------------------------------------------------
    def start(self) -> None:
        self._stop.clear()
        self.pieces = self.words = 0
        self._thread = threading.Thread(target=self._work, name="jarvis-bot-ear", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._thread = None

    # --- voice_recv thread ------------------------------------------------------------------
    def feed(self, user_id: int, name: str, pcm: bytes) -> None:
        """20 ms of one person's voice (48 kHz stereo)."""
        with self._lock:
            sp = self.people.get(user_id)
            if sp is None:
                sp = self.people[user_id] = Speaker(name=name, vad=self._vad_factory())
            sp.name = name
            sp.buf = np.concatenate([sp.buf, to_16k_mono(pcm)])
            while len(sp.buf) >= BLOCK:
                block, sp.buf = sp.buf[:BLOCK], sp.buf[BLOCK:]
                self._block(user_id, sp, block)

    def _block(self, user_id: int, sp: Speaker, block: np.ndarray) -> None:
        now = time.monotonic()
        if sp.vad.prob(block) >= 0.5:
            if not sp.scan:
                sp.scan = list(sp.tail)  # keep the start of "Jarvis"
            sp.scan.append(block)
            sp.last_word = now
        elif sp.scan:
            sp.scan.append(block)
        else:
            sp.tail.append(block)
        if sp.scan and len(sp.scan) >= MAX_PIECE:
            self._cut(user_id, sp, now)

    def _cut(self, user_id: int, sp: Speaker, now: float) -> None:
        pcm, sp.scan = np.concatenate(sp.scan), []
        sp.seq += 1
        try:
            self._jobs.put_nowait((user_id, sp.seq, pcm, now))
        except queue.Full:
            log.info("bot ear is behind: a piece of %s's speech was skipped", sp.name)

    def tick(self) -> None:
        """Ends pieces of people who went quiet (Discord sends nothing while you're silent)."""
        now = time.monotonic()
        with self._lock:
            for uid, sp in self.people.items():
                if sp.scan and now - sp.last_word > GAP_S:
                    self._cut(uid, sp, now)

    def follow_up(self, user_id: int) -> None:
        """After answering someone: their next piece (within 5 s) needs no name."""
        sp = self.people.get(user_id)
        if sp is not None:
            sp.follow_seq, sp.follow_until = sp.seq + 1, time.monotonic() + PC_FOLLOW_S

    def clear(self) -> None:
        """Drops everything from the call: buffered audio, pending requests, what was heard."""
        self.pieces = self.words = 0
        with self._lock:
            self.people.clear()
            self.heard.clear()
        while True:
            try:
                self._jobs.get_nowait()
            except queue.Empty:
                return

    def said(self, text: str) -> None:
        """What he just said in the call: if someone's mic plays it back, it's not a request."""
        if len(w := _word_set(text)) >= 3:
            with self._lock:
                self._said.append((time.monotonic(), w))

    def is_echo(self, text: str) -> bool:
        """Mostly his own words from the last 30 s (his voice coming back through a mic)."""
        w = _word_set(text)
        if len(w) < 3:
            return False
        now = time.monotonic()
        with self._lock:
            recent = [s for t, s in self._said if now - t < ECHO_S]
        return any(len(w & s) / len(w) >= 0.6 for s in recent)

    def forget(self, user_id: int) -> None:
        with self._lock:
            self.people.pop(user_id, None)

    # --- worker thread ----------------------------------------------------------------------
    def _work(self) -> None:
        while not self._stop.is_set():
            self.tick()
            try:
                job = self._jobs.get(timeout=0.1)
            except queue.Empty:
                self.flush()
                continue
            try:
                self.heard_piece(*job)
            except Exception:
                log.exception("bot ear failed on a piece of speech")
            self.flush()
        self.flush(force=True)

    def heard_piece(self, user_id: int, seq: int, pcm: np.ndarray, end: float) -> None:
        sp = self.people.get(user_id)
        if sp is None or len(pcm) < 4000:  # < 0.25 s
            return
        self.pieces += 1
        text = self.transcribe(pcm.astype(np.float32) / 32768.0).strip()
        if not text:
            return
        self.words += 1  # the bot really hears people (decryption works)
        start = end - len(pcm) / 16000
        if name_spam(text):  # "Jarvis Jarvis Jarvis": dropped, doesn't even cut him off
            return
        if self.is_echo(text):  # his own answer through someone's speakers: never a request
            self.echoes += 1
            return
        called, request = split_wake(text)
        if sp.pending is not None:
            wait = PC_FOLLOW_S if not sp.pending else JOIN_S
            if called and sp.pending:
                self._send(user_id, sp)  # they started a new request
            elif sp.pending and end - sp.pending_start > MAX_CALL_REQUEST_S:
                self._send(user_id, sp)
            elif start - sp.pending_end <= wait + GAP_S:
                sp.pending = (sp.pending + " " + text).strip(" ,.!?")
                sp.pending_end = end
                return
            else:
                self._send(user_id, sp)
        following = seq >= sp.follow_seq and start <= sp.follow_until
        if not called and not (following and worth_answering(text)):
            pass  # not for JARVIS: not kept, not logged
            return
        log.info("call request from %s (%d chars)", sp.name, len(text))  # words aren't logged
        self.heard.append((sp.name, text))
        sp.follow_until = 0.0
        if not called:
            request = text
        if self.on_called is not None:
            self.on_called(user_id, sp.name)
        sp.pending = request.strip(" ,.!?")
        sp.pending_start = sp.pending_end = end
        sp.pending_at = time.monotonic()

    def flush(self, force: bool = False) -> None:
        now = time.monotonic()
        for uid, sp in list(self.people.items()):
            if sp.pending is None:
                continue
            quiet = now - max(sp.pending_at, sp.pending_end)
            talking = bool(sp.scan)
            if not force:
                if sp.pending and (quiet < SENTENCE_END_S or talking):
                    continue
                if not sp.pending and now - sp.pending_at < PC_FOLLOW_S:
                    continue
            self._send(uid, sp)

    def _send(self, user_id: int, sp: Speaker) -> None:
        request, sp.pending = sp.pending, None
        if request:
            self.on_request(user_id, sp.name, request)

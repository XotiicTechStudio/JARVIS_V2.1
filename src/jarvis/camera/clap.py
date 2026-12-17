"""Two claps in a row, heard in the mic stream (16 kHz int16 blocks), with numpy only.

A clap has a sharp start (many times louder than 20 ms before, within 5 ms) and has mostly
died away 80-120 ms later. Talking fails one of those: words build up over tens of ms and
vowels keep sounding. Measured on a noise-cancelling headset mic, where claps peak at
2,000-25,000 and their tails ring a while, so only the start and the fade are judged, not
how long it stays above some level. Two claps 0.12-1.6 s apart make a double clap.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable

import numpy as np

RATE = 16_000
FRAME = 80                  # 5 ms
MIN_LEVEL = 1500.0          # a clap's 5 ms peak (int16)
RISE = 6.0                  # how many times louder than the 20 ms just before it
FADE_AT = (16, 24)          # frames after the start where it must have faded (80-120 ms)
FADE = 0.35                 # ...to below this share of its peak
GAP = (0.12, 1.6)           # seconds between the two claps
COOLDOWN = 2.0


class DoubleClap:
    def __init__(self, on_double: Callable[[], None] | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.on_double = on_double
        self.clock = clock
        self._recent: deque[float] = deque(maxlen=4)   # the 20 ms before each frame
        self._cand: list[float] = []   # a possible clap being watched: [start time, peak]
        self._n = 0                    # frames since the candidate started
        self._fade = 0.0
        self._t = 0.0                  # stream time in seconds
        self._claps: list[float] = []
        self._fired_at = -99.0
        self.count = 0                 # double claps heard (tests / status)

    def feed(self, block: np.ndarray) -> bool:
        """Takes one block of int16 samples; True when a double clap just completed."""
        x = np.abs(block.astype(np.float32))
        n = len(x) // FRAME
        if n == 0:
            return False
        fired = False
        for p in x[: n * FRAME].reshape(n, FRAME).max(axis=1):
            self._t += FRAME / RATE
            if self._frame(float(p)):
                fired = True
        return fired

    def _frame(self, p: float) -> bool:
        fired = False
        if self._cand:
            self._n += 1
            if self._n < 4:
                self._cand[1] = max(self._cand[1], p)
            elif FADE_AT[0] <= self._n < FADE_AT[1]:
                self._fade = max(self._fade, p)
            elif self._n >= FADE_AT[1]:
                start, peak = self._cand[0], self._cand[1]
                self._cand = []
                if self._fade <= peak * FADE:
                    fired = self._clap(start)
        elif self._recent and p >= MIN_LEVEL and p >= RISE * max(max(self._recent), 30.0):
            self._cand, self._n, self._fade = [self._t, p], 0, 0.0
        self._recent.append(p)
        return fired

    def _clap(self, at: float) -> bool:
        self._claps = [c for c in self._claps if at - c <= GAP[1]]
        self._claps.append(at)
        if len(self._claps) >= 2 and self._claps[-1] - self._claps[-2] >= GAP[0]:
            self._claps.clear()
            if at - self._fired_at < COOLDOWN:
                return False
            self._fired_at = at
            self.count += 1
            if self.on_double is not None:
                self.on_double()
            return True
        return False

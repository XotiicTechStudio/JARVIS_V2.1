"""Two claps in a row, heard in the mic stream (16 kHz int16 blocks), with numpy only.

A clap is a sharp burst: loud against the room's level, it starts within a few ms and is
gone within ~120 ms. Speech, music and keyboard taps fail one of those tests. Two claps
0.15-0.9 s apart make a double clap; more claps right after are ignored for 2 s.
"""

from __future__ import annotations

import time
from collections.abc import Callable

import numpy as np

RATE = 16_000
FRAME = 80                  # 5 ms
MIN_LEVEL = 6000.0          # a clap's 5 ms peak (int16): louder than talking or a desk tap
RISE = 6.0                  # how many times louder than the room just before it
MAX_LONG = 24               # frames (120 ms) a clap may stay loud
GAP = (0.15, 0.9)           # seconds between the two claps
COOLDOWN = 2.0


class DoubleClap:
    def __init__(self, on_double: Callable[[], None] | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.on_double = on_double
        self.clock = clock
        self.floor = 300.0          # the room's level (slow average of quiet frames)
        self._loud = 0              # frames the current burst has been loud
        self._burst_peak = 0.0
        self._in_burst = False
        self._t = 0.0               # stream time in seconds
        self._claps: list[float] = []
        self._fired_at = -99.0
        self.count = 0              # double claps heard (for the tests / status)

    def feed(self, block: np.ndarray) -> bool:
        """Takes one block of int16 samples; True when a double clap just completed."""
        x = np.abs(block.astype(np.float32))
        n = len(x) // FRAME
        fired = False
        if n == 0:
            return False
        peaks = x[: n * FRAME].reshape(n, FRAME).max(axis=1)
        for p in peaks:
            self._t += FRAME / RATE
            if self._frame(float(p)):
                fired = True
        return fired

    def _frame(self, p: float) -> bool:
        if not self._in_burst:
            if p >= MIN_LEVEL and p >= self.floor * RISE:
                self._in_burst, self._loud, self._burst_peak = True, 1, p
                return False
            # the room level follows quiet sound quickly and loud sound slowly
            k = 0.05 if p < self.floor else 0.01
            self.floor = max(50.0, self.floor + k * (p - self.floor))
            return False
        if p >= max(self._burst_peak * 0.25, self.floor * 3):
            self._loud += 1
            self._burst_peak = max(self._burst_peak, p)
            if self._loud > MAX_LONG * 4:  # long noise: count it as the room's level
                self._in_burst = False
                self.floor = max(self.floor, p / 2)
            return False
        # the burst ended
        self._in_burst = False
        if self._loud > MAX_LONG:
            self._claps.clear()  # a shout or a bang, not a clap
            return False
        return self._clap(self._t)

    def _clap(self, at: float) -> bool:
        self._claps = [c for c in self._claps if at - c <= GAP[1]]
        self._claps.append(at)
        if len(self._claps) >= 3:  # applause / a drum beat
            self._claps = [at]
            return False
        if len(self._claps) == 2 and self._claps[1] - self._claps[0] >= GAP[0]:
            if at - self._fired_at < COOLDOWN:
                return False
            self._fired_at = at
            self._claps.clear()
            self.count += 1
            if self.on_double is not None:
                self.on_double()
            return True
        return False

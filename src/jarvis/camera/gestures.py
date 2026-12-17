"""Hand signs, held on purpose: thumbs up = yes, thumbs down = no, open palm = stop talking.

A sign only counts when it's held for HOLD seconds (a hand passing by isn't a yes), and it
fires once until the hand goes down.
"""

from __future__ import annotations

import time
from collections.abc import Callable

SIGNS = {"Thumb_Up": "yes", "Thumb_Down": "no", "Open_Palm": "stop"}
HOLD = {"yes": 1.2, "no": 1.2, "stop": 0.6}
MIN_SCORE = 0.7


class HeldSign:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self._sign = ""
        self._since = 0.0
        self._fired = False

    def update(self, label: str, score: float) -> str:
        """One look at the hand. Returns the sign ('yes', 'no', 'stop') once when held."""
        now = self.clock()
        sign = SIGNS.get(label, "") if score >= MIN_SCORE else ""
        if sign != self._sign:
            self._sign, self._since, self._fired = sign, now, False
            return ""
        if sign and not self._fired and now - self._since >= HOLD[sign]:
            self._fired = True
            return sign
        return ""

"""Away and back: the owner's face is seen, gone a while, seen again.

Away = not seen for AWAY_AFTER seconds (a glance down or a sneeze isn't leaving). Back = seen
again after being away at least MIN_AWAY. Then a double clap within CLAP_WINDOW gets the
"welcome back, boss" briefing about the time he was gone.
"""

from __future__ import annotations

import time
from collections.abc import Callable

AWAY_AFTER = 45.0
MIN_AWAY = 120.0
CLAP_WINDOW = 120.0


class Presence:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self.clock = clock
        self.here = False
        self.last_seen = 0.0
        self.left_at: float | None = None      # when he went away (last seen then)
        self.back_at: float | None = None      # came back: a clap now gets the briefing
        self.away_from: float | None = None    # the time span the briefing covers

    def seen(self, owner: bool) -> str:
        """One camera look. Returns "back", "away" or "" (nothing new)."""
        now = self.clock()
        if owner:
            event = ""
            if not self.here and self.left_at is not None and now - self.left_at >= MIN_AWAY:
                self.back_at, self.away_from = now, self.left_at
                event = "back"
            self.here, self.last_seen, self.left_at = True, now, None
            return event
        if self.here and now - self.last_seen >= AWAY_AFTER:
            self.here, self.left_at = False, self.last_seen
            return "away"
        return ""

    def clap(self) -> float | None:
        """A double clap: the start of the away time when it should get the briefing."""
        now = self.clock()
        if self.back_at is None or now - self.back_at > CLAP_WINDOW or not self.here:
            return None
        since = self.away_from
        self.back_at = None
        return since

"""Keeps the Discord bot from being broken by people in the call.

- Ignored people (the owner's list): their voice and messages never reach him.
- Spam: someone who calls him too often in a short time is ignored for a minute (and can't keep
  cutting him off). Saying only his name again and again ("Jarvis Jarvis Jarvis") is dropped.
- Overload: when too many requests come in at once from everyone together, he stops, says it is
  too much, and rests for a few seconds instead of trying to answer them all.
Pure logic with an injectable clock, so it is tested without Discord.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from jarvis.voice.listener import split_wake

PERSON_N, PERSON_S, PERSON_MUTE_S = 3, 20.0, 60.0  # 3 calls in 20 s: ignored for a minute
ALL_N, ALL_S, REST_S = 5, 15.0, 15.0              # 5 calls in 15 s from anyone: rest 15 s

OK, IGNORED, SPAM, MUTED, OVERLOAD, RESTING = (
    "ok", "ignored", "spam", "muted", "overload", "resting")


def name_spam(text: str) -> bool:
    """His name said two or more times with nothing else ("Jarvis Jarvis Jarvis")."""
    rest, n = text, 0
    while n < 30:
        called, after = split_wake(rest)
        if not called:
            break
        n += 1
        rest = after
    return n >= 2 and not "".join(ch for ch in rest if ch.isalnum())


@dataclass
class CallGuard:
    clock: Callable[[], float] = time.monotonic
    ignored: dict[int, str] = field(default_factory=dict)  # user id -> name (owner's list)
    _calls: dict[int, deque[float]] = field(default_factory=dict)
    _muted_until: dict[int, float] = field(default_factory=dict)
    _all: deque[float] = field(default_factory=lambda: deque(maxlen=50))
    _rest_until: float = 0.0

    def is_ignored(self, user_id: int | None) -> bool:
        return user_id is not None and user_id in self.ignored

    def quiet(self, user_id: int) -> bool:
        """True while this person is not listened to (ignored, muted for spam, or resting)."""
        now = self.clock()
        return (self.is_ignored(user_id) or now < self._muted_until.get(user_id, 0.0)
                or now < self._rest_until)

    def check(self, user_id: int) -> str:
        """Counts one request from this person and says what to do with it."""
        if self.is_ignored(user_id):
            return IGNORED
        now = self.clock()
        if now < self._rest_until:
            return RESTING
        if now < self._muted_until.get(user_id, 0.0):
            return MUTED
        mine = self._calls.setdefault(user_id, deque(maxlen=10))
        mine.append(now)
        self._all.append(now)
        if sum(now - t < PERSON_S for t in mine) > PERSON_N:
            self._muted_until[user_id] = now + PERSON_MUTE_S
            mine.clear()
            return SPAM
        if sum(now - t < ALL_S for t in self._all) > ALL_N:
            self._rest_until = now + REST_S
            self._all.clear()
            return OVERLOAD
        return OK

    def reset(self) -> None:
        """New call: nobody is muted and he isn't resting (the ignore list stays)."""
        self._calls.clear()
        self._muted_until.clear()
        self._all.clear()
        self._rest_until = 0.0

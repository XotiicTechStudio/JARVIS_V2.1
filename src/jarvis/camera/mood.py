"""Reading the owner's expressions from the 52 face muscle scores (MediaPipe blendshapes).

Moment to moment: each expression is a weighted mix of the muscles that make it (based on the
Facial Action Coding System: a real smile lifts the cheeks too, anger lowers and pulls the
brows together and presses the lips ...), measured against the owner's own resting face, which
the reader learns as it goes (some people's resting face looks a bit stern or a bit smiley).

Over time: a short average keeps one blink or a word from flipping the mood, and slower
signals tell what a single frame can't: how much of the last minute the eyes were closing
(tired), yawns, how often the brows were down with pressed lips (stressed), and how still
and steady the face was (focused).
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

# expression -> {muscle: weight}. Muscles are MediaPipe/ARKit blendshape names; L/R averaged.
EXPRESSIONS: dict[str, dict[str, float]] = {
    "happy": {"mouthSmile": 0.55, "cheekSquint": 0.35, "mouthDimple": 0.10},
    "sad": {"mouthFrown": 0.40, "browInnerUp": 0.30, "mouthShrugLower": 0.15,
            "mouthLowerDown": 0.15},
    "angry": {"browDown": 0.40, "mouthPress": 0.20, "eyeSquint": 0.20, "noseSneer": 0.20},
    "surprised": {"browInnerUp": 0.25, "browOuterUp": 0.25, "eyeWide": 0.25, "jawOpen": 0.25},
    "scared": {"browInnerUp": 0.30, "eyeWide": 0.30, "mouthStretch": 0.25, "browDown": 0.15},
    "disgusted": {"noseSneer": 0.45, "mouthUpperUp": 0.35, "browDown": 0.20},
    "confused": {"browAsym": 0.45, "browDown": 0.25, "mouthRollLower": 0.15, "mouthPucker": 0.15},
}
SHOWN = 0.32          # a smoothed score this high (over the resting face) shows that expression
EYES_CLOSING = 0.55   # eyeBlink this high = lids mostly down
YAWN_JAW = 0.55
WINDOW = 60.0         # seconds for the slow signals


def muscles(raw: Mapping[str, float]) -> dict[str, float]:
    """Left/right pairs averaged, plus how uneven the brows are (one up, one down)."""
    parts: dict[str, list[float]] = {}
    for k, v in raw.items():
        base = k[:-4] if k.endswith("Left") else k[:-5] if k.endswith("Right") else k
        parts.setdefault(base, []).append(float(v))
    out = {k: sum(v) / len(v) for k, v in parts.items()}
    left = raw.get("browOuterUpLeft", 0.0) - raw.get("browDownLeft", 0.0)
    right = raw.get("browOuterUpRight", 0.0) - raw.get("browDownRight", 0.0)
    out["browAsym"] = min(1.0, abs(left - right) * 1.5)
    return out


@dataclass
class Mood:
    name: str                       # happy, sad, angry, surprised, scared, disgusted, confused,
    #                                 tired, stressed, focused or neutral
    score: float                    # 0-1, how clear it is
    scores: dict[str, float] = field(default_factory=dict)
    detail: str = ""                # plain words: "eyes closing 40% of the last minute"


class MoodReader:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.rest: dict[str, float] = {}       # the owner's resting face, learned slowly
        self._rest_n = 0
        self.smooth: dict[str, float] = {k: 0.0 for k in EXPRESSIONS}
        self._closed: deque[tuple[float, bool]] = deque()
        self._tense: deque[tuple[float, bool]] = deque()
        self._moves: deque[tuple[float, float]] = deque()
        self._yawns: deque[float] = deque()
        self._jaw_since: float | None = None
        self._last: dict[str, float] = {}
        self.current = Mood("neutral", 0.0)

    def update(self, raw: Mapping[str, float]) -> Mood:
        now = self.clock()
        m = muscles(raw)
        self._learn_rest(m)
        over = {k: max(0.0, v - self.rest.get(k, 0.0)) for k, v in m.items()}
        for name, mix in EXPRESSIONS.items():
            s = sum(w * over.get(mu, 0.0) for mu, w in mix.items())
            # one muscle alone isn't an expression: needs most of the mix to move
            moving = sum(w for mu, w in mix.items() if over.get(mu, 0.0) > 0.15)
            s *= min(1.0, moving / 0.6)
            self.smooth[name] = 0.75 * self.smooth[name] + 0.25 * min(1.0, s * 1.6)
        self._slow(now, m)
        self.current = self._decide(now)
        return self.current

    # --- the resting face ------------------------------------------------------------------
    def _learn_rest(self, m: dict[str, float]) -> None:
        # only calm frames teach it (no big smile / open mouth), and it moves slowly
        if m.get("jawOpen", 0) > 0.3 or m.get("mouthSmile", 0) > 0.5:
            return
        self._rest_n += 1
        k = 1.0 / self._rest_n if self._rest_n < 50 else 0.01
        for mu, v in m.items():
            r = self.rest.get(mu, v)
            self.rest[mu] = r + k * (v - r)

    # --- slow signals ------------------------------------------------------------------------
    def _slow(self, now: float, m: dict[str, float]) -> None:
        def keep(q: deque) -> None:  # type: ignore[type-arg]
            while q and now - q[0][0] > WINDOW:
                q.popleft()

        self._closed.append((now, m.get("eyeBlink", 0.0) > EYES_CLOSING))
        tense = (m.get("browDown", 0) - self.rest.get("browDown", 0) > 0.15
                 and m.get("mouthPress", 0) - self.rest.get("mouthPress", 0) > 0.1)
        self._tense.append((now, tense))
        move = sum(abs(m.get(k, 0.0) - self._last.get(k, 0.0)) for k in m)
        self._last = m
        self._moves.append((now, move))
        for q in (self._closed, self._tense, self._moves):
            keep(q)
        jaw = m.get("jawOpen", 0.0) > YAWN_JAW and m.get("eyeSquint", 0.0) + m.get(
            "eyeBlink", 0.0) > 0.4
        if jaw:
            self._jaw_since = self._jaw_since or now
        else:
            if self._jaw_since is not None and now - self._jaw_since >= 1.5:
                self._yawns.append(now)
            self._jaw_since = None
        while self._yawns and now - self._yawns[0] > 10 * WINDOW:
            self._yawns.popleft()

    def signals(self) -> dict[str, float]:
        def share(q: deque) -> float:  # type: ignore[type-arg]
            return sum(1 for _, b in q if b) / len(q) if q else 0.0

        span = (self._closed[-1][0] - self._closed[0][0]) if len(self._closed) > 1 else 0.0
        moves = [v for _, v in self._moves]
        return {"eyes_closing": share(self._closed), "tense": share(self._tense),
                "movement": sum(moves) / len(moves) if moves else 0.0,
                "yawns_10min": float(len(self._yawns)), "seconds": span}

    def _decide(self, now: float) -> Mood:
        sig = self.signals()
        scores = dict(self.smooth)
        enough = sig["seconds"] >= 20  # slow signals need some time first
        scores["tired"] = (min(1.0, sig["eyes_closing"] * 2.2 + sig["yawns_10min"] * 0.25)
                           if enough else 0.0)
        scores["stressed"] = min(1.0, sig["tense"] * 1.6) if enough else 0.0
        calm = max(self.smooth.values())
        scores["focused"] = (max(0.0, 0.8 - sig["movement"] * 4) * (1 - calm)
                             if enough and sig["eyes_closing"] < 0.2 else 0.0)
        best = max(scores, key=lambda k: scores[k])
        if scores[best] < SHOWN:
            return Mood("neutral", 1 - scores[best], scores, "")
        detail = {
            "tired": f"eyes closing {sig['eyes_closing']:.0%} of the last minute, "
                     f"{int(sig['yawns_10min'])} yawns in 10 min",
            "stressed": f"brows down with pressed lips {sig['tense']:.0%} of the last minute",
            "focused": "steady face, eyes on the screen",
        }.get(best, "")
        return Mood(best, scores[best], scores, detail)

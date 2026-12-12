# ruff: noqa: S311  (random here is musical variation with a seed, not security)
"""Drum programming per style (General MIDI drum map on channel 10).

Each style is its own groove: trap is half-time with hi-hat rolls and triplets, drill has
off-beat snares and triplet hats, boom bap swings, house is four-on-the-floor... Velocities
follow accents and are humanized; swing delays the off-beat 16ths; nothing is forced onto a
perfect grid unless asked (humanize=0)."""

from __future__ import annotations

import random

from jarvis.music.midi import DRUM_CHANNEL, Note, Track

KICK, SNARE, CLAP, RIM, CLOSED, PEDAL, OPEN, CRASH, RIDE, TOM_LO, TOM_HI, SHAKER, CONGA = (
    36, 38, 39, 37, 42, 44, 46, 49, 51, 45, 50, 70, 63)
NAMES = {KICK: "kick", SNARE: "snare", CLAP: "clap", RIM: "rim", CLOSED: "hi-hat",
         PEDAL: "pedal hat", OPEN: "open hat", CRASH: "crash", RIDE: "ride", TOM_LO: "low tom",
         TOM_HI: "high tom", SHAKER: "shaker", CONGA: "conga"}

# one bar of 16 steps per part: (step, velocity); styles add variations on top
STYLES = ("trap", "drill", "boom bap", "rnb", "house", "techno", "pop", "cinematic", "broken",
          "none")


def _bar(style: str, bar: int, rng: random.Random,
         energy: float) -> list[tuple[int, float, float, int]]:
    """Hits for one 4/4 bar: (pitch, start beat, length, velocity)."""
    hits: list[tuple[int, float, float, int]] = []

    def add(p: int, beat: float, v: int, ln: float = 0.25) -> None:
        hits.append((p, beat, ln, v))

    last = bar % 4 == 3  # end of a 4-bar phrase: fills and rolls
    if style == "trap":
        add(KICK, 0, 118)
        for k in rng.choice([[1.75, 2.5], [0.75, 2.5, 3.5], [2.75], [1.5, 2.75, 3.25]]):
            add(KICK, k, 108)
        add(SNARE, 2, 120)
        add(CLAP, 2, 105)
        step = 0.5 if energy < 0.4 else 0.25
        b = 0.0
        while b < 4:
            if last and b >= 3 and energy > 0.3:   # roll: 32nds or triplets into the next bar
                for i in range(6 if rng.random() < 0.5 else 8):
                    sub = 1 / 6 if i < 6 else 1 / 8
                    add(CLOSED, b + i * sub, 70 + i * 6, 0.1)
                break
            if rng.random() < 0.12 * energy and b < 3:  # a triplet burst inside the bar
                for i in range(3):
                    add(CLOSED, b + i / 3 * 0.5, 80, 0.1)
                b += 0.5
                continue
            add(CLOSED, b, 96 if (b * 4) % 4 == 0 else 74)
            b += step
        if rng.random() < 0.4:
            add(OPEN, 3.5, 82, 0.5)
    elif style == "drill":
        for k in rng.choice([[0, 2.75], [0, 1.25, 2.75], [0, 0.75, 2.75, 3.5]]):
            add(KICK, k, 112)
        add(SNARE, 1.5, 118)   # drill: snares on the and-of-2 and on 4 (half-time 3)
        add(SNARE, 3, 120)
        if rng.random() < 0.5:
            add(SNARE, 3.75, 70)
        for i in range(12):    # triplet-feel hats with gaps
            if i % 3 != 1 or rng.random() < 0.3:
                add(CLOSED, i / 3, 92 if i % 3 == 0 else 70, 0.1)
        add(RIM, 0.5, 72)
    elif style == "boom bap":
        add(KICK, 0, 115)
        add(KICK, 1.5, 100)
        if rng.random() < 0.5:
            add(KICK, 2.75, 96)
        add(SNARE, 1, 118)
        add(SNARE, 3, 120)
        for i in range(8):
            add(CLOSED, i * 0.5, 90 if i % 2 == 0 else 66)
    elif style == "rnb":
        add(KICK, 0, 108)
        add(KICK, 2.5, 96)
        add(CLAP, 1, 100)
        add(CLAP, 3, 104)
        for i in range(8):
            add(CLOSED, i * 0.5, 78 if i % 2 == 0 else 58)
        add(RIM, 3.75, 60)
    elif style in ("house", "techno"):
        for b in range(4):
            add(KICK, b, 120)
            add(OPEN if style == "house" else CLOSED, b + 0.5, 90)
        add(CLAP, 1, 108)
        add(CLAP, 3, 108)
        if style == "techno":
            for i in range(16):
                add(RIDE if i % 2 == 0 else CLOSED, i * 0.25, 70 if i % 4 else 84, 0.1)
        else:
            for i in range(8):
                add(SHAKER, i * 0.5 + 0.25, 60)
    elif style == "pop":
        add(KICK, 0, 116)
        add(KICK, 2, 110)
        add(KICK, 2.5, 96)
        add(SNARE, 1, 118)
        add(SNARE, 3, 118)
        for i in range(8):
            add(CLOSED, i * 0.5, 84 if i % 2 == 0 else 64)
    elif style == "cinematic":
        add(TOM_LO, 0, 120, 1)
        add(TOM_LO, 1.5, 100, 0.5)
        add(TOM_HI, 2, 110, 0.5)
        add(TOM_LO, 3, 115, 1)
        if last:
            for i in range(8):
                add(SNARE, 3 + i / 8, 70 + i * 6, 0.1)
    elif style == "broken":
        for _ in range(rng.randint(3, 6)):
            add(rng.choice([KICK, SNARE, RIM, CLOSED, CONGA]), rng.randint(0, 15) * 0.25,
                rng.randint(70, 120))
    if bar % 8 == 0 and style not in ("none", "broken", "cinematic"):
        add(CRASH, 0, 100, 1)
    if last and style in ("boom bap", "pop", "rnb", "house") and energy > 0.5:
        for i in range(4):
            add(TOM_HI if i < 2 else TOM_LO, 3 + i * 0.25, 90 + i * 5)
    return hits


def drums(style: str, bars: int, seed: int = 0, swing: float = 0.0, humanize: float = 0.5,
          energy: float = 0.6) -> Track:
    """A drum track. swing 0-0.5 delays off-beat 16ths; humanize 0-1 varies timing (a few
    ms) and velocity; energy 0-1 changes density (hats, rolls, fills)."""
    if style not in STYLES:
        raise ValueError(f"unknown drum style {style!r} (one of: {', '.join(STYLES)})")
    rng = random.Random(seed)
    notes: list[Note] = []
    if style == "none":
        return Track("Drums", notes, channel=DRUM_CHANNEL)
    for bar in range(bars):
        for p, beat, ln, v in _bar(style, bar, rng, energy):
            frac = round(beat * 4) % 2
            if swing and frac == 1 and abs(beat * 4 - round(beat * 4)) < 1e-6:
                beat += swing * 0.25 * 0.66
            if humanize:
                beat += rng.uniform(-0.012, 0.012) * humanize if p not in (KICK, SNARE) else 0
                v += int(rng.uniform(-10, 10) * humanize)
            notes.append(Note(p, bar * 4 + max(0.0, beat), ln, v))
    return Track("Drums", sorted(notes, key=lambda n: n.start), channel=DRUM_CHANNEL)


def kicks_of(track: Track) -> list[float]:
    return sorted(n.start for n in track.notes if n.pitch == KICK)


def describe(track: Track) -> str:
    counts: dict[str, int] = {}
    for n in track.notes:
        k = NAMES.get(n.pitch, str(n.pitch))
        counts[k] = counts.get(k, 0) + 1
    return ", ".join(f"{c} {k}" for k, c in sorted(counts.items(), key=lambda x: -x[1]))

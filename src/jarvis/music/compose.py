# ruff: noqa: S311  (random here is musical variation with a seed, not security)
"""Composition: chord progressions, melodies, basslines/808s, arpeggios and pads.

Material follows musical rules, not dice rolls:
- chords come from the key (Roman numerals for the genre/mood), voice-led so they move smoothly;
- melodies are built from a short motif (rhythm + contour) that is repeated and varied, with
  chord tones on strong beats, steps more than leaps (a leap is followed by a step back),
  phrases that rest and end on a stable note;
- basslines/808s follow the chord roots and lock to the kick when one is given.
A seed makes every result repeatable; "revise" asks for a new seed or a changed setting.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from jarvis.music import theory as T
from jarvis.music.genres import Genre
from jarvis.music.midi import Note, Track

GM = {"piano": 0, "epiano": 4, "bell": 14, "organ": 16, "guitar": 25, "bass": 33,
      "synth bass": 38, "strings": 48, "choir": 52, "brass": 61, "lead": 81, "pad": 89,
      "pluck": 45}


@dataclass
class Chord:
    root: int           # MIDI note
    quality: str
    numeral: str
    notes: list[int]
    start: float        # beats
    length: float

    @property
    def name(self) -> str:
        q = {"maj": "", "min": "m"}.get(self.quality, self.quality)
        return f"{T.NAMES[self.root % 12]}{q}"


def progression(key: T.Key, numerals: tuple[str, ...] | list[str], bars_per_chord: int = 1,
                beats_per_bar: int = 4, sevenths: bool = False, octave: int = 3,
                repeats: int = 1) -> list[Chord]:
    """Chords for Roman numerals in a key, voice-led. Upper-case/lower-case only document
    the expected quality; the key decides the real chord (except chromatic bII, bVII...)."""
    out: list[Chord] = []
    prev: list[int] = []
    t = 0.0
    length = bars_per_chord * beats_per_bar
    for _ in range(max(1, repeats)):
        for tok in numerals:
            deg, sev, shift = T.parse_roman(tok)
            root, q = T.diatonic_chord(key, deg, seventh=sevenths or sev, octave=octave)
            if shift:  # borrowed chord (bII, bVI, bVII): major triad a semitone off
                root, q = root + shift, ("maj7" if (sevenths or sev) else "maj")
            notes = T.voice_lead(prev, T.chord(root, q))
            out.append(Chord(root, q, tok, notes, t, length))
            prev, t = notes, t + length
    return out


def chord_track(chords: list[Chord], name: str = "Chords", program: int = GM["piano"],
                rhythm: str = "hold", velocity: int = 82, seed: int = 0) -> Track:
    """rhythm: hold (whole chord), stabs (rhythmic hits), arp (broken up)."""
    rng = random.Random(seed)
    notes: list[Note] = []
    for c in chords:
        if rhythm == "stabs":
            hits = [0, 1.5, 3, 4.5, 6, 7.5] if c.length >= 8 else [0, 1.5, 3]
            for h in hits:
                if h < c.length:
                    for p in c.notes:
                        notes.append(Note(p, c.start + h, 0.45, velocity + rng.randint(-6, 6)))
        elif rhythm == "arp":
            seq = c.notes + [c.notes[0] + 12] + list(reversed(c.notes[1:]))
            steps = int(c.length * 2)
            for i in range(steps):
                notes.append(Note(seq[i % len(seq)], c.start + i * 0.5, 0.45,
                                  velocity - 8 + rng.randint(-5, 5)))
        else:
            for p in c.notes:
                notes.append(Note(p, c.start, c.length * 0.98, velocity + rng.randint(-4, 4)))
    return Track(name, notes, channel=0, program=program)


def pad_track(chords: list[Chord], program: int = GM["pad"]) -> Track:
    notes = [Note(p + 12, c.start, c.length, 64) for c in chords for p in c.notes]
    return Track("Pad", notes, channel=2, program=program)


# --- melody --------------------------------------------------------------------------------
RHYTHMS: dict[str, list[list[tuple[float, float]]]] = {
    # beat offsets within one bar and their lengths: (start, length)
    "sparse": [[(0, 1.5), (2, 1), (3, 1)], [(0.5, 0.5), (1, 1), (3, 0.5), (3.5, 0.5)],
               [(0, 0.75), (0.75, 0.75), (1.5, 2.5)]],
    "flowing": [[(0, 0.5), (0.5, 0.5), (1, 1), (2, 0.5), (2.5, 1.5)],
                [(0, 1), (1, 0.5), (1.5, 0.5), (2, 1), (3, 0.5), (3.5, 0.5)],
                [(0.5, 0.5), (1, 0.5), (1.5, 1), (2.5, 0.5), (3, 1)]],
    "riff": [[(0, 0.5), (0.75, 0.25), (1, 0.5), (1.75, 0.75), (2.5, 0.5), (3, 0.5)],
             [(0, 0.25), (0.25, 0.25), (0.75, 0.5), (1.5, 0.5), (2.25, 0.75), (3, 1)]],
    "arp": [[(i * 0.25, 0.25) for i in range(16)], [(i * 0.5, 0.5) for i in range(8)]],
    "texture": [[(0, 4)], [(0, 2), (2, 2)], [(1, 3)]],
}


def _chord_at(chords: list[Chord], beat: float) -> Chord:
    for c in chords:
        if c.start <= beat < c.start + c.length:
            return c
    return chords[-1]


def melody(key: T.Key, chords: list[Chord], bars: int, style: str = "flowing",
           octave: int = 5, seed: int = 0, complexity: float = 0.5, beats_per_bar: int = 4,
           second_half_variation: bool = True) -> list[Note]:
    """A melody from a 1-bar motif repeated over 2-bar phrases with variation."""
    rng = random.Random(seed)
    rhythms = RHYTHMS.get(style, RHYTHMS["flowing"])
    motif = rng.choice(rhythms)
    answer = rng.choice(rhythms)
    lo, hi = 12 * (octave + 1) - 3, 12 * (octave + 1) + 16
    pool = key.notes_between(lo, hi)
    if not pool:
        raise T.TheoryError("no notes of that key in range")
    # contour of the motif: steps in scale degrees, mostly small
    contour = [0] + [rng.choice([-2, -1, -1, 1, 1, 2] + ([3, -3] if complexity > 0.6 else []))
                     for _ in range(len(motif) - 1)]
    out: list[Note] = []
    current = min(pool, key=lambda p: abs(p - (lo + hi) // 2))
    for bar in range(bars):
        phrase_pos = bar % 4
        rh = motif if phrase_pos in (0, 2) else answer
        if second_half_variation and bar >= bars // 2 and bar % 2 == 1:
            rh = [(s, ln) for s, ln in rh if rng.random() > 0.25] or rh  # thinned answer
        base = bar * beats_per_bar
        for i, (s, ln) in enumerate(rh):
            beat = base + s
            c = _chord_at(chords, beat)
            tones = [p for p in pool if p % 12 in {n % 12 for n in c.notes}]
            strong = s in (0, 2) or ln >= 1.5
            idx = pool.index(current) if current in pool else len(pool) // 2
            step = contour[i % len(contour)]
            if phrase_pos in (1, 3) and complexity > 0.3:
                step = -step  # answer phrase mirrors the call
            target = pool[max(0, min(len(pool) - 1, idx + step))]
            if strong and tones:  # land on a chord tone on strong beats
                target = min(tones, key=lambda p: abs(p - target))
            if abs(target - current) > 7:  # big leap: come back by step next time
                contour[(i + 1) % len(contour)] = -1 if target > current else 1
            current = target
            out.append(Note(current, beat, ln * 0.95, 88 + (10 if strong else 0)
                            + rng.randint(-8, 6)))
        if phrase_pos == 3 and out:  # end of a 4-bar phrase: settle on a stable note
            last = out[-1]
            fifth = key.steps[4] if len(key.steps) > 4 else 7
            stable = [p for p in pool
                      if (p - key.tonic) % 12 in (key.steps[0], key.steps[2], fifth)]
            if stable:
                last.pitch = min(stable, key=lambda p: abs(p - last.pitch))
    return out


def counter_melody(key: T.Key, main: list[Note], chords: list[Chord], seed: int = 1) -> list[Note]:
    """Moves in the gaps of the main melody, a third/sixth below, slower."""
    rng = random.Random(seed)
    starts = {round(n.start * 2) / 2 for n in main}
    out = []
    end = max((n.start + n.length for n in main), default=0)
    t = 0.0
    while t < end:
        if t not in starts:
            c = _chord_at(chords, t)
            tone = rng.choice(c.notes) + 12
            out.append(Note(key.snap(tone), t, 1.0, 70))
        t += 2.0
    return out


# --- bass / 808 ----------------------------------------------------------------------------
def bassline(chords: list[Chord], kind: str = "808", kicks: list[float] | None = None,
             seed: int = 0, glide: bool = True, octave: int = 1) -> list[Note]:
    """808: long notes on the chord root starting with the kicks, an octave jump or a slide
    to the next root now and then. sub: one root per chord. synth: 8th-note pulse with octaves.
    walking: quarter notes through chord tones."""
    rng = random.Random(seed)
    out: list[Note] = []
    for ci, c in enumerate(chords):
        root = 12 * (octave + 1) + c.root % 12
        end = c.start + c.length
        if kind == "808":
            hits = sorted(k for k in (kicks or [c.start]) if c.start <= k < end) or [c.start]
            for i, h in enumerate(hits):
                nxt = hits[i + 1] if i + 1 < len(hits) else end
                p = root + (12 if rng.random() < 0.15 else 0)
                out.append(Note(p, h, max(0.25, nxt - h - 0.02), 110))
            if glide and ci + 1 < len(chords) and rng.random() < 0.5:
                nroot = 12 * (octave + 1) + chords[ci + 1].root % 12
                out.append(Note(nroot, end - 0.5, 0.48, 105, glide=True))
        elif kind == "synth":
            t = c.start
            while t < end:
                out.append(Note(root + (12 if int(t * 2) % 4 == 3 else 0), t, 0.45, 96))
                t += 0.5
        elif kind == "walking":
            tones = [root] + [root + (n - c.root) for n in c.notes[1:]]
            t, i = c.start, 0
            while t < end:
                out.append(Note(tones[i % len(tones)], t, 0.9, 92))
                t, i = t + 1, i + 1
        elif kind != "none":
            out.append(Note(root, c.start, c.length * 0.97, 100))
    return sorted(out, key=lambda n: n.start)


def arpeggio(chords: list[Chord], rate: float = 0.25, pattern: str = "up",
             octave_shift: int = 12) -> list[Note]:
    out = []
    for c in chords:
        seq = [p + octave_shift for p in c.notes]
        if pattern == "down":
            seq = list(reversed(seq))
        elif pattern == "updown":
            seq = seq + list(reversed(seq[1:-1]))
        t, i = c.start, 0
        while t < c.start + c.length - 1e-6:
            out.append(Note(seq[i % len(seq)], t, rate * 0.9, 80 if i % 4 else 96))
            t, i = t + rate, i + 1
    return out


def pick_numerals(genre: Genre, seed: int = 0) -> tuple[str, ...]:
    return random.Random(seed).choice(genre.progressions)

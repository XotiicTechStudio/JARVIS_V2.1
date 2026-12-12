"""Music theory: notes, keys, scales and modes, chords (with inversions and extensions), Roman
numeral progressions. Pure functions; MIDI note numbers (60 = middle C)."""

from __future__ import annotations

import re
from dataclasses import dataclass

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B", "Fb": "E",
         "E#": "F", "B#": "C"}

SCALES: dict[str, tuple[int, ...]] = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),            # natural minor (aeolian)
    "harmonic minor": (0, 2, 3, 5, 7, 8, 11),
    "melodic minor": (0, 2, 3, 5, 7, 9, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "locrian": (0, 1, 3, 5, 6, 8, 10),
    "minor pentatonic": (0, 3, 5, 7, 10),
    "major pentatonic": (0, 2, 4, 7, 9),
    "blues": (0, 3, 5, 6, 7, 10),
}

CHORDS: dict[str, tuple[int, ...]] = {
    "maj": (0, 4, 7), "min": (0, 3, 7), "dim": (0, 3, 6), "aug": (0, 4, 8),
    "sus2": (0, 2, 7), "sus4": (0, 5, 7),
    "maj7": (0, 4, 7, 11), "min7": (0, 3, 7, 10), "7": (0, 4, 7, 10),
    "m7b5": (0, 3, 6, 10), "dim7": (0, 3, 6, 9), "add9": (0, 4, 7, 14),
    "min9": (0, 3, 7, 10, 14), "maj9": (0, 4, 7, 11, 14), "min(add9)": (0, 3, 7, 14),
}


class TheoryError(ValueError):
    pass


def pitch_class(name: str) -> int:
    n = name.strip().replace("♯", "#").replace("♭", "b")
    n = n[:1].upper() + n[1:]
    n = FLATS.get(n, n)
    if n not in NAMES:
        raise TheoryError(f"unknown note {name!r}")
    return NAMES.index(n)


def note_name(midi: int) -> str:
    return f"{NAMES[midi % 12]}{midi // 12 - 1}"


@dataclass(frozen=True)
class Key:
    tonic: int          # pitch class 0-11
    scale: str          # a SCALES name

    @property
    def name(self) -> str:
        return f"{NAMES[self.tonic]} {self.scale}"

    @property
    def steps(self) -> tuple[int, ...]:
        return SCALES[self.scale]

    @property
    def minor(self) -> bool:
        return self.steps[2] == 3 if len(self.steps) == 7 else self.scale.startswith("minor")

    def degree(self, d: int, octave: int = 4) -> int:
        """MIDI note of scale degree d (1-based; 8 = an octave up, 0/-1 go down)."""
        n = len(self.steps)
        i = d - 1
        return 12 * (octave + 1) + self.tonic + self.steps[i % n] + 12 * (i // n)

    def contains(self, midi: int) -> bool:
        return (midi - self.tonic) % 12 in self.steps

    def snap(self, midi: int) -> int:
        """The nearest note of the key (ties go down)."""
        for d in (0, -1, 1, -2, 2):
            if self.contains(midi + d):
                return midi + d
        return midi

    def notes_between(self, lo: int, hi: int) -> list[int]:
        return [m for m in range(lo, hi + 1) if self.contains(m)]


_KEY_RE = re.compile(r"^\s*([A-Ga-g][#b♯♭]?)\s*(m(?!aj)|min(?:or)?|maj(?:or)?|"
                     + "|".join(re.escape(s) for s in sorted(SCALES, key=len, reverse=True))
                     + r")?\s*$", re.I)


def parse_key(text: str) -> Key:
    """'F minor', 'Fm', 'F#', 'Bb dorian', 'C major pentatonic' -> Key."""
    m = _KEY_RE.match(text or "")
    if not m:
        raise TheoryError(f"I can't read the key {text!r} (try 'F minor' or 'C major')")
    tonic = pitch_class(m.group(1))
    q = (m.group(2) or "major").lower()
    scale = ("minor" if q in ("m", "min", "minor") else "major" if q in ("maj", "major")
             else q)
    return Key(tonic, scale)


def chord(root: int, quality: str, inversion: int = 0, octave_spread: bool = False) -> list[int]:
    """Notes of a chord from a MIDI root. inversion 1/2/3 moves the lowest notes up an octave."""
    if quality not in CHORDS:
        raise TheoryError(f"unknown chord quality {quality!r}")
    notes = [root + i for i in CHORDS[quality]]
    for _ in range(max(0, min(inversion, len(notes) - 1))):
        notes = notes[1:] + [notes[0] + 12]
    if octave_spread and len(notes) >= 3:  # open voicing: root down an octave
        notes = [notes[0] - 12] + notes[1:]
    return sorted(notes)


def diatonic_chord(key: Key, degree: int, seventh: bool = False,
                   octave: int = 3) -> tuple[int, str]:
    """The chord built on a scale degree by stacking thirds of the key: (root, quality)."""
    if len(key.steps) != 7:
        key = Key(key.tonic, "minor" if key.minor else "major")
    r = key.degree(degree, octave)
    third = key.degree(degree + 2, octave) - r
    fifth = key.degree(degree + 4, octave) - r
    q = {(4, 7): "maj", (3, 7): "min", (3, 6): "dim", (4, 8): "aug"}.get((third, fifth), "maj")
    if seventh:
        sev = key.degree(degree + 6, octave) - r
        q = {("maj", 11): "maj7", ("maj", 10): "7", ("min", 10): "min7",
             ("dim", 10): "m7b5", ("dim", 9): "dim7"}.get((q, sev), q)
    return r, q


ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7}


def parse_roman(token: str) -> tuple[int, bool, int]:
    """'VI', 'iv', 'bVII', 'v7' -> (degree, seventh, chromatic shift)."""
    t = token.strip()
    shift = -1 if t.startswith("b") else 1 if t.startswith("#") else 0
    t = t.lstrip("b#")
    seventh = t.endswith("7")
    t = t.rstrip("7").rstrip("°").lower()
    if t not in ROMAN:
        raise TheoryError(f"unknown chord numeral {token!r}")
    return ROMAN[t], seventh, shift


def voice_lead(prev: list[int], nxt: list[int]) -> list[int]:
    """Moves each note of the next chord by octaves to stay close to the previous chord (smooth
    voice leading), keeping the chord's pitch classes."""
    if not prev:
        return nxt
    centre = sum(prev) / len(prev)
    out = []
    for n in nxt:
        best = min((n + 12 * k for k in range(-2, 3)), key=lambda x: abs(x - centre))
        out.append(best)
    out = sorted(set(out))
    while len(out) < len(nxt):  # two notes landed on the same pitch: spread one up
        out.append(out[-1] + 12)
    return sorted(out)

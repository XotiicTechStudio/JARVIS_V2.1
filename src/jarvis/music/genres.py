"""Genre production approaches. Each genre has its own tempo range, feel, harmony habits,
drum style and sound palette, so a drill beat isn't a trap beat at another tempo."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Genre:
    name: str
    bpm: tuple[int, int]            # usual range
    default_bpm: int
    scales: tuple[str, ...]         # preferred scales, first = default
    progressions: tuple[tuple[str, ...], ...]  # Roman numerals (in the key's own scale)
    drums: str                      # a beats.STYLES name
    swing: float                    # 0 = straight, 0.5 = heavy (16th swing)
    bass: str                       # "808" | "sub" | "synth" | "walking" | "none"
    melody: str                     # "sparse" | "flowing" | "riff" | "arp" | "texture"
    chord_rhythm: int               # bars per chord
    sevenths: bool = False
    sounds: tuple[str, ...] = field(default_factory=tuple)  # palette words for the sample finder
    notes: str = ""                 # a short production approach JARVIS can explain


GENRES: dict[str, Genre] = {g.name: g for g in [
    Genre("trap", (130, 160), 140, ("minor", "harmonic minor", "phrygian"),
          (("i", "VI", "III", "VII"), ("i", "iv", "VI", "V"), ("i", "VI", "iv", "v")),
          "trap", 0.0, "808", "sparse", 2,
          sounds=("808", "hard kick", "snare", "clap", "hi-hat", "bell", "pluck", "dark pad"),
          notes="Half-time feel (snare on 3), fast hi-hats with rolls and triplets, long 808s "
                "that follow the kick, sparse dark melodies on bells or plucks."),
    Genre("melodic trap", (130, 160), 145, ("minor", "dorian", "harmonic minor"),
          (("i", "VI", "III", "VII"), ("VI", "VII", "i", "i"), ("i", "v", "VI", "iv")),
          "trap", 0.0, "808", "flowing", 1, sevenths=True,
          sounds=("808", "piano", "guitar", "bell", "pad", "vocal chop", "hi-hat"),
          notes="Trap drums under emotional chords (sevenths, ninths), a singable melody, "
                "guitar or piano lead, 808 gliding between chord roots."),
    Genre("drill", (138, 146), 142, ("minor", "harmonic minor", "phrygian"),
          (("i", "VI", "VII", "i"), ("i", "bII", "i", "VII"), ("i", "iv", "VI", "V")),
          "drill", 0.0, "808", "riff", 2,
          sounds=("sliding 808", "drill snare", "rim", "hi-hat", "choir", "strings", "piano"),
          notes="Triplet-feel hats, syncopated off-beat snares (on 2.5 and 4), sliding 808s "
                "with big pitch jumps, dark strings/choir/piano riffs."),
    Genre("hip-hop", (80, 100), 90, ("minor", "dorian", "minor pentatonic"),
          (("i", "iv", "VII", "III"), ("ii", "V", "i", "i"), ("i", "VI", "iv", "v")),
          "boom bap", 0.25, "sub", "riff", 1, sevenths=True,
          sounds=("dusty kick", "snare", "vinyl", "rhodes", "piano", "bass", "jazz sample"),
          notes="Boom-bap: kick on 1 and the and-of-2, snare on 2 and 4, swung hats, "
                "jazzy seventh chords on Rhodes or piano."),
    Genre("r&b", (60, 90), 72, ("major", "dorian", "minor"),
          (("ii", "V", "I", "vi"), ("I", "iii", "vi", "IV"), ("i", "iv", "VII", "III")),
          "rnb", 0.2, "synth", "flowing", 1, sevenths=True,
          sounds=("rhodes", "electric piano", "soft kick", "snap", "pad", "sub bass", "vocal"),
          notes="Lush extended chords (maj7, min9), laid-back swung drums with snaps, warm "
                "Rhodes, smooth bass."),
    Genre("dark ambient", (60, 90), 70, ("phrygian", "minor", "locrian"),
          (("i", "bII", "i", "i"), ("i", "VI", "i", "VII")), "none", 0.0, "sub", "texture", 4,
          sounds=("drone", "atmosphere", "texture", "dark pad", "reverse", "metallic", "noise"),
          notes="Slow-moving drones and pads, very sparse notes, low sub, long reverbs; "
                "rhythm is optional."),
    Genre("house", (120, 128), 124, ("minor", "dorian", "major"),
          (("i", "VII", "VI", "VII"), ("vi", "IV", "I", "V"), ("i", "iv", "i", "v")),
          "house", 0.1, "synth", "riff", 1, sevenths=True,
          sounds=("909 kick", "clap", "open hat", "shaker", "piano chords", "bass", "vocal"),
          notes="Four-on-the-floor kick, clap on 2 and 4, open hats on the off-beats, "
                "piano or organ chord stabs, bouncy bass."),
    Genre("techno", (125, 140), 130, ("minor", "phrygian"),
          (("i", "i", "i", "i"), ("i", "bII", "i", "i")), "techno", 0.0, "synth", "arp", 4,
          sounds=("techno kick", "rumble", "hat", "ride", "clap", "acid", "synth stab"),
          notes="Driving kick every beat, hypnotic repeating parts, rumble bass, small changes "
                "over long sections."),
    Genre("electronic", (110, 130), 120, ("minor", "major", "dorian"),
          (("vi", "IV", "I", "V"), ("i", "VI", "III", "VII")), "house", 0.0, "synth", "arp", 1,
          sounds=("synth", "pluck", "pad", "kick", "clap", "bass", "riser"),
          notes="Synth-led: arpeggios and plucks over pads, sidechained to the kick."),
    Genre("cinematic", (70, 110), 90, ("minor", "harmonic minor", "lydian"),
          (("i", "VI", "III", "VII"), ("i", "iv", "VI", "V"), ("I", "V", "vi", "IV")),
          "cinematic", 0.0, "sub", "flowing", 2,
          sounds=("strings", "brass", "choir", "piano", "taiko", "timpani", "pad", "impact"),
          notes="Big strings and brass, slow harmonic rhythm, ostinatos, epic percussion, "
                "builds and impacts."),
    Genre("pop", (95, 125), 110, ("major", "minor"),
          (("I", "V", "vi", "IV"), ("vi", "IV", "I", "V"), ("I", "vi", "IV", "V")),
          "pop", 0.0, "synth", "flowing", 1,
          sounds=("punchy kick", "clap", "snare", "synth", "piano", "guitar", "bass"),
          notes="Strong, simple chords, a catchy repeated hook, clean punchy drums."),
    Genre("experimental", (60, 170), 100, ("locrian", "phrygian", "lydian", "blues"),
          (("i", "bII", "v", "VII"), ("I", "#iv", "I", "bVII")), "broken", 0.3, "synth",
          "texture", 1, sounds=("glitch", "noise", "texture", "metallic", "fx", "vocal chop"),
          notes="Unusual scales, broken rhythms, sound design over song form."),
]}

ALIASES = {"rap": "hip-hop", "hiphop": "hip-hop", "hip hop": "hip-hop", "boom bap": "hip-hop",
           "rnb": "r&b", "r and b": "r&b", "ambient": "dark ambient", "edm": "electronic",
           "film": "cinematic", "soundtrack": "cinematic", "uk drill": "drill",
           "ny drill": "drill", "melodic": "melodic trap"}


def find_genre(text: str) -> Genre:
    """The genre named in a request ('dark melodic trap beat' -> melodic trap). Falls back to
    trap only when nothing matches."""
    t = (text or "").lower()
    for name in sorted(list(GENRES) + list(ALIASES), key=len, reverse=True):
        if re.search(rf"(?<![a-z]){re.escape(name)}(?![a-z])", t):
            return GENRES[ALIASES.get(name, name)]
    return GENRES["trap"]


MOODS = {
    "dark": {"scales": ("phrygian", "harmonic minor", "minor"), "register": -1},
    "sad": {"scales": ("minor", "dorian"), "register": 0},
    "emotional": {"scales": ("minor", "dorian", "major"), "register": 0, "sevenths": True},
    "happy": {"scales": ("major", "lydian", "major pentatonic"), "register": 1},
    "uplifting": {"scales": ("major", "lydian"), "register": 1},
    "epic": {"scales": ("harmonic minor", "minor"), "register": 0},
    "chill": {"scales": ("dorian", "major", "minor pentatonic"), "register": 0, "sevenths": True},
    "aggressive": {"scales": ("phrygian", "harmonic minor"), "register": -1},
    "mysterious": {"scales": ("phrygian", "locrian", "harmonic minor"), "register": 0},
    "dreamy": {"scales": ("lydian", "major"), "register": 1, "sevenths": True},
}


def find_mood(text: str) -> dict[str, object]:
    t = (text or "").lower()
    for m, d in MOODS.items():
        if re.search(rf"\b{m}", t):
            return {"name": m, **d}
    return {"name": "", "scales": (), "register": 0}

"""The music production team: specialist steps JARVIS runs in order, each doing real work.

Director        reads the brief: genre, mood, key, tempo, length (from the words)
Theory          picks scale and progression for genre + mood
Beat producer   drums, then 808/bass locked to the kick
Composer        chords and melody (and a counter-melody when there's room)
Sound designer  finds sounds for each role in the user's library (if indexed)
DAW operator    puts it in Ableton (if connected) or opens the MIDI
Quality control re-reads every file: valid MIDI, notes in key, sane ranges, timing in bounds
The log says which specialist did what; QC failures are reported, not hidden.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from jarvis.music import midi as M
from jarvis.music import theory as T
from jarvis.music.genres import find_genre, find_mood
from jarvis.music.project import Project, Studio

_KEY_IN = re.compile(r"\bin\s+([A-Ga-g][#b]?\s*(?:minor|major|min|maj|m(?![a-z])|dorian|"
                     r"phrygian|lydian|mixolydian|locrian|harmonic minor)?)\b", re.I)
_BPM_IN = re.compile(r"\b(\d{2,3})\s*(?:bpm|beats per minute)\b", re.I)
_BARS_IN = re.compile(r"\b(\d{1,2})\s*bars?\b", re.I)


@dataclass
class Brief:
    genre: str
    mood: str
    key: str
    bpm: float | None
    bars: int


def read_brief(text: str) -> Brief:
    g = find_genre(text)
    mood = str(find_mood(text).get("name") or "")
    key = ""
    m = _KEY_IN.search(text)
    if m:
        try:
            key = T.parse_key(m.group(1)).name
        except T.TheoryError:
            key = ""
    b = _BPM_IN.search(text)
    bpm = float(b.group(1)) if b and 40 <= int(b.group(1)) <= 250 else None
    bars = _BARS_IN.search(text)
    return Brief(g.name, mood, key, bpm, int(bars.group(1)) if bars else 8)


@dataclass
class Step:
    who: str
    did: str
    ok: bool = True


@dataclass
class Session:
    project: Project
    steps: list[Step] = field(default_factory=list)

    def log(self, who: str, did: str, ok: bool = True) -> None:
        self.steps.append(Step(who, did, ok))


def quality_check(studio: Studio, p: Project) -> list[str]:
    """Problems found by re-reading the project's files (empty = all good)."""
    issues = []
    key = p.key_obj
    for part, name in p.parts.items():
        f = studio.folder(p.name) / "MIDI" / name
        try:
            mf = M.read(f)
        except (OSError, ValueError) as e:
            issues.append(f"{part}: {name} can't be read back ({e})")
            continue
        notes = [n for t in mf.tracks for n in t.notes]
        if not notes:
            issues.append(f"{part}: no notes")
            continue
        if abs(mf.bpm - p.bpm) > 0.05:
            issues.append(f"{part}: tempo {mf.bpm} instead of {p.bpm:g}")
        limit = p.bars * p.time_sig[0] + 0.5
        late = [n for n in notes if n.start + n.length > limit + 4]
        if late:
            issues.append(f"{part}: {len(late)} notes run past the end")
        if part in ("melody", "chords", "counter", "pad", "arp"):
            out = [n for n in notes if not key.contains(n.pitch)]
            borrowed = any(t.lstrip().startswith(("b", "#")) for t in p.progression)
            if out and not borrowed and len(out) > len(notes) * 0.02:
                issues.append(f"{part}: {len(out)} notes outside {key.name}")
        if part == "bass" and any(n.pitch > 60 for n in notes):
            issues.append("bass: notes too high for a bass")
        if part == "melody" and not all(48 <= n.pitch <= 96 for n in notes):
            issues.append("melody: notes outside a playable range")
    return issues


def produce(studio: Studio, brief_text: str, name: str = "",
            find_sound: Callable[[str], list[Any]] | None = None,
            daw_send: Callable[[], str] | None = None) -> Session:
    b = read_brief(brief_text)
    base = name or " ".join(w.capitalize() for w in re.findall(r"[A-Za-z]+", brief_text)[:4]) \
        or "New Track"
    n, i = base, 2
    while n.replace(" ", "_") in studio.names():
        n, i = f"{base} {i}", i + 1
    p = studio.create(n, brief_text, b.genre, b.key, b.bpm, b.bars)
    s = Session(p)
    s.log("Music Director", f"brief read: {b.genre}" + (f", {b.mood}" if b.mood else "")
          + f", {p.key}, {p.bpm:g} BPM, {p.bars} bars -> project {p.name}")
    chords = studio.chords_for(p)
    studio.save(p, "progression chosen")
    s.log("Music Theory", f"{p.key} with {' - '.join(p.progression)} "
          f"({' | '.join(c.name for c in chords[:len(p.progression)])})")
    for part, who in (("drums", "Beat Producer"), ("bass", "Beat Producer"),
                      ("chords", "Composer"), ("melody", "Composer")):
        f, summary = studio.generate(p, part)
        s.log(who, f"{part}: {summary} -> {f.name}")
    if p.bars >= 8 and p.genre_obj.melody in ("flowing", "sparse"):
        f, summary = studio.generate(p, "counter")
        s.log("Composer", f"counter melody: {summary} -> {f.name}")
    if find_sound is not None:
        found = []
        for role in ("808" if p.genre_obj.bass == "808" else "bass", "kick", "snare",
                     "hi-hat", p.genre_obj.sounds[-1] if p.genre_obj.sounds else "pad"):
            hits = find_sound(f"{b.mood} {role}".strip())
            if hits:
                p.samples[role] = hits[0].path
                found.append(f"{role}: {hits[0].name}")
        if found:
            studio.save(p, "sounds chosen")
            s.log("Sound Designer", "from your library: " + "; ".join(found))
        else:
            s.log("Sound Designer", "no matching sounds in the library index (index a sample "
                  "folder with music_find_sounds)", ok=False)
    full = studio.combine(p)
    s.log("Composer", f"all parts in {full.name}")
    if daw_send is not None:
        try:
            s.log("DAW Operator", daw_send())
        except Exception as e:  # noqa: BLE001 - a DAW problem is reported, not fatal
            s.log("DAW Operator", f"not done: {e}", ok=False)
    issues = quality_check(studio, studio.load(p.name))
    s.log("Quality Control", "all files read back fine: valid MIDI, right tempo, notes in key"
          if not issues else "problems: " + "; ".join(issues), ok=not issues)
    s.project = studio.load(p.name)
    return s


def report(s: Session, folder: str) -> str:
    lines = [f"{'✓' if st.ok else '✗'} {st.who}: {st.did}" for st in s.steps]
    return (f"Produced {s.project.name} ({s.project.genre}, {s.project.key}, "
            f"{s.project.bpm:g} BPM):\n" + "\n".join(lines) + f"\nFolder: {folder}")

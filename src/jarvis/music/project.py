"""Music projects on disk, and the producer pipeline that fills them.

<files>/Music/Projects/<Name>/
    project_info.json   name, genre, bpm, key, time signature, brief, parts, revisions, notes
    MIDI/  Samples/ (references, never copies of the user's libraries)  Exports/  Analysis/
    Notes/  Backups/

Files are never overwritten: a new take is saved as part_v2.mid, part_v3.mid...; the info file
is backed up before each change. The active project is remembered so "make the drums harder"
works without repeating its name, key or tempo.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from jarvis.music import beats as B
from jarvis.music import compose as C
from jarvis.music import midi as M
from jarvis.music import theory as T
from jarvis.music.genres import Genre, find_genre, find_mood

SUBDIRS = ("MIDI", "Samples", "Exports", "Analysis", "Notes", "Backups")
PARTS = ("chords", "melody", "counter", "bass", "drums", "pad", "arp")
MAX_BARS = 64


class MusicError(ValueError):
    """Something to tell the user plainly."""


def safe_name(name: str) -> str:
    n = re.sub(r"[^\w \-]", "", name).strip().replace(" ", "_")[:60]
    if not n:
        raise MusicError("give the project a name with letters or numbers")
    return n


@dataclass
class Project:
    name: str
    genre: str
    bpm: float
    key: str
    time_sig: tuple[int, int] = (4, 4)
    bars: int = 8
    brief: str = ""
    seed: int = 1
    energy: float = 0.6
    swing: float = 0.0
    progression: list[str] = field(default_factory=list)
    parts: dict[str, str] = field(default_factory=dict)     # part -> latest MIDI file name
    samples: dict[str, str] = field(default_factory=dict)   # role -> path of chosen sample
    daw_project: str = ""
    revisions: list[dict[str, Any]] = field(default_factory=list)
    exports: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    created: str = ""

    @property
    def key_obj(self) -> T.Key:
        return T.parse_key(self.key)

    @property
    def genre_obj(self) -> Genre:
        return find_genre(self.genre)


class Studio:
    """All music projects plus the active one."""

    def __init__(self, root: Path) -> None:
        self.root = root / "Projects"
        self.active: str = ""

    def folder(self, name: str) -> Path:
        return self.root / safe_name(name)

    def names(self) -> list[str]:
        if not self.root.exists():
            return []
        return sorted(p.name for p in self.root.iterdir() if (p / "project_info.json").exists())

    def load(self, name: str = "") -> Project:
        name = name or self.active
        if not name:
            raise MusicError("no music project is open: create one first")
        f = self.folder(name) / "project_info.json"
        if not f.exists():
            raise MusicError(f"there's no music project called {name!r}")
        d = json.loads(f.read_text(encoding="utf-8"))
        d["time_sig"] = tuple(d.get("time_sig", (4, 4)))
        p = Project(**{k: d[k] for k in Project.__dataclass_fields__ if k in d})
        self.active = p.name
        return p

    def save(self, p: Project, change: str = "") -> Path:
        folder = self.folder(p.name)
        for s in SUBDIRS:
            (folder / s).mkdir(parents=True, exist_ok=True)
        info = folder / "project_info.json"
        if info.exists():  # backup before every change
            stamp = time.strftime("%Y%m%d-%H%M%S")
            shutil.copy2(info, folder / "Backups" / f"project_info_{stamp}.json")
            backups = sorted((folder / "Backups").glob("project_info_*.json"))
            for old in backups[:-30]:
                old.unlink()
        if change:
            p.revisions.append({"at": time.strftime("%Y-%m-%d %H:%M"), "change": change[:300]})
        tmp = info.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(p), indent=2), encoding="utf-8")
        tmp.replace(info)
        self.active = p.name
        return folder

    def create(self, name: str, brief: str = "", genre: str = "", key: str = "",
               bpm: float | None = None, bars: int = 8, time_sig: str = "4/4") -> Project:
        n = safe_name(name)
        if (self.folder(n) / "project_info.json").exists():
            raise MusicError(f"a project called {n} already exists: open it instead")
        g = find_genre(genre or brief)
        mood = find_mood(brief)
        if key:
            k = T.parse_key(key)
        else:
            mood_scales = mood.get("scales")
            scales = (list(mood_scales) if isinstance(mood_scales, tuple) and mood_scales
                      else list(g.scales))
            scale = next((s for s in scales if s in g.scales), scales[0])
            k = T.Key(T.pitch_class("F" if "minor" in scale or scale in ("phrygian", "dorian",
                                                                         "locrian") else "C"),
                      scale)
        tempo = float(bpm) if bpm else float(g.default_bpm)
        if not 20 <= tempo <= 300:
            raise MusicError("BPM must be between 20 and 300")
        bars = max(1, min(MAX_BARS, int(bars)))
        try:
            num, den = (int(x) for x in time_sig.split("/"))
        except ValueError:
            raise MusicError("time signature looks like 4/4 or 6/8") from None
        p = Project(n, g.name, tempo, k.name, (num, den), bars, brief[:500],
                    swing=g.swing, created=time.strftime("%Y-%m-%d %H:%M"))
        self.save(p, f"created: {g.name}, {k.name}, {tempo:g} BPM")
        return p

    # --- generating parts --------------------------------------------------------------------
    def _next_file(self, p: Project, part: str) -> Path:
        mdir = self.folder(p.name) / "MIDI"
        v = 1
        while (mdir / f"{part}_v{v}.mid").exists():
            v += 1
        return mdir / f"{part}_v{v}.mid"

    def chords_for(self, p: Project) -> list[C.Chord]:
        g = p.genre_obj
        nums = p.progression or list(C.pick_numerals(g, p.seed))
        p.progression = list(nums)
        per = max(1, g.chord_rhythm)
        reps = max(1, -(-p.bars // (len(nums) * per)))
        chords = C.progression(p.key_obj, nums, per, p.time_sig[0], g.sevenths
                               or bool(find_mood(p.brief).get("sevenths")), repeats=reps)
        limit = p.bars * p.time_sig[0]
        return [c for c in chords if c.start < limit]

    def generate(self, p: Project, part: str, revise: str = "") -> tuple[Path, str]:
        """Writes one part as a new MIDI file and records it. Returns (file, summary)."""
        if part not in PARTS:
            raise MusicError(f"part must be one of: {', '.join(PARTS)}")
        if revise:
            p.seed += 1
            r = revise.lower()
            if any(w in r for w in ("darker", "sadder", "moodier")):
                k = p.key_obj
                if k.scale == "major":
                    p.key = T.Key(k.tonic, "minor").name
                elif k.scale in ("minor", "dorian"):
                    p.key = T.Key(k.tonic, "phrygian" if "darker" in r else "harmonic minor").name
            if any(w in r for w in ("harder", "aggressive", "more energy", "busier", "bounce",
                                    "movement")):
                p.energy = min(1.0, p.energy + 0.2)
            if any(w in r for w in ("simpler", "calmer", "softer", "less busy")):
                p.energy = max(0.1, p.energy - 0.2)
            if "swing" in r or "bounce" in r:
                p.swing = min(0.5, p.swing + 0.15)
            if "progression" in r or "chords" in r:
                p.progression = []
        g, key = p.genre_obj, p.key_obj
        chords = self.chords_for(p)
        tracks: list[M.Track]
        if part == "chords":
            rhythm = "stabs" if g.name in ("house", "pop") else "hold"
            prog = C.GM["epiano"] if g.name in ("r&b", "hip-hop") else C.GM["piano"]
            tracks = [C.chord_track(chords, program=prog, rhythm=rhythm, seed=p.seed)]
            summary = " | ".join(c.name for c in chords[: len(p.progression)])
            summary = f"progression {' - '.join(p.progression)} = {summary}"
        elif part == "melody":
            octv = 5 + int(find_mood(p.brief).get("register", 0) or 0)  # type: ignore[call-overload]
            notes = C.melody(key, chords, p.bars, g.melody, octv, p.seed,
                             complexity=p.energy, beats_per_bar=p.time_sig[0])
            prog = C.GM["bell"] if g.name in ("trap", "drill") else C.GM["lead"]
            tracks = [M.Track("Melody", notes, 1, prog)]
            summary = f"{len(notes)} notes, {g.melody} style, in {key.name}"
        elif part == "counter":
            main = self._load_part(p, "melody")
            if not main:
                main = C.melody(key, chords, p.bars, g.melody, 5, p.seed)
            notes = C.counter_melody(key, main, chords, p.seed)
            tracks = [M.Track("Counter melody", notes, 3, C.GM["strings"])]
            summary = f"{len(notes)} notes under the melody"
        elif part == "bass":
            drum_notes = self._load_part(p, "drums")
            kicks = sorted(n.start for n in drum_notes if n.pitch == B.KICK) or None
            notes = C.bassline(chords, g.bass if g.bass != "none" else "sub", kicks, p.seed)
            prog = C.GM["synth bass"] if g.bass in ("808", "synth") else C.GM["bass"]
            tracks = [M.Track("808" if g.bass == "808" else "Bass", notes, 4, prog)]
            glides = sum(n.glide for n in notes)
            summary = (f"{len(notes)} notes following the roots"
                       + (" and the kick" if kicks else "") + (f", {glides} slides" if glides
                                                              else ""))
        elif part == "drums":
            tr = B.drums(g.drums, p.bars, p.seed, p.swing, energy=p.energy)
            tracks = [tr]
            summary = f"{g.drums} groove: {B.describe(tr)}"
        elif part == "pad":
            tracks = [C.pad_track(chords)]
            summary = "pad holding the chords an octave up"
        else:
            tracks = [M.Track("Arp", C.arpeggio(chords, 0.25 if p.energy > 0.5 else 0.5,
                                                "updown"), 5, C.GM["pluck"])]
            summary = "arpeggio through the chords"
        f = self._next_file(p, part)
        M.write(f, tracks, p.bpm, p.time_sig, title=f"{p.name} {part}")
        p.parts[part] = f.name
        self.save(p, f"{part}: {f.name}" + (f" (revised: {revise[:80]})" if revise else ""))
        return f, summary

    def _load_part(self, p: Project, part: str) -> list[M.Note]:
        name = p.parts.get(part)
        if not name:
            return []
        try:
            mf = M.read(self.folder(p.name) / "MIDI" / name)
        except (OSError, ValueError):
            return []
        return [n for t in mf.tracks for n in t.notes]

    def combine(self, p: Project) -> Path:
        """All current parts in one multi-track MIDI file (for a DAW to open at once)."""
        tracks: list[M.Track] = []
        for part in PARTS:
            name = p.parts.get(part)
            if name:
                mf = M.read(self.folder(p.name) / "MIDI" / name)
                tracks += mf.tracks
        if not tracks:
            raise MusicError("nothing generated yet")
        f = self._next_file(p, "full")
        M.write(f, tracks, p.bpm, p.time_sig, title=p.name)
        self.save(p, f"combined all parts: {f.name}")
        return f

    def status(self, p: Project) -> str:
        parts = ", ".join(f"{k} ({v})" for k, v in p.parts.items()) or "none yet"
        prog = " - ".join(p.progression) or "not chosen yet"
        last = p.revisions[-1]["change"] if p.revisions else ""
        return (f"Music project {p.name}: {p.genre}, {p.key}, {p.bpm:g} BPM, "
                f"{p.time_sig[0]}/{p.time_sig[1]}, {p.bars} bars, energy {p.energy:.1f}, "
                f"swing {p.swing:.2f}. Progression: {prog}. Parts: {parts}. "
                f"Folder: {self.folder(p.name)}. Last change: {last}")

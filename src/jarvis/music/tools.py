"""The JARVIS tools for music (registered in services like every other tool). Each runs real
code (writes real MIDI, reads real audio, talks to a real DAW) and says what it actually did."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from jarvis.music import theory as T
from jarvis.music.project import PARTS, MusicError, Studio

log = logging.getLogger(__name__)


def install(box: Any, music_dir: Path) -> Studio:
    from jarvis.core.permissions import Risk
    from jarvis.tools.base import Param, Tool

    studio = Studio(music_dir)

    def safe(fn: Any) -> Any:
        async def run(a: dict[str, Any]) -> str:
            try:
                return str(await asyncio.to_thread(fn, a))
            except (MusicError, T.TheoryError, ValueError) as e:
                return f"Not done: {e}"
            except OSError as e:
                log.exception("music tool failed")
                return f"Not done: a file problem ({e.strerror or e})."
        return run

    def create(a: dict[str, Any]) -> str:
        p = studio.create(str(a.get("name") or "New beat"), str(a.get("brief") or ""),
                          str(a.get("genre") or ""), str(a.get("key") or ""),
                          float(a["bpm"]) if a.get("bpm") else None, int(a.get("bars") or 8))
        return (f"Created music project {p.name}: {p.genre}, {p.key}, {p.bpm:g} BPM, {p.bars} "
                f"bars. It's the active project now. Folder: {studio.folder(p.name)}")

    def open_(a: dict[str, Any]) -> str:
        name = str(a.get("name") or "")
        if not name:
            names = studio.names()
            return ("Music projects: " + ", ".join(names)) if names else "No music projects yet."
        return studio.status(studio.load(name))

    def status(a: dict[str, Any]) -> str:
        return studio.status(studio.load())

    def setting(a: dict[str, Any]) -> str:
        p = studio.load()
        changed = []
        if a.get("bpm"):
            bpm = float(a["bpm"])
            if not 20 <= bpm <= 300:
                raise MusicError("BPM must be between 20 and 300")
            p.bpm = bpm
            changed.append(f"BPM {bpm:g}")
        if a.get("key"):
            p.key = T.parse_key(str(a["key"])).name
            changed.append(f"key {p.key}")
        if a.get("bars"):
            p.bars = max(1, min(64, int(a["bars"])))
            changed.append(f"{p.bars} bars")
        if a.get("genre"):
            from jarvis.music.genres import find_genre
            p.genre = find_genre(str(a["genre"])).name
            changed.append(f"genre {p.genre}")
        if a.get("progression"):
            toks = str(a["progression"]).replace("-", " ").split()
            for t in toks:
                T.parse_roman(t)
            p.progression = toks
            changed.append(f"progression {' - '.join(toks)}")
        if not changed:
            return "Nothing to change: give a BPM, key, bars, genre or progression."
        studio.save(p, "set " + ", ".join(changed))
        return ("Changed " + ", ".join(changed) + f" on {p.name}. Parts already made keep "
                "their old settings until you regenerate them.")

    def generate(a: dict[str, Any]) -> str:
        p = studio.load()
        f, summary = studio.generate(p, str(a.get("part") or ""), str(a.get("revise") or ""))
        return f"Made the {a.get('part')} for {p.name}: {summary}. Saved as {f}"

    def make_beat(a: dict[str, Any]) -> str:
        brief = str(a.get("brief") or "a beat")
        name = str(a.get("name") or "")
        if name or not studio.active:
            base = name or " ".join(brief.split()[:4]).title() or "New beat"
            n, i = base, 2
            while n.replace(" ", "_") in studio.names():
                n, i = f"{base} {i}", i + 1
            p = studio.create(n, brief, str(a.get("genre") or ""), str(a.get("key") or ""),
                              float(a["bpm"]) if a.get("bpm") else None,
                              int(a.get("bars") or 8))
        else:
            p = studio.load()
        lines = []
        for part in ("drums", "chords", "melody", "bass"):
            f, summary = studio.generate(p, part)
            lines.append(f"- {part}: {summary} ({f.name})")
        full = studio.combine(p)
        return (f"Beat made in project {p.name} ({p.genre}, {p.key}, {p.bpm:g} BPM, {p.bars} "
                "bars):\n" + "\n".join(lines) + f"\nAll parts in one file: {full}\n"
                "(Real MIDI files: open them in a DAW or import with music_daw.)")

    def combine(a: dict[str, Any]) -> str:
        p = studio.load()
        f = studio.combine(p)
        return f"Saved {p.name}: every part in {f} (earlier takes kept)."

    box.add(Tool("music_create_project", "Start a new music project (beat/song) and make it "
                 "the active one. Use when the user wants to make music from scratch.",
                 Risk.SAFE, safe(create),
                 {"name": Param("string", "Project name", max_len=60),
                  "brief": Param("string", "What the user asked for, in their words",
                                 max_len=500),
                  "genre": Param("string", "trap, melodic trap, drill, hip-hop, r&b, house, "
                                 "techno, cinematic, pop, dark ambient...", max_len=40),
                  "key": Param("string", "e.g. F minor, C major, A dorian", max_len=30),
                  "bpm": Param("number", "Tempo"), "bars": Param("integer", "Length in bars")},
                 ("name",), summary=lambda a: f"New music project {a.get('name')}"))
    box.add(Tool("music_make_beat", "Make a whole beat right now (drums, chords, melody, "
                 "bass/808) as real MIDI files, in a new project or the active one. Use for "
                 "'make me a beat', 'let's make some music'.", Risk.SAFE, safe(make_beat),
                 {"brief": Param("string", "The request (genre, mood, key, tempo words)",
                                 max_len=500),
                  "name": Param("string", "A project name (new project)", max_len=60),
                  "genre": Param("string", "Genre if said", max_len=40),
                  "key": Param("string", "Key if said", max_len=30),
                  "bpm": Param("number", "Tempo if said"),
                  "bars": Param("integer", "Length in bars")},
                 ("brief",), summary=lambda a: f"Make a beat: {a.get('brief', '')}"))
    box.add(Tool("music_generate", "Make or remake ONE part of the active music project as a "
                 "new MIDI take (old takes are kept). For revisions put the user's words in "
                 "'revise' ('darker', 'harder', 'more bounce', 'different chords').",
                 Risk.SAFE, safe(generate),
                 {"part": Param("string", "Which part", enum=PARTS),
                  "revise": Param("string", "How to change it, if revising", max_len=200)},
                 ("part",), summary=lambda a: f"Music: {a.get('part')} {a.get('revise', '')}"))
    box.add(Tool("music_set", "Change the active music project's tempo, key, length, genre or "
                 "chord progression (Roman numerals like 'i VI III VII').", Risk.SAFE,
                 safe(setting),
                 {"bpm": Param("number", "New tempo"),
                  "key": Param("string", "New key", max_len=30),
                  "bars": Param("integer", "New length in bars"),
                  "genre": Param("string", "New genre", max_len=40),
                  "progression": Param("string", "Roman numerals", max_len=60)},
                 (), summary=lambda a: "Music settings"))
    box.add(Tool("music_project", "Open a music project by name (makes it active), or list "
                 "them with no name.", Risk.SAFE, safe(open_),
                 {"name": Param("string", "Project name", max_len=60)}, (),
                 summary=lambda a: f"Music project {a.get('name', '')}"))
    box.add(Tool("music_status", "What the active music project is: genre, key, BPM, parts "
                 "made, folder. Use before changing it if unsure.", Risk.SAFE, safe(status),
                 {}, (), summary=lambda a: "Music project status"))
    box.add(Tool("music_save", "Save the active music project: all current parts combined in "
                 "one multi-track MIDI file (nothing is overwritten).", Risk.SAFE,
                 safe(combine), {}, (), summary=lambda a: "Save the music project"))
    return studio

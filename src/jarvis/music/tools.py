"""The JARVIS tools for music (registered in services like every other tool). Each runs real
code (writes real MIDI, reads real audio, talks to a real DAW) and says what it actually did."""

from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path
from typing import Any

from jarvis.music import theory as T
from jarvis.music.project import PARTS, MusicError, Studio

log = logging.getLogger(__name__)

PREFIX = "music_"
# the music tools are offered to the model only when the talk is about music
TOPIC = re.compile(r"\b(music|beat|beats|song|songs|track|melody|melodies|chords?|"
                   r"progression|808s?|drums?|hi-?hats?|snare|kick|bass(line)?|bpm|tempo|"
                   r"key of|minor|major|midi|samples?|sounds?|mix(ing)?|master(ing)?|"
                   r"ableton|fl studio|daw|reaper|producer|produce|trap|drill|hip-?hop|"
                   r"r&b|house|techno|lo-?fi|ambient|cinematic|vocals?|loudness|lufs|"
                   r"verse|chorus|hook|instrumental)\b", re.I)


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
    from jarvis.music import analysis as AN
    from jarvis.music import daw as D
    from jarvis.music import samples as SM

    library = SM.Library(music_dir)
    ableton = D.Ableton()

    def user_file(raw: str) -> Path:
        p = Path(raw.strip().strip('"')).expanduser()
        if not p.is_absolute():  # a project file by name: Exports/ then the project folder
            if studio.active:
                for cand in (studio.folder(studio.active) / "Exports" / p,
                             studio.folder(studio.active) / p):
                    if cand.exists():
                        return cand
        if not p.is_file():
            raise MusicError(f"there's no file at {p}")
        return p

    def analyze(a: dict[str, Any]) -> str:
        f = user_file(str(a.get("file") or ""))
        r = AN.analyze(f)
        text = r.text()
        if studio.active:  # keep the report with the project
            folder = studio.folder(studio.active) / "Analysis"
            folder.mkdir(parents=True, exist_ok=True)
            import time as _t
            (folder / f"{f.stem}_{_t.strftime('%Y%m%d-%H%M%S')}.txt").write_text(
                text, encoding="utf-8")
        return text + "\n(Measurements of the actual audio; tempo and key are estimates.)"

    def find_sounds(a: dict[str, Any]) -> str:
        if a.get("add_folder"):
            folders = library.add_folder(Path(str(a["add_folder"])))
            return library.index() + f" Folders: {len(folders)}."
        library.load()
        if a.get("reindex") or not library.samples:
            note = library.index()
            if not library.samples:
                return (note + " No sounds found. Tell me which folder your samples are in "
                        "(add_folder) and I'll index it.")
        desc = str(a.get("description") or "")
        hits = library.search(desc, int(a.get("limit") or 8), str(a.get("category") or ""))
        if not hits:
            return (f"No sound in the index matches {desc!r} ({len(library.samples)} sounds "
                    f"indexed {library.indexed_at}).")
        return (f"Best matches for {desc!r} (from {len(library.samples)} sounds):\n"
                + "\n".join(f"{i}. {SM.describe(s, why)}" for i, (_, s, why) in
                            enumerate(hits, 1))
                + "\nSay which one to preview or use.")

    def preview(a: dict[str, Any]) -> str:
        f = user_file(str(a.get("file") or ""))
        x, sr = AN.load(f, max_seconds=15)
        try:
            import sounddevice as sd

            sd.play(x, sr)
        except Exception as e:  # noqa: BLE001 - no audio device: say so
            return f"Couldn't play it ({e})."
        return f"Playing {f.name} ({min(15.0, x.shape[0] / sr):.1f} s) on the PC speakers."

    def use_sound(a: dict[str, Any]) -> str:
        p = studio.load()
        f = user_file(str(a.get("file") or ""))
        role = str(a.get("role") or SM.category_of(f.stem) or "sound")[:30]
        p.samples[role] = str(f)   # a reference: the user's file is never copied or moved
        studio.save(p, f"chose {f.name} as the {role}")
        return f"Using {f.name} as the {role} in {p.name} (left where it is: {f})."

    def daw(a: dict[str, Any]) -> str:
        action = str(a.get("action") or "status")
        if action == "status":
            found = D.detect()
            lines = [f"- {d.name}: " + ("installed" if d.installed else "not in the app list")
                     + (", running" if d.running else "") + f"; works through {d.control}"
                     for d in found] or ["- No DAW found on this PC (Ableton, FL Studio, "
                                         "REAPER, Logic, Pro Tools, Studio One, Bitwig...)."]
            if any(d.name == "Ableton Live" for d in found):
                st = ableton.status()
                lines.append("Ableton control: " + (f"connected (Live {st.get('version', '?')}, "
                             f"{st.get('tempo', '?')} BPM, {st.get('tracks', '?')} tracks)"
                             if st["connected"] else f"not connected: {st['error']}. "
                             + D.SETUP_ABLETON))
            return "DAWs on this PC:\n" + "\n".join(lines)
        if action == "open_midi":
            p = studio.load()
            full = studio.combine(p)
            import os
            import sys
            if sys.platform == "win32":
                os.startfile(str(full))  # type: ignore[attr-defined]  # noqa: S606
            else:
                import subprocess
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open",  # noqa: S603
                                  str(full)])
            return (f"Opened {full.name} with the app set for MIDI files. If no DAW opens it, "
                    f"drag it into your DAW: {full}")
        try:
            if action == "tempo":
                return ableton.set_tempo(float(a.get("value") or studio.load().bpm))
            if action in ("play", "stop"):
                return ableton.play(action == "play")
            if action == "send_project":
                p = studio.load()
                ableton.set_tempo(p.bpm)
                done = []
                from jarvis.music import midi as MI
                for part, fname in p.parts.items():
                    mf = MI.read(studio.folder(p.name) / "MIDI" / fname)
                    for t in mf.tracks:
                        length = max(4.0, -(-t.end() // 4) * 4)
                        done.append(ableton.add_midi_clip(f"{p.name} {part}", t.notes, length))
                return "In Ableton Live:\n" + "\n".join(f"- {d}" for d in done)
        except ConnectionError as e:
            return f"Not done in Ableton: {e}. {D.SETUP_ABLETON}"
        return "Unknown DAW action."

    def mix(a: dict[str, Any]) -> str:
        from jarvis.music import mastering as MA

        f = user_file(str(a.get("file") or ""))
        r = AN.analyze(f)
        tips = MA.mix_advice(r, str(a.get("complaint") or ""))
        return (r.text() + "\nSuggestions (not applied; tell me which to do in the DAW):\n"
                + "\n".join(f"- {t}" for t in tips))

    def master(a: dict[str, Any]) -> str:
        from jarvis.music import mastering as MA

        f = user_file(str(a.get("file") or ""))
        out_dir = (studio.folder(studio.active) / "Exports") if studio.active else f.parent
        out, report = MA.master(f, out_dir, str(a.get("target") or "streaming"))
        if studio.active:
            p = studio.load()
            p.exports.append(str(out))
            studio.save(p, f"mastered {f.name} -> {out.name}")
        return report

    def produce(a: dict[str, Any]) -> str:
        from jarvis.music import team as TM

        library.load()
        finder = ((lambda d: [h[1] for h in library.search(d, 1)]) if library.samples
                  else None)
        sender = None
        if a.get("to_ableton"):
            def sender() -> str:
                if not ableton.connected():
                    raise ConnectionError("Ableton isn't connected (" + ableton.last_error + ")")
                return daw({"action": "send_project"})
        sess = TM.produce(studio, str(a.get("brief") or "a beat"), str(a.get("name") or ""),
                          finder, sender)
        return TM.report(sess, str(studio.folder(sess.project.name)))

    box.add(Tool("music_produce", "Produce a track with the full music team (director, theory, "
                 "beat producer, composer, sound designer, DAW operator, quality control): "
                 "reads genre/mood/key/BPM/bars from the request, writes every part as MIDI, "
                 "picks sounds from the library, optionally puts it in Ableton, and checks "
                 "every file. Best tool for 'let's make some music' / 'make me a ... beat'.",
                 Risk.SAFE, safe(produce),
                 {"brief": Param("string", "The user's request, in their words", max_len=500),
                  "name": Param("string", "Project name if given", max_len=60),
                  "to_ableton": Param("boolean", "Also put it into Ableton Live")},
                 ("brief",), summary=lambda a: f"Produce: {a.get('brief', '')}"))
    box.add(Tool("music_mix_analyze", "Check a mix (audio file) and give mixing suggestions "
                 "tied to the measurements and the user's complaint ('808 too loud', "
                 "'vocals buried', 'drums need to hit harder').", Risk.SAFE, safe(mix),
                 {"file": Param("string", "Full path of the mix", max_len=500),
                  "complaint": Param("string", "What the user doesn't like", max_len=200)},
                 ("file",), summary=lambda a: f"Mix check {a.get('file')}"))
    box.add(Tool("music_master_audio", "Master a finished mix into a NEW file (the original is "
                 "never changed): EQ only where measured problems are, glue compression, "
                 "loudness for the target and a true-peak limiter, then before/after numbers.",
                 Risk.SAFE, safe(master),
                 {"file": Param("string", "Full path of the mix", max_len=500),
                  "target": Param("string", "Where it's going", enum=(
                      "streaming", "spotify", "youtube", "apple music", "soundcloud", "club",
                      "podcast", "demo"))},
                 ("file",), summary=lambda a: f"Master {a.get('file')}"))
    box.add(Tool("music_analyze_audio", "Analyse an audio file (WAV/AIFF; MP3/FLAC need "
                 "ffmpeg): loudness (LUFS), peaks, clipping, dynamics, stereo/phase, frequency "
                 "balance, silence, tempo and key estimates, and likely mix problems. Use for "
                 "'analyze this beat', 'what's wrong with my mix'.", Risk.SAFE, safe(analyze),
                 {"file": Param("string", "Full path of the audio file (or a file name in the "
                                "project's Exports)", max_len=500)},
                 ("file",), summary=lambda a: f"Analyse {a.get('file')}"))
    box.add(Tool("music_find_sounds", "Search the user's sample library by description "
                 "('dark atmospheric bell', 'hard 808 that slides', 'warm analog pad'). Indexes "
                 "the sample folders (read-only) the first time; add_folder adds one.",
                 Risk.SAFE, safe(find_sounds),
                 {"description": Param("string", "What sound", max_len=200),
                  "category": Param("string", "Instrument category if clear",
                                    enum=tuple(SM.CATEGORIES)),
                  "limit": Param("integer", "How many results"),
                  "add_folder": Param("string", "A sample folder to add and index",
                                      max_len=400),
                  "reindex": Param("boolean", "Rescan the folders")},
                 (), summary=lambda a: f"Find sounds: {a.get('description', '')}"))
    box.add(Tool("music_preview_sound", "Play an audio file (up to 15 s) on the PC speakers so "
                 "the user can hear it.", Risk.MONITOR, safe(preview),
                 {"file": Param("string", "Full path of the sound", max_len=500)},
                 ("file",), summary=lambda a: f"Preview {a.get('file')}"))
    box.add(Tool("music_use_sound", "Choose a sound for the active music project (e.g. as the "
                 "808 or the kick). The file stays where it is.", Risk.SAFE, safe(use_sound),
                 {"file": Param("string", "Full path of the sound", max_len=500),
                  "role": Param("string", "Its job: 808, kick, snare, bell...", max_len=30)},
                 ("file",), summary=lambda a: f"Use {a.get('file')}"))
    box.add(Tool("music_daw", "The DAW: 'status' (which DAWs are installed/running and if "
                 "Ableton is connected), 'send_project' (put the active project's parts into "
                 "Ableton as MIDI clips), 'tempo', 'play', 'stop' (Ableton), 'open_midi' (open "
                 "the project's MIDI with the MIDI app, e.g. FL Studio). Only reports what the "
                 "DAW confirmed.", Risk.MONITOR, safe(daw),
                 {"action": Param("string", "What to do", enum=("status", "send_project",
                                                               "tempo", "play", "stop",
                                                               "open_midi")),
                  "value": Param("number", "Tempo for 'tempo'")},
                 ("action",), summary=lambda a: f"DAW: {a.get('action')}"))
    return studio

"""Music module: theory, valid MIDI (written and read back), musical rules in the generated
parts, projects that never overwrite."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.music import beats as B
from jarvis.music import compose as C
from jarvis.music import midi as M
from jarvis.music import theory as T
from jarvis.music.genres import find_genre
from jarvis.music.project import MusicError, Studio


def test_keys_scales_and_chords() -> None:
    fm = T.parse_key("F minor")
    assert fm.name == "F minor" and T.parse_key("Fm") == fm and T.parse_key("f min") == fm
    assert T.parse_key("Bb dorian").name == "A# dorian"
    assert [T.note_name(fm.degree(d)) for d in range(1, 8)] == \
        ["F4", "G4", "G#4", "A#4", "C5", "C#5", "D#5"]
    assert T.diatonic_chord(fm, 1)[1] == "min" and T.diatonic_chord(fm, 6)[1] == "maj"
    assert T.diatonic_chord(T.parse_key("C"), 5, seventh=True)[1] == "7"
    assert T.chord(60, "maj", inversion=1) == [64, 67, 72]
    with pytest.raises(T.TheoryError):
        T.parse_key("H minor")
    assert find_genre("make me a dark melodic trap beat").name == "melodic trap"
    assert find_genre("uk drill").name == "drill" and find_genre("boom bap").name == "hip-hop"


def test_progression_is_in_key_and_voice_led() -> None:
    key = T.parse_key("F minor")
    prog = C.progression(key, ("i", "VI", "III", "VII"))
    assert [c.name for c in prog] == ["Fm", "C#", "G#", "D#"]
    for a, b in zip(prog, prog[1:], strict=False):  # smooth: chords stay near each other
        assert abs(sum(a.notes) / len(a.notes) - sum(b.notes) / len(b.notes)) <= 7
    for c in prog:
        assert all(key.contains(n) for n in c.notes)


def test_melody_follows_the_key_and_chords() -> None:
    key = T.parse_key("F minor")
    prog = C.progression(key, ("i", "VI", "III", "VII"), repeats=2)
    mel = C.melody(key, prog, 8, "flowing", seed=3)
    assert len(mel) > 16 and all(key.contains(n.pitch) for n in mel)
    strong = [n for n in mel if n.start % 2 == 0]
    on_chord = sum(n.pitch % 12 in {p % 12 for p in C._chord_at(prog, n.start).notes}
                   for n in strong)
    assert on_chord >= 0.8 * len(strong)            # chord tones on strong beats
    leaps = [abs(a.pitch - b.pitch) for a, b in zip(mel, mel[1:], strict=False)]
    assert sum(x <= 4 for x in leaps) > len(leaps) / 2  # mostly steps
    assert C.melody(key, prog, 8, seed=3) == C.melody(key, prog, 8, seed=3)  # repeatable


def test_trap_and_drill_drums_are_different_grooves() -> None:
    trap = B.drums("trap", 4, seed=1, energy=0.8)
    drill = B.drums("drill", 4, seed=1)
    snares = lambda t: sorted({round(n.start % 4, 2) for n in t.notes if n.pitch == B.SNARE})  # noqa: E731
    assert 2.0 in snares(trap)                       # half-time snare on beat 3
    assert 1.5 in snares(drill) and 3.0 in snares(drill)
    hats = [n for n in trap.notes if n.pitch == B.CLOSED]
    assert len(hats) > 40 and len({n.velocity for n in hats}) > 5  # rolls, varied velocity
    with pytest.raises(ValueError):
        B.drums("polka", 4)


def test_midi_written_and_read_back(tmp_path: Path) -> None:
    key = T.parse_key("F minor")
    prog = C.progression(key, ("i", "VI", "III", "VII"))
    bass = C.bassline(prog, "808", [0, 2.5, 4, 6.5, 8, 12], seed=2)
    tracks = [C.chord_track(prog), M.Track("808", bass, 4, 38), B.drums("trap", 4, seed=2)]
    f = M.write(tmp_path / "beat.mid", tracks, 140, (4, 4), "test")
    raw = f.read_bytes()
    assert raw[:4] == b"MThd" and raw.count(b"MTrk") == 4
    back = M.read(f)
    assert back.bpm == pytest.approx(140, abs=0.01) and back.time_sig == (4, 4)
    assert [t.name for t in back.tracks] == ["Chords", "808", "Drums"]
    assert len(back.tracks[0].notes) == sum(len(c.notes) for c in prog)
    assert back.tracks[2].channel == M.DRUM_CHANNEL
    first = sorted(back.tracks[0].notes, key=lambda n: (n.start, n.pitch))[0]
    assert first.start == 0 and first.length > 3
    with pytest.raises(ValueError):
        M.read(tmp_path / "beat.mid.tmp") if (tmp_path / "beat.mid.tmp").exists() else \
            M.read(Path(__file__))


def test_project_pipeline_never_overwrites(tmp_path: Path) -> None:
    s = Studio(tmp_path)
    p = s.create("Dark Melodic Trap", "dark melodic trap beat in F minor at 140", key="F minor",
                 bpm=140)
    assert p.genre == "melodic trap" and p.key == "F minor" and s.active == "Dark_Melodic_Trap"
    for part in ("drums", "chords", "melody", "bass"):
        f, summary = s.generate(p, part)
        assert f.exists() and M.read(f).tracks and summary
    f2, _ = s.generate(p, "melody", revise="make it darker")
    assert f2.name == "melody_v2.mid" and (f2.parent / "melody_v1.mid").exists()
    assert s.load().key == "F phrygian"              # darker = phrygian, remembered
    full = s.combine(s.load())
    assert len(M.read(full).tracks) == 4
    folder = s.folder("Dark Melodic Trap")
    assert all((folder / d).is_dir() for d in ("MIDI", "Exports", "Analysis", "Backups"))
    assert list((folder / "Backups").glob("project_info_*.json"))
    assert "melodic trap" in s.status(s.load())
    with pytest.raises(MusicError):
        s.create("Dark Melodic Trap")                 # never replaced
    with pytest.raises(MusicError):
        s.generate(s.load(), "kazoo")


async def test_music_tools_make_a_beat_and_revise(tmp_path: Path) -> None:
    from jarvis.music import tools as MT
    from jarvis.tools.base import ToolBox

    class Perms:
        def tool(self, name: str) -> None:
            return None

        def register_tool(self, spec: object) -> None:
            pass

    box = ToolBox(Perms())  # type: ignore[arg-type]
    studio = MT.install(box, tmp_path)
    assert "Not done" in await box.tools["music_status"].run({})
    said = await box.tools["music_make_beat"].run(
        {"brief": "dark melodic trap beat in F minor at 140 BPM", "key": "F minor", "bpm": 140})
    assert "Beat made" in said and "F minor" in said and "full_v1.mid" in said
    said = await box.tools["music_generate"].run({"part": "drums", "revise": "make the drums "
                                                  "hit harder"})
    assert "drums_v2.mid" in said
    assert "BPM 150" in await box.tools["music_set"].run({"bpm": 150})
    assert "Not done" in await box.tools["music_set"].run({"key": "Q major"})
    assert "150 BPM" in await box.tools["music_status"].run({})
    assert "full_v2.mid" in await box.tools["music_save"].run({})
    assert studio.active and len(studio.names()) == 1


def test_brief_reading_and_the_team_with_quality_control(tmp_path: Path) -> None:
    from jarvis.music import team as TM

    b = TM.read_brief("Jarvis, make me a dark melodic trap beat in F minor at 140 BPM, 16 bars")
    assert (b.genre, b.mood, b.key, b.bpm, b.bars) == ("melodic trap", "dark", "F minor", 140, 16)
    assert TM.read_brief("chill house groove").key == ""
    s = Studio(tmp_path)
    sess = TM.produce(s, "dark melodic trap beat in F minor at 140 BPM")
    who = [st.who for st in sess.steps]
    assert who[0] == "Music Director" and who[-1] == "Quality Control"
    assert {"Music Theory", "Beat Producer", "Composer"} <= set(who)
    assert sess.steps[-1].ok, sess.steps[-1].did
    assert set(sess.project.parts) >= {"drums", "bass", "chords", "melody"}
    p = sess.project
    (s.folder(p.name) / "MIDI" / p.parts["melody"]).write_bytes(b"broken")
    assert any("can't be read back" in i for i in TM.quality_check(s, p))  # QC catches it
    assert "✓ Music Director" in TM.report(sess, "x")


def test_music_tools_only_offered_when_talking_about_music() -> None:
    from jarvis.music.tools import TOPIC

    for s in ("let's make some music", "make the drums hit harder", "master this track",
              "find me a better 808", "open ableton"):
        assert TOPIC.search(s), s
    for s in ("what's the weather", "open discord", "remind me at 5"):
        assert not TOPIC.search(s), s


async def test_chat_offers_music_tools_only_in_music_talk(services) -> None:
    from jarvis.models.ollama import ChatChunk

    seen: list[set[str]] = []

    async def fake_chat(messages, *, tools=None, **kw):
        seen.append({t["function"]["name"] for t in tools or []})
        yield ChatChunk(content="ok", done=True, done_reason="stop")

    services.models.chat = fake_chat
    cid = await services.chat.new_conversation()
    async for _ in services.chat.send(cid, "what's the weather like"):
        pass
    assert seen[-1] and not any(n.startswith("music_") for n in seen[-1])
    assert "list_apps" in seen[-1]
    async for _ in services.chat.send(cid, "let's make a dark trap beat"):
        pass
    assert "music_produce" in seen[-1] and "music_make_beat" in seen[-1]

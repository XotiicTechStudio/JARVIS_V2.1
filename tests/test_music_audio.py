"""Audio analysis with test signals whose answers are known."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile

from jarvis.music import analysis as A

SR = 44100


def wav(path: Path, x: np.ndarray) -> Path:
    wavfile.write(str(path), SR, (np.clip(x, -1, 1) * 32767).astype(np.int16))
    return path


def tone(f: float, sec: float, amp: float) -> np.ndarray:
    t = np.arange(int(SR * sec)) / SR
    return amp * np.sin(2 * np.pi * f * t)


def test_loudness_peak_and_stereo_of_a_known_tone(tmp_path: Path) -> None:
    s = tone(997, 5, 0.1)
    r = A.analyze(wav(tmp_path / "t.wav", np.stack([s, s], axis=1)))
    assert r.peak_db == pytest.approx(-20, abs=0.1)
    assert r.lufs == pytest.approx(-20, abs=0.6)       # BS.1770: 997 Hz is ~0 dB K-weighted
    assert r.correlation == pytest.approx(1, abs=1e-3) and r.width < 0.001
    assert "mono" in " ".join(r.problems) and r.clipped_runs == 0
    assert r.bands["mids"] > 90


def test_clipping_phase_and_bass_heavy_are_flagged(tmp_path: Path) -> None:
    s = tone(50, 4, 1.6)                              # clipped sub tone
    r = A.analyze(wav(tmp_path / "c.wav", np.stack([s, -s], axis=1)))  # opposite polarity
    text = " ".join(r.problems)
    assert r.clipped_runs > 10 and "clipping" in text
    assert r.correlation is not None and r.correlation < -0.9 and "phase" in text
    assert "low end heavy" in text and r.true_peak_db > -0.5


def test_tempo_of_a_click_track(tmp_path: Path) -> None:
    x = np.zeros(SR * 12)
    click = tone(1500, 0.02, 0.8) * np.hanning(int(SR * 0.02))
    for i in range(0, len(x) - len(click), int(SR * 60 / 120)):
        x[i:i + len(click)] += click
    r = A.analyze(wav(tmp_path / "k.wav", x))
    assert r.bpm == pytest.approx(120, abs=2) and r.bpm_confidence > 0.2


def test_key_of_an_a_minor_pattern(tmp_path: Path) -> None:
    freqs = {"A": 220.0, "C": 261.63, "E": 329.63, "D": 293.66, "G": 196.0, "B": 246.94,
             "F": 174.61}
    seq = ["A", "C", "E", "A", "D", "F", "A", "E", "G", "B", "E", "A", "C", "E", "A"]
    x = np.concatenate([tone(freqs[n], 0.5, 0.3) + tone(110, 0.5, 0.2) for n in seq])
    r = A.analyze(wav(tmp_path / "a.wav", x))
    assert r.key in ("A minor", "C major")            # relative keys share their notes
    assert "Key estimate" in r.text() and "estimate" in r.text()


def test_unreadable_and_unsupported_files_are_refused(tmp_path: Path) -> None:
    (tmp_path / "x.wav").write_bytes(b"not audio")
    with pytest.raises(A.AudioError):
        A.analyze(tmp_path / "x.wav")
    with pytest.raises(A.AudioError):
        A.analyze(tmp_path / "missing.wav")
    (tmp_path / "s.mp3").write_bytes(b"x")
    if A.shutil.which("ffmpeg") is None:
        with pytest.raises(A.AudioError, match="ffmpeg"):
            A.analyze(tmp_path / "s.mp3")


def make_library(root: Path) -> Path:
    lib = root / "Samples"
    (lib / "Drums" / "808s").mkdir(parents=True)
    (lib / "Melodic").mkdir()
    t = np.arange(int(SR * 0.6)) / SR
    dark = np.sin(2 * np.pi * 300 * t) * np.exp(-t * 2)
    bright = np.sin(2 * np.pi * 6000 * t) * np.exp(-t * 2)
    wav(lib / "Drums" / "808s" / "Hard 808 Slide C.wav", np.sin(2 * np.pi * 55 * t))
    wav(lib / "Drums" / "Kick Punchy 01.wav", np.sin(2 * np.pi * 60 * t) * np.exp(-t * 20))
    wav(lib / "Melodic" / "Dark Bell Fm 140bpm.wav", dark)
    wav(lib / "Melodic" / "Shiny Bell.wav", bright)
    wav(lib / "Melodic" / "Warm Analog Pad.wav", dark)
    return lib


def test_sample_index_and_search_by_description(tmp_path: Path) -> None:
    from jarvis.music import samples as S

    lib = make_library(tmp_path)
    before = sorted(p.stat().st_mtime for p in lib.rglob("*.wav"))
    L = S.Library(tmp_path / "music")
    L.add_folder(lib)
    assert "Indexed" in L.index()
    names = {s.name: s for s in L.samples}
    assert names["Hard 808 Slide C"].category == "808"
    assert names["Dark Bell Fm 140bpm"].bpm == 140 and names["Dark Bell Fm 140bpm"].key == "F minor"
    assert names["Kick Punchy 01"].category == "kick" and names["Warm Analog Pad"].category == "pad"
    top = L.search("find me a hard-hitting 808 that slides")
    assert top[0][1].name == "Hard 808 Slide C"
    bells = L.search("a dark atmospheric bell")
    assert bells[0][1].name == "Dark Bell Fm 140bpm"   # named dark and measured darker
    assert "Shiny Bell" in L.search("bright bell")[0][1].name
    assert sorted(p.stat().st_mtime for p in lib.rglob("*.wav")) == before  # read-only
    L2 = S.Library(tmp_path / "music")                # the index is saved
    assert len(L2.search("pad")) == 1


def test_daw_detection_and_osc() -> None:
    from types import SimpleNamespace

    from jarvis.music import daw as D

    apps = [SimpleNamespace(name="Ableton Live 12 Suite", path="x", version="12.1"),
            SimpleNamespace(name="Discord", path="y", version="")]
    found = D.detect(apps, ["fl64.exe"])
    assert {d.name for d in found} == {"Ableton Live", "FL Studio"}
    fl = next(d for d in found if d.name == "FL Studio")
    assert fl.running and not fl.installed
    msg = D.osc_message("/live/clip/add/notes", 1, 0, 60, 0.5, 1.0, 100, False, "x")
    assert D.osc_parse(msg) == ("/live/clip/add/notes", [1, 0, 60, 0.5, 1.0, 100, False, "x"])


def free_udp() -> int:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_ableton_control_needs_lives_answer() -> None:
    import socket
    import threading

    from jarvis.music import daw as D
    from jarvis.music.midi import Note

    send, reply = free_udp(), free_udp()
    live = {"tempo": 120.0, "tracks": 2, "notes": [], "playing": False}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", send))
    sock.settimeout(0.2)
    stop = threading.Event()

    def fake_live() -> None:     # answers the way AbletonOSC does
        while not stop.is_set():
            try:
                data, _ = sock.recvfrom(65536)
            except OSError:
                continue
            addr, args = D.osc_parse(data)
            out = None
            if addr == "/live/test":
                out = ["ok"]
            elif addr == "/live/song/set/tempo":
                live["tempo"] = args[0]
            elif addr == "/live/song/get/tempo":
                out = [live["tempo"]]
            elif addr == "/live/song/get/num_tracks":
                out = [live["tracks"]]
            elif addr == "/live/song/create_midi_track":
                live["tracks"] += 1
            elif addr == "/live/clip/add/notes":
                live["notes"] += args[2:]
            elif addr == "/live/clip/get/notes":
                out = args[:2] + live["notes"]
            elif addr == "/live/song/start_playing":
                live["playing"] = True
            elif addr == "/live/song/get/is_playing":
                out = [live["playing"]]
            if out is not None:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tx:
                    tx.sendto(D.osc_message(addr, *out), ("127.0.0.1", reply))

    th = threading.Thread(target=fake_live, daemon=True)
    th.start()
    try:
        ab = D.Ableton(send_port=send, reply_port=reply, timeout=1.0)
        assert ab.connected()
        assert "Live confirmed 140" in ab.set_tempo(140)
        notes = [Note(60 + i, i * 0.5, 0.5, 100) for i in range(8)]
        assert "8 notes (Live confirmed)" in ab.add_midi_clip("Melody", notes, 4)
        assert live["tracks"] == 3 and ab.play() == "playing"
    finally:
        stop.set()
        th.join(1)
        sock.close()
    nobody = D.Ableton(send_port=free_udp(), reply_port=free_udp(), timeout=0.3)
    assert not nobody.connected() and "didn't answer" in nobody.last_error
    with pytest.raises(ConnectionError):
        nobody.set_tempo(100)


async def test_music_tools_analyze_find_and_daw(tmp_path: Path) -> None:
    from jarvis.music import tools as MT
    from jarvis.tools.base import ToolBox

    class Perms:
        def tool(self, name: str) -> None:
            return None

        def register_tool(self, spec: object) -> None:
            pass

    box = ToolBox(Perms())  # type: ignore[arg-type]
    MT.install(box, tmp_path / "music")
    lib = make_library(tmp_path)
    said = await box.tools["music_find_sounds"].run({"add_folder": str(lib)})
    assert "Indexed 5 sounds" in said
    said = await box.tools["music_find_sounds"].run({"description": "dark bell"})
    assert "1. Dark Bell Fm 140bpm.wav" in said
    s = tone(997, 3, 0.1)
    f = wav(tmp_path / "mix.wav", np.stack([s, s], axis=1))
    said = await box.tools["music_analyze_audio"].run({"file": str(f)})
    assert "LUFS" in said and "estimate" in said
    assert "Not done" in await box.tools["music_analyze_audio"].run({"file": "nope.wav"})
    assert "DAWs on this PC" in await box.tools["music_daw"].run({"action": "status"})
    assert "Not done" in await box.tools["music_use_sound"].run({"file": str(f)})  # no project


def test_mastering_makes_a_new_file_on_target(tmp_path: Path) -> None:
    from jarvis.music import mastering as MA

    rng = np.random.default_rng(1)
    t = np.arange(SR * 8) / SR
    beat = (0.25 * np.sin(2 * np.pi * 55 * t) * (np.sin(2 * np.pi * 2 * t) > 0)
            + 0.05 * np.sin(2 * np.pi * 440 * t) + 0.02 * rng.standard_normal(t.size))
    src = wav(tmp_path / "mix.wav", np.stack([beat, beat * 0.9], axis=1))
    original = src.read_bytes()
    out, report = MA.master(src, tmp_path / "Exports", "streaming")
    assert out.exists() and out != src and src.read_bytes() == original
    after = A.analyze(out)
    assert after.lufs == pytest.approx(-14, abs=1.0)
    assert after.true_peak_db <= -0.8 and after.clipped_runs == 0
    assert "Before:" in report and "After:" in report
    out2, _ = MA.master(src, tmp_path / "Exports", "club")
    assert out2.name == "mix_master_v2.wav"             # never overwrites the first one
    tips = MA.mix_advice(A.analyze(src), "the 808 is overpowering the melody")
    assert any("sidechain" in t for t in tips)
    with pytest.raises(ValueError):
        MA.plan(A.analyze(src), "moon radio")

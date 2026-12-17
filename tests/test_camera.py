"""Webcam features that can be checked without a webcam: claps, moods, away/back, signs,
face matching maths and the welcome-back briefing."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np

from jarvis.camera import briefing
from jarvis.camera.clap import RATE, DoubleClap
from jarvis.camera.faceid import best_score
from jarvis.camera.gestures import HeldSign
from jarvis.camera.mood import MoodReader, muscles
from jarvis.camera.presence import Presence

BLOCK = 1280
rng = np.random.default_rng(7)


def _room(seconds: float, level: float = 150.0) -> np.ndarray:
    return (rng.normal(0, level, int(seconds * RATE))).astype(np.int16)


def _clap() -> np.ndarray:
    n = int(0.05 * RATE)  # 50 ms burst that dies away fast
    env = np.exp(-np.linspace(0, 8, n))
    return (rng.normal(0, 9000, n) * env).clip(-32000, 32000).astype(np.int16)


def _feed(det: DoubleClap, audio: np.ndarray) -> int:
    fired = 0
    for i in range(0, len(audio) - BLOCK + 1, BLOCK):
        fired += det.feed(audio[i:i + BLOCK])
    return fired


def test_double_clap_heard() -> None:
    d = DoubleClap()
    audio = np.concatenate([_room(1.0), _clap(), _room(0.35), _clap(), _room(1.0)])
    assert _feed(d, audio) == 1


def test_single_clap_and_slow_claps_ignored() -> None:
    d = DoubleClap()
    assert _feed(d, np.concatenate([_room(1.0), _clap(), _room(2.0)])) == 0
    assert _feed(d, np.concatenate([_clap(), _room(2.2), _clap(), _room(1.0)])) == 0


def test_speech_is_not_a_clap() -> None:
    d = DoubleClap()
    t = np.arange(int(1.2 * RATE)) / RATE
    voice = (6000 * np.sin(2 * np.pi * 180 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t)))
    audio = np.concatenate([_room(1.0), voice.astype(np.int16), _room(0.3),
                            voice.astype(np.int16), _room(1.0)])
    assert _feed(d, audio) == 0


def test_quiet_taps_are_not_claps() -> None:
    d = DoubleClap()
    tap = (_clap() // 25).astype(np.int16)
    assert _feed(d, np.concatenate([_room(1.0), tap, _room(0.3), tap, _room(1.0)])) == 0


def test_soft_headset_claps_heard() -> None:
    d = DoubleClap()
    soft = (_clap() // 4).astype(np.int16)  # ~2000 peak: a clap heard by a headset mic
    assert _feed(d, np.concatenate([_room(1.0, 30), soft, _room(0.4, 30), soft,
                                    _room(1.0, 30)])) == 1


def test_short_syllables_in_talk_arent_claps() -> None:
    d = DoubleClap()
    t = np.arange(int(0.06 * RATE)) / RATE
    syl = (5000 * np.sin(2 * np.pi * 220 * t)).astype(np.int16)  # short loud syllables
    murmur = _room(0.25, 1200)   # talking in between: never quiet
    audio = np.concatenate([_room(1.0, 30), syl, murmur, syl, murmur, syl, _room(1.0, 30)])
    assert _feed(d, audio) == 0


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def _face(**over: float) -> dict[str, float]:
    base = {n: 0.02 for n in (
        "mouthSmileLeft", "mouthSmileRight", "cheekSquintLeft", "cheekSquintRight",
        "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight",
        "eyeBlinkLeft", "eyeBlinkRight", "eyeWideLeft", "eyeWideRight", "jawOpen",
        "mouthPressLeft", "mouthPressRight", "eyeSquintLeft", "eyeSquintRight",
        "noseSneerLeft", "noseSneerRight", "mouthFrownLeft", "mouthFrownRight",
        "mouthDimpleLeft", "mouthDimpleRight", "mouthUpperUpLeft", "mouthUpperUpRight")}
    base.update(over)
    return base


def _run(reader: MoodReader, clock: Clock, face: dict[str, float], seconds: float) -> str:
    name = ""
    for _ in range(int(seconds * 5)):
        clock.t += 0.2
        name = reader.update(face).name
    return name


def test_muscles_average_sides() -> None:
    m = muscles({"mouthSmileLeft": 0.8, "mouthSmileRight": 0.4, "jawOpen": 0.1})
    assert abs(m["mouthSmile"] - 0.6) < 1e-9 and m["jawOpen"] == 0.1


def test_mood_happy_needs_cheeks_too() -> None:
    clock = Clock()
    r = MoodReader(clock)
    _run(r, clock, _face(), 5)  # learn the resting face
    smile = dict(mouthSmileLeft=0.9, mouthSmileRight=0.9, cheekSquintLeft=0.7,
                 cheekSquintRight=0.7)
    assert _run(r, clock, _face(**smile), 2) == "happy"


def test_mood_surprised_and_angry() -> None:
    clock = Clock()
    r = MoodReader(clock)
    _run(r, clock, _face(), 5)
    wow = dict(browInnerUp=0.8, browOuterUpLeft=0.8, browOuterUpRight=0.8, eyeWideLeft=0.8,
               eyeWideRight=0.8, jawOpen=0.7)
    assert _run(r, clock, _face(**wow), 2) == "surprised"
    _run(r, clock, _face(), 3)
    mad = dict(browDownLeft=0.8, browDownRight=0.8, mouthPressLeft=0.6, mouthPressRight=0.6,
               eyeSquintLeft=0.6, eyeSquintRight=0.6, noseSneerLeft=0.5, noseSneerRight=0.5)
    assert _run(r, clock, _face(**mad), 2) == "angry"


def test_mood_tired_over_time() -> None:
    clock = Clock()
    r = MoodReader(clock)
    _run(r, clock, _face(), 5)
    for _ in range(12):  # eyes drooping most of the time, for a minute
        _run(r, clock, _face(eyeBlinkLeft=0.8, eyeBlinkRight=0.8), 4)
        _run(r, clock, _face(), 1)
    m = r.current
    assert m.name == "tired", m
    assert "eyes closing" in m.detail


def test_mood_resting_face_is_neutral() -> None:
    clock = Clock()
    r = MoodReader(clock)
    # a naturally stern resting face isn't "angry" once he knows it
    stern = _face(browDownLeft=0.35, browDownRight=0.35)
    assert _run(r, clock, stern, 15) in ("neutral", "focused")


def test_presence_back_then_clap() -> None:
    clock = Clock()
    p = Presence(clock)
    assert p.seen(True) == ""
    clock.t += 50
    assert p.seen(False) == "away"
    clock.t += 300
    assert p.seen(True) == "back"
    clock.t += 5
    assert p.clap() == 1000.0  # covers the time since he was last seen
    assert p.clap() is None    # once


def test_presence_short_absence_isnt_away() -> None:
    clock = Clock()
    p = Presence(clock)
    p.seen(True)
    clock.t += 20
    assert p.seen(False) == ""
    clock.t += 30
    assert p.seen(False) == "away"
    clock.t += 30  # back after 60 s: too short for a briefing
    assert p.seen(True) == ""
    assert p.clap() is None


def test_signs_must_be_held() -> None:
    clock = Clock()
    s = HeldSign(clock)
    assert s.update("Thumb_Up", 0.9) == ""
    clock.t += 0.5
    assert s.update("Thumb_Up", 0.9) == ""
    clock.t += 0.8
    assert s.update("Thumb_Up", 0.9) == "yes"
    clock.t += 1
    assert s.update("Thumb_Up", 0.9) == ""  # once per raise
    assert s.update("None", 0.9) == ""
    assert s.update("Open_Palm", 0.5) == ""  # not sure enough


def test_face_score() -> None:
    a = rng.normal(size=128).astype(np.float32)
    looks = np.vstack([a, rng.normal(size=128)]).astype(np.float32)
    assert best_score(looks, a * 3) > 0.99
    assert best_score(np.zeros((0, 128), np.float32), a) == 0.0


def test_briefing_text(tmp_path: Path) -> None:
    db = tmp_path / "jobs.sqlite"
    con = sqlite3.connect(db)
    con.executescript(
        "create table agents(id text, config text, created real);"
        "create table agent_runs(id text, goal text, state text, ok int, report text,"
        " review text, tokens int, team text, created real, finished real);"
        "create table agent_memory(id integer primary key, ts real, agent text, kind text,"
        " text text, other text, ref text);")
    con.execute("insert into agents values ('a1', '{\"name\": \"Atlas\"}', 0)")
    con.execute("insert into agent_runs values ('r1','Make a title card','done',1,'','',0,"
                "'[]',2000,2100)")
    con.execute("insert into agent_runs values ('r0','Old job','done',1,'','',0,'[]',10,20)")
    con.execute("insert into agent_memory(ts,agent,kind,text,other,ref) values "
                "(2050,'a1','task','Finished design','','')")
    con.commit()
    con.close()
    info = briefing.agents_since(db, 1500)
    text = briefing.agents_text(info)
    assert "1 job" in text and "Make a title card" in text and "Atlas 1" in text
    assert "Old job" not in text
    nex = briefing.nexora_text({"net": 12.5, "symbols": [
        {"symbol": "MU", "trades": 3, "net": 15.0, "holding": True},
        {"symbol": "TSLA", "trades": 2, "net": -2.5}]})
    assert "up $12.50" in nex and "MU" in nex and "TSLA" in nex and "holding MU" in nex
    own = briefing.own_text([("tool:open_app", "allowed"), ("tool:open_app", "allowed")],
                            ["Reminder: stretch"])
    assert "open app 2 times" in own and "stretch" in own
    full = briefing.compose("boss", 2 * 3600 + 300, nex, text, own)
    assert full.startswith("Welcome back, boss. You were gone 2 hours 5 minutes.")
    assert briefing.agents_text(briefing.agents_since(tmp_path / "none.sqlite", 0)) == ""

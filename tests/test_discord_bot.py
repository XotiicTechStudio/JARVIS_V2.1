"""The Discord bot's ear (per-person speech) and the DAVE hook helpers, without Discord."""

from __future__ import annotations

import time

import numpy as np

from jarvis.discord_bot import dave
from jarvis.discord_bot.ear import CallEar, to_16k_mono


class Vad:
    """Speech = any block louder than 1000."""

    def prob(self, block: np.ndarray) -> float:
        return 1.0 if np.abs(block).mean() > 1000 else 0.0


def pcm(seconds: float, loud: bool) -> bytes:
    n = int(48000 * seconds)
    x = np.full((n, 2), 3000 if loud else 0, np.int16)
    return x.tobytes()


def feed(ear: CallEar, uid: int, name: str, seconds: float, loud: bool) -> None:
    chunk = pcm(0.02, loud)
    for _ in range(int(seconds / 0.02)):
        ear.feed(uid, name, chunk)


def test_resample() -> None:
    assert len(to_16k_mono(pcm(0.02, True))) == 320


def test_two_people_at_once_stay_separate() -> None:
    texts = {1: ["Jarvis, what's the time"], 2: ["Jarvis, play some music"]}
    got: list[tuple[int, str, str]] = []
    called: list[str] = []

    ear = CallEar(lambda a: "", lambda u, n, t: got.append((u, n, t)),
                  lambda u, n: called.append(n), vad_factory=Vad)
    # both talk over each other; each one's audio arrives separately
    for _ in range(50):
        feed(ear, 1, "Sam", 0.02, True)
        feed(ear, 2, "Kai", 0.02, True)
    jobs = []
    for uid in (1, 2):
        sp = ear.people[uid]
        ear._cut(uid, sp, time.monotonic())
        jobs.append(ear._jobs.get_nowait())
    for uid, seq, audio, end in jobs:
        ear.transcribe = lambda a, uid=uid: texts[uid].pop(0)
        ear.heard_piece(uid, seq, audio, end)
    ear.flush(force=True)
    assert sorted(got) == [(1, "Sam", "what's the time"), (2, "Kai", "play some music")]
    assert sorted(called) == ["Kai", "Sam"]


def test_pause_inside_a_sentence_and_bare_name() -> None:
    got: list[str] = []
    said = iter(["Jarvis, can you", "look up the weather"])
    ear = CallEar(lambda a: next(said), lambda u, n, t: got.append(t), vad_factory=Vad)
    feed(ear, 1, "Sam", 0.1, False)  # Sam is in the call, quiet now
    piece = np.full(16000, 3000, np.int16)
    now = time.monotonic()
    ear.heard_piece(1, 1, piece, now)
    ear.heard_piece(1, 2, piece, now + 1.4)
    ear.flush()
    assert got == []  # waits for the end of the sentence
    ear.people[1].pending_at -= 5
    ear.people[1].pending_end -= 5
    ear.flush()
    assert got == ["can you look up the weather"]


def test_rtp_padding() -> None:
    assert dave.strip_rtp_padding(b"abc\x00\x02") == b"abc"
    assert dave.strip_rtp_padding(b"abc\x09") == b"abc\x09"


def test_dave_decrypt_paths() -> None:
    class Session:
        ready = True

        def decrypt(self, uid: int, media: object, data: bytes) -> bytes:
            if uid == 9:
                raise RuntimeError("bad frame")
            return b"opus:" + data

    class Conn:
        dave_session = Session()
        dave_protocol_version = 1

    class Vc:
        _connection = Conn()

        def _get_id_from_ssrc(self, ssrc: int) -> int | None:
            return {1: 5, 2: 9}.get(ssrc)

    vc = Vc()
    assert dave.dave_decrypt(vc, 1, b"x", "audio") == b"opus:x"
    assert dave.dave_decrypt(vc, 2, b"x", "audio") == dave.OPUS_SILENCE  # can't decrypt
    assert dave.dave_decrypt(vc, 3, b"x", "audio") == dave.OPUS_SILENCE  # unknown speaker
    Conn.dave_protocol_version = 0
    assert dave.dave_decrypt(vc, 1, b"x", "audio") == b"x"  # not an encrypted call


def test_ear_clear_forgets_everything() -> None:
    ear = CallEar(lambda a: "", lambda u, n, t: None, vad_factory=Vad)
    feed(ear, 1, "Sam", 0.5, True)
    ear.heard.append(("Sam", "hello"))
    ear.people[1].pending = "something"
    ear.clear()
    assert not ear.people and not ear.heard and ear._jobs.empty()


def test_text_helpers() -> None:
    from jarvis.discord_bot.text import Cooldown, clean_prompt, split_message

    assert clean_prompt("<@123> what's  the time <@!456> in <#9>", 123) == (
        "what's the time @someone in #channel")
    long = ("word " * 300 + "\n\n") * 3
    parts = split_message(long)
    assert all(len(p) <= 2000 for p in parts) and len(parts) >= 2
    code = "```py\n" + "x = 1\n" * 500 + "```"
    assert all(p.count("```") % 2 == 0 for p in split_message(code))
    cd = Cooldown(4)
    assert cd.ready(1, 0) and not cd.ready(1, 2) and cd.ready(1, 5) and cd.ready(2, 2)


def test_friend_chat_rules() -> None:
    from jarvis.discord_bot.text import FRIEND_NUDGES, FRIEND_TURNS, FriendChat

    f = FriendChat(friend_id=42, friend_name="Friday")
    assert not f.active
    f.start(7)
    assert f.active and f.wait_s(10) == 0
    f.took_turn(100)
    assert f.wait_s(102) == 3.0
    # they went quiet: keep it going after 40 s, but not while they're typing
    assert not f.should_nudge(120) and f.should_nudge(141)
    f.saw_typing(140)
    assert f.typing(145) and not f.should_nudge(145)
    f.heard(150)  # they answered: no nudge, counter reset
    assert not f.should_nudge(300) and f.nudges == 0
    f.took_turn(160)
    f.nudges = FRIEND_NUDGES
    assert not f.should_nudge(400)  # gave up after 3 nudges in a row
    f.turns = FRIEND_TURNS
    assert not f.active  # turn limit
    f.start(7)
    assert f.active and f.turns == 0


def test_presence_and_panel_embed() -> None:
    from jarvis.discord_bot.bot import JarvisBot, presence_text
    from jarvis.discord_bot.panel import build_embed, load_bar, scan_bar

    s = {"online": True, "mode": "normal", "main": "qwen3:8b", "fun": "uncensored:8b",
         "coder": "coder:7b", "vision": "eyes:4b", "voice": "en_GB-alan-medium",
         "version": "0.3.0", "name": "J.A.R.V.I.S.",
         "loaded": [{"name": "qwen3:8b", "gb": 5.1, "gpu": True}], "installed": ["qwen3:8b"]}
    assert presence_text(s) == "Running qwen3:8b"
    assert presence_text({**s, "mode": "naughty"}) == "Running uncensored:8b · naughty"
    assert presence_text({**s, "online": False}) == "Brain offline"
    assert len(scan_bar(3)) == 12 and load_bar(0.5).count("▰") == 6
    bot = JarvisBot("t", 1, lambda a: "", None, None, lambda n, d: None)  # type: ignore[arg-type]
    e = build_embed(s, bot, busy="loading", progress=0.5)
    fields = {f.name: f.value for f in e.fields}
    assert fields["Main brain"] == "`qwen3:8b`" and "5.1 GB" in fields["Loaded in memory"]
    assert "not set" in fields["AI friend"] and "Working" in fields


def test_his_own_voice_heard_back_is_never_a_request() -> None:
    got: list[str] = []
    said = iter(["The capital of France is Paris, a lovely city.",
                 "Jarvis, what's the capital of Spain?"])
    ear = CallEar(lambda a: next(said), lambda u, n, t: got.append(t), vad_factory=Vad)
    feed(ear, 1, "Kai", 0.1, False)
    ear.said("The capital of France is Paris, a lovely city for a weekend.")
    piece = np.full(16000, 3000, np.int16)
    now = time.monotonic()
    ear.people[1].follow_until = now + 10  # right after his answer: follow-ups allowed
    ear.heard_piece(1, 1, piece, now)  # his answer coming back through Kai's speakers
    assert ear.echoes == 1 and ear.people[1].pending is None
    ear.heard_piece(1, 2, piece, now + 3)  # a real new question still works
    ear.people[1].pending_at -= 5
    ear.people[1].pending_end -= 5
    ear.flush()
    assert got == ["what's the capital of Spain"]

"""Voice: text cleanup, greeting, end-of-speech detection, asset downloads, prefs validation.
No microphone or speaker is used."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import httpx
import numpy as np
import pytest

from jarvis.voice import assets
from jarvis.voice.listener import MAX_COMMAND_S, RATE, CommandRecorder
from jarvis.voice.service import VoiceService, greeting
from jarvis.voice.tts import MAX_CHARS, speakable


def test_speakable_strips_markdown_links_code_and_emoji() -> None:
    t = speakable("**Hello** sir 😀 see https://x.com/a ```print(1)``` # Done")
    assert "*" not in t and "#" not in t and "😀" not in t and "print" not in t
    assert "link on screen" in t and "code is on screen" in t and t.startswith("Hello sir")


def test_speakable_shortens_long_text() -> None:
    t = speakable("This is a sentence. " * 100)
    assert len(t) < MAX_CHARS + 60 and t.endswith("The rest is on screen, sir.")


def test_greeting_time_of_day_and_ai_state() -> None:
    assert greeting(dt.datetime(2026, 1, 1, 8), True).startswith("Good morning, sir.")
    assert "afternoon" in greeting(dt.datetime(2026, 1, 1, 14), True)
    assert "offline" in greeting(dt.datetime(2026, 1, 1, 21), False)


def _block(level: float) -> np.ndarray:
    return np.full(1280, level, np.int16)


def test_recorder_ends_after_speech_then_silence() -> None:
    r = CommandRecorder(noise_floor=100)
    for _ in range(10):
        assert not r.add(_block(3000))
    done = [r.add(_block(10)) for _ in range(20)]
    assert any(done) and r.heard_speech
    assert r.audio().dtype == np.float32 and len(r.audio()) > RATE // 2


def test_recorder_gives_up_without_speech_and_caps_length() -> None:
    quiet = CommandRecorder(noise_floor=100)
    assert any(quiet.add(_block(10)) for _ in range(70)) and not quiet.heard_speech
    loud = CommandRecorder(noise_floor=100)
    steps = 0
    while not loud.add(_block(3000)):
        steps += 1
    assert steps * 1280 / RATE <= MAX_COMMAND_S + 0.1


def _client(body: bytes) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=body)))


def test_assets_download_checks_size_and_cleans_up(tmp_path: Path) -> None:
    small = assets.Asset("x", "https://example.test/x", "tts/x.bin", 10, "tts")
    good = _client(b"a" * 20)
    hashes = assets.download(tmp_path, [small], client=good)
    assert (tmp_path / "voice/tts/x.bin").stat().st_size == 20 and len(hashes["x"]) == 64
    tiny = assets.Asset("y", "https://example.test/y", "tts/y.bin", 10, "tts")
    bad = _client(b"<html>")
    with pytest.raises(ValueError):
        assets.download(tmp_path, [tiny], client=bad)
    assert not list((tmp_path / "voice/tts").glob("y.bin*"))


def test_assets_missing_lists_all_when_empty(tmp_path: Path) -> None:
    assert len(assets.missing(tmp_path)) == len(assets.ASSETS)
    assert not assets.ready(tmp_path, "wake")


async def _reply(text: str) -> str:
    return "ok"


def test_voice_prefs_validated_and_clamped(tmp_path: Path) -> None:
    v = VoiceService(tmp_path, lambda n, d: None, _reply)
    p = v.update({"voice_volume": 500, "voice_speed": 10, "speak_chat": True})
    assert (p.voice_volume, p.voice_speed, p.speak_chat) == (100, 70, True)
    for bad in ({"voice_enabled": "yes"}, {"voice_volume": "loud"}, {"voice_speed": True}):
        with pytest.raises(ValueError):
            v.update(bad)
    st = v.status()
    assert st["files"] == {"tts": False, "wake": False, "stt": False} and st["state"] == "off"


def test_split_wake_finds_name_anywhere() -> None:
    from jarvis.voice.listener import split_wake
    assert split_wake("Jarvis.") == (True, "")
    assert split_wake("Hey Jarvis, what time is it?") == (True, "what time is it")
    assert split_wake("Open Chrome, Jarvis.") == (True, "Open Chrome")
    assert split_wake("What's the weather?")[0] is False


def test_close_mishearings_of_the_name_count_only_when_the_detector_was_sure() -> None:
    from jarvis.voice.listener import near_name
    assert near_name("Garvis, open YouTube.") == (True, "open YouTube")
    assert near_name("open chrome jarviss") == (True, "open chrome")
    for no in ("Charvis is here", "Travis said hi", "service please", "what's the weather"):
        assert near_name(no)[0] is False, no
    # half-heard by the detector: only a name said first counts
    assert near_name("hey Garvis, open YouTube", first_only=True) == (True, "hey , open YouTube")
    assert near_name("open chrome jarviss", first_only=True)[0] is False


VOICE = Path("data/voice")
needs_models = pytest.mark.skipif(not (VOICE / "stt/base.en/model.bin").is_file()
                                  or not (VOICE / "tts/en_GB-alan-medium.onnx").is_file(),
                                  reason="voice files not downloaded")


@needs_models
@pytest.mark.parametrize(("said", "expect"), [
    ("Jarvis, open Chrome.", "open chrome"),
    ("Hey Jarvis. What time is it?", "what time is it"),
    ("Jarvis.", ""),
    ("The weather is nice today, Travis.", None),
    ("Jarvis turn the volume up", "turn the volume up"),
])
def test_listener_end_to_end_with_fake_microphone(monkeypatch: pytest.MonkeyPatch,
                                                  said: str, expect: str | None) -> None:
    import sounddevice as sd

    from jarvis.voice.listener import BLOCK, Listener
    from jarvis.voice.tts import Speaker

    sp = Speaker(VOICE)
    sp.variation = False
    a, r = sp.synth(said)
    x = np.interp(np.arange(0, len(a), r / RATE), np.arange(len(a)), a)
    pcm = (np.concatenate([np.zeros(RATE), x, np.zeros(RATE * 3)]) * 32767).astype(np.int16)
    heard: list[str] = []
    li: Listener

    class FakeMic:
        pos = 0

        def __init__(self, **_: object) -> None: ...
        def __enter__(self) -> FakeMic:
            return self

        def __exit__(self, *_: object) -> None: ...
        def read(self, n: int) -> tuple[np.ndarray, bool]:
            if self.pos + n > len(pcm):
                li._stop.set()
                return np.zeros((n, 1), np.int16), False
            block = pcm[self.pos:self.pos + n].reshape(-1, 1)
            self.pos += n
            return block, False

    monkeypatch.setattr(sd, "InputStream", FakeMic)
    li = Listener(VOICE, lambda s: None, heard.append)
    li._run()
    assert BLOCK == 1280
    if expect is None:
        assert heard == []
    else:
        assert len(heard) == 1 and heard[0].lower().strip(" .?!,") == expect


def test_pop_sentences_streams_whole_sentences_and_waits_for_code() -> None:
    from jarvis.voice.service import pop_sentences
    done, rest = pop_sentences("Certainly, sir. The answer is four. And the")
    assert done == ["Certainly, sir.", "The answer is four."] and rest == "And the"
    done, rest = pop_sentences("Here: ```print(1). x``` ok. ")
    assert done == ["Here: ```print(1). x``` ok."]
    done, rest = pop_sentences("Look ```code. still open")
    assert done == [] and rest.startswith("Look")


async def test_say_stream_speaks_sentences_in_order(tmp_path: Path) -> None:
    played: list[str] = []
    v = VoiceService(tmp_path, lambda n, d: None, _reply)

    class FakeSpeaker:
        available = True
        stopped = False

        def reset(self) -> None: ...
        def synth(self, t: str) -> tuple[str, int]:
            return t, 1

        def play(self, audio: str, rate: int) -> bool:
            played.append(audio)
            return True

    v.speaker = FakeSpeaker()  # type: ignore[assignment]

    async def chunks():  # type: ignore[no-untyped-def]
        for c in ["Good eve", "ning, sir. All sys", "tems are **fine**.", " Shall I"]:
            yield c

    full = await v.say_stream(chunks())
    assert full == "Good evening, sir. All systems are **fine**. Shall I"
    assert played == ["Good evening, sir.", "All systems are fine .", "Shall I"] or \
        played[0] == "Good evening, sir." and len(played) == 3


def test_saving_prefs_keeps_desktop_keys(tmp_path) -> None:
    import json

    from jarvis.ui import uiprefs
    path = tmp_path / "ui.json"
    path.write_text(json.dumps({"mod_chat_x": 120, "modules_open": ["chat"], "voice_volume": 10}))
    p = uiprefs.load(path)
    p.voice_volume = 55
    uiprefs.save(path, p)
    raw = json.loads(path.read_text())
    assert raw["mod_chat_x"] == 120 and raw["modules_open"] == ["chat"]
    assert raw["voice_volume"] == 55


@needs_models
@pytest.mark.parametrize("barge", [True, False])
def test_saying_jarvis_interrupts_him(monkeypatch: pytest.MonkeyPatch, barge: bool) -> None:
    import sounddevice as sd

    from jarvis.voice.listener import Listener
    from jarvis.voice.tts import Speaker

    sp = Speaker(VOICE)
    sp.variation = False

    def pcm_of(text: str) -> np.ndarray:
        a, r = sp.synth(text)
        return np.interp(np.arange(0, len(a), r / RATE), np.arange(len(a)), a)

    pcm = (np.concatenate([np.zeros(RATE // 2), pcm_of("Jarvis."), np.zeros(RATE // 2),
                           pcm_of("What time is it?"), np.zeros(RATE * 3)]) * 32767
           ).astype(np.int16)
    heard: list[str] = []
    stops: list[int] = []
    li: Listener

    class FakeMic:
        pos = 0

        def __init__(self, **_: object) -> None: ...
        def __enter__(self) -> FakeMic:
            return self

        def __exit__(self, *_: object) -> None: ...
        def read(self, n: int) -> tuple[np.ndarray, bool]:
            if self.pos + n > len(pcm):
                li._stop.set()
                return np.zeros((n, 1), np.int16), False
            block = pcm[self.pos:self.pos + n].reshape(-1, 1)
            self.pos += n
            return block, False

    def interrupted() -> None:
        stops.append(1)
        li.muted.clear()  # the voice service does this once playback has stopped

    monkeypatch.setattr(sd, "InputStream", FakeMic)
    li = Listener(VOICE, lambda s: None, heard.append, interrupted)
    li.muted.set()  # JARVIS is talking
    if barge:
        li.barge.set()
    li._run()
    if barge:
        assert stops == [1] and [h.lower().strip(" .?!,") for h in heard] == ["what time is it"]
    else:
        assert stops == [] and heard == []


@needs_models
def test_pc_audio_is_a_separate_ear(monkeypatch: pytest.MonkeyPatch) -> None:
    """A friend in a Discord call says "Jarvis, open notepad": it arrives on the PC ear,
    never as if the user said it."""
    import sounddevice as sd

    from jarvis.voice import listener as L
    from jarvis.voice.tts import Speaker

    sp = Speaker(VOICE)
    sp.variation = False
    a, r = sp.synth("Jarvis, open notepad.")
    x = np.interp(np.arange(0, len(a), r / RATE), np.arange(len(a)), a)
    pc_pcm = (np.concatenate([np.zeros(RATE // 2), x, np.zeros(RATE * 3)]) * 32767
              ).astype(np.int16)
    blocks = [pc_pcm[i:i + L.BLOCK] for i in range(0, len(pc_pcm) - L.BLOCK, L.BLOCK)]
    total = len(blocks) + 5
    li: L.Listener

    class FakeMic:
        n = 0

        def __init__(self, **_: object) -> None: ...
        def __enter__(self) -> FakeMic:
            return self

        def __exit__(self, *_: object) -> None: ...
        def read(self, n: int) -> tuple[np.ndarray, bool]:
            self.n += 1
            if self.n > total:
                li._stop.set()
            return np.zeros((n, 1), np.int16), False

    class FakePc:
        error = None

        def __init__(self) -> None:
            self.left = list(blocks)

        def start(self) -> None: ...
        def stop(self) -> None: ...
        def drain(self) -> list[np.ndarray]:
            return [self.left.pop(0)] if self.left else []

    monkeypatch.setattr(sd, "InputStream", FakeMic)
    monkeypatch.setattr(L, "PcAudio", FakePc)
    mine: list[str] = []
    theirs: list[str] = []
    li = L.Listener(VOICE, lambda s: None, mine.append, None, theirs.append)
    li.hear_pc.set()
    li._run()
    assert mine == [] and [t.lower().strip(" .?!,").replace(" ", "") for t in theirs] == [
        "opennotepad"]  # Whisper sometimes drops the space


def _game_noise(seconds: float) -> np.ndarray:
    t = np.arange(int(RATE * seconds)) / RATE
    music = 0.25 * (np.sin(2 * np.pi * 220 * t) + np.sin(2 * np.pi * 277 * t)) / 2
    rng = np.random.default_rng(7)
    shots = np.zeros_like(t)
    for k in range(0, len(t) - 800, 4000):
        shots[k:k + 800] = rng.normal(0, 0.5, 800) * np.exp(-np.arange(800) / 150)
    return music + shots


@needs_models
@pytest.mark.parametrize("with_words", [True, False])
def test_pc_ear_hears_words_over_game_noise(monkeypatch: pytest.MonkeyPatch,
                                            with_words: bool) -> None:
    import sounddevice as sd

    from jarvis.voice import listener as L
    from jarvis.voice.tts import Speaker

    noise = _game_noise(7)
    if with_words:
        sp = Speaker(VOICE)
        sp.variation = False
        a, r = sp.synth("Jarvis, what's the time?")
        x = np.interp(np.arange(0, len(a), r / RATE), np.arange(len(a)), a)
        noise[RATE:RATE + len(x)] = noise[RATE:RATE + len(x)] * 0.4 + x
    pcm = (np.clip(noise, -1, 1) * 32767).astype(np.int16)
    blocks = [pcm[i:i + L.BLOCK] for i in range(0, len(pcm) - L.BLOCK, L.BLOCK)]
    li: L.Listener
    levels: list[float] = []

    class FakeMic:
        n = 0

        def __init__(self, **_: object) -> None: ...
        def __enter__(self) -> FakeMic:
            return self

        def __exit__(self, *_: object) -> None: ...
        def read(self, n: int) -> tuple[np.ndarray, bool]:
            self.n += 1
            if self.n > len(blocks) + 5:
                li._stop.set()
            return np.zeros((n, 1), np.int16), False

    class FakePc:
        error = None
        device = "Headphones"

        def __init__(self) -> None:
            self.left = list(blocks)

        def start(self) -> None: ...
        def stop(self) -> None: ...
        def drain(self) -> list[np.ndarray]:
            return [self.left.pop(0)] if self.left else []

    monkeypatch.setattr(sd, "InputStream", FakeMic)
    monkeypatch.setattr(L, "PcAudio", FakePc)
    theirs: list[str] = []
    li = L.Listener(VOICE, lambda s: None, lambda t: None, None, theirs.append,
                    lambda on, lvl, dev: levels.append(lvl))
    li.hear_pc.set()
    li._run()
    if with_words:
        assert [t.lower().strip(" .?!,") for t in theirs] == ["what's the time"]
        assert max(levels) > 0
    else:
        assert theirs == [] and max(levels) == 0   # game noise alone: no words, no level


async def test_anyone_in_the_call_can_cut_him_off(tmp_path) -> None:
    """A new "Jarvis ..." from the call stops the answer in progress (even while he is still
    thinking) and he answers the new one."""
    import asyncio

    from jarvis.voice.service import VoiceService

    started: list[str] = []
    finished: list[str] = []

    async def cmd(text: str, guest: str = ""):
        started.append(text)
        await asyncio.sleep(0.5 if text == "first" else 0)
        finished.append(text)
        yield ""

    v = VoiceService(tmp_path, lambda n, d: None, cmd)
    first = asyncio.create_task(v._handle("first", from_pc=True))
    await asyncio.sleep(0.1)
    await v._handle("second", from_pc=True)
    await first
    assert started == ["first", "second"] and finished == ["second"]


async def test_too_many_people_talking(tmp_path) -> None:
    from jarvis.voice.service import CROWD_COUNT, VoiceService

    events: list[tuple[str, object]] = []
    said: list[str] = []

    async def cmd(text: str, guest: str = ""):
        yield ""

    v = VoiceService(tmp_path, lambda n, d: events.append((n, d)), cmd)

    async def say(text: str, force: bool = False) -> bool:
        said.append(text)
        return True

    v.say = say  # type: ignore[method-assign]
    for i in range(CROWD_COUNT):
        v._busy = True
        await v._handle(f"request {i}", from_pc=True)
    assert any("one at a time" in t.lower() for t in said)
    assert ("voice.heard", {"text": f"request {CROWD_COUNT - 1}", "source": "pc",
                            "skipped": True}) in events


@needs_models
def test_the_call_can_interrupt_him(monkeypatch: pytest.MonkeyPatch) -> None:
    import sounddevice as sd

    from jarvis.voice import listener as L
    from jarvis.voice.tts import Speaker

    sp = Speaker(VOICE)
    sp.variation = False

    def pcm_of(text: str) -> np.ndarray:
        a, r = sp.synth(text)
        return np.interp(np.arange(0, len(a), r / RATE), np.arange(len(a)), a)

    pcm = (np.concatenate([np.zeros(RATE // 2), pcm_of("Jarvis."), np.zeros(RATE // 2),
                           pcm_of("What time is it?"), np.zeros(RATE * 3)]) * 32767
           ).astype(np.int16)
    blocks = [pcm[i:i + L.BLOCK] for i in range(0, len(pcm) - L.BLOCK, L.BLOCK)]
    theirs: list[str] = []
    mine: list[str] = []
    stops: list[int] = []
    li: L.Listener

    class FakeMic:
        n = 0

        def __init__(self, **_: object) -> None: ...
        def __enter__(self) -> FakeMic:
            return self

        def __exit__(self, *_: object) -> None: ...
        def read(self, n: int) -> tuple[np.ndarray, bool]:
            self.n += 1
            if self.n > len(blocks) + 5:
                li._stop.set()
            return np.zeros((n, 1), np.int16), False

    class FakePc:
        error = None
        device = "Headphones"

        def __init__(self) -> None:
            self.left = list(blocks)

        def start(self) -> None: ...
        def stop(self) -> None: ...
        def drain(self) -> list[np.ndarray]:
            return [self.left.pop(0)] if self.left else []

    def interrupted() -> None:
        stops.append(1)
        li.muted.clear()

    monkeypatch.setattr(sd, "InputStream", FakeMic)
    monkeypatch.setattr(L, "PcAudio", FakePc)
    li = L.Listener(VOICE, lambda s: None, mine.append, interrupted, theirs.append)
    li.hear_pc.set()
    li.muted.set()
    li.barge.set()
    li._run()
    assert stops == [1] and mine == []
    assert [t.lower().strip(" .?!,") for t in theirs] == ["what time is it"]


@needs_models
def test_friend_is_heard_over_his_own_voice() -> None:
    """While JARVIS talks, a friend says "Jarvis, what time is it?" under his (louder) voice.
    His own voice is subtracted from the call audio, so the friend still gets through."""
    import time

    from jarvis.voice import listener as L
    from jarvis.voice.tts import Speaker

    sp = Speaker(VOICE)
    sp.variation = False

    def rs(a: np.ndarray, r_from: float, r_to: float) -> np.ndarray:
        return np.interp(np.arange(0, len(a), r_from / r_to), np.arange(len(a)), a)

    a, r = sp.synth("Jarvis, what time is it?")
    friend = rs(a, r * 1.12, RATE)
    a, r = sp.synth("The weather today is mostly sunny with a light breeze from the west and "
                    "temperatures around twenty degrees.")
    real = np.concatenate([np.zeros(1234), rs(rs(a, r, 48000), 48000, RATE) * 0.8])
    mix = np.zeros(len(real) + RATE * 3)
    mix[:len(real)] += real
    mix[RATE:RATE + len(friend)] += friend * 0.6
    pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
    only_friend = np.zeros(len(mix))
    only_friend[RATE:RATE + len(friend)] += friend * 0.6
    after_stop = (np.clip(only_friend, -1, 1) * 32767).astype(np.int16)  # he went quiet
    got: list[object] = []
    li = L.Listener(VOICE, lambda s: None, lambda t: None,
                    lambda: (got.append("stop"), li.muted.clear()), lambda t: got.append(t))
    ch = L._Channel("pc", li._wake_model())
    ch.speech = L.SpeechDetector()
    li.muted.set()
    li.barge.set()
    start = time.monotonic()
    li.echo.add(a, r, at=start)
    clock = [start]
    real_mono = time.monotonic
    time.monotonic = lambda: clock[0]  # type: ignore[assignment]
    try:
        for i in range(0, len(pcm) - L.BLOCK, L.BLOCK):
            clock[0] = start + (i + L.BLOCK) / RATE
            li._step(ch, (after_stop if got else pcm)[i:i + L.BLOCK])
        li._pc_flush(force=True)
    finally:
        time.monotonic = real_mono  # type: ignore[assignment]
    assert got and got[0] == "stop"
    assert [str(t).lower().strip(" .?!,") for t in got[1:]] == ["what time is it"]


@needs_models
def test_call_leaking_into_the_mic_is_not_the_user() -> None:
    """Headphones leak call audio into a headset mic. If the words the mic heard were just
    playing in the call, it was a friend, not the user: no user powers."""
    import time

    from jarvis.voice import listener as L
    from jarvis.voice.tts import Speaker

    sp = Speaker(VOICE)
    sp.variation = False
    a, r = sp.synth("Jarvis, open notepad and type hello.")
    x = np.interp(np.arange(0, len(a), r / RATE), np.arange(len(a)), a)
    pcm = (x * 32767).astype(np.int16)
    li = L.Listener(VOICE, lambda s: None, lambda t: None)
    now = time.monotonic()
    n = len(pcm) // L.BLOCK
    for i in range(n):
        li._recent_pc.append((now - (n - i) * L.BLOCK / RATE, pcm[i * L.BLOCK:(i + 1) * L.BLOCK]))
    seconds = len(pcm) / RATE
    assert li._leaked_from_call("Jarvis, open notepad and type hello.", seconds)
    assert not li._leaked_from_call("Jarvis, what's the weather tomorrow?", seconds)


def test_call_sentence_with_a_pause_is_one_request() -> None:
    """ "Jarvis, can you ... look up the weather" with a pause inside is ONE request, sent
    when they stop talking; a question right after a bare "Jarvis" joins it."""
    import time

    from jarvis.voice import listener as L

    got: list[str] = []
    li = L.Listener(VOICE, lambda s: None, lambda t: None, None, got.append)
    said = iter(["Jarvis, can you", "look up the weather", "Jarvis.", "what time is it"])
    li.transcribe = lambda a, careful=False: next(said)  # type: ignore[method-assign]
    piece = np.full(RATE, 3000, np.int16)
    now = time.monotonic()
    li._pc_heard(1, piece, now, False)
    li._pc_heard(2, piece, now + 1.3, False)  # 0.3 s after the first piece ended
    assert got == []
    li._pc_flush()
    assert got == []  # still within the sentence-end wait
    li._pc_pending_at -= 5
    li._pc_flush()
    assert got == ["can you look up the weather"]
    li._pc_heard(3, piece, now + 10, False)
    li._pc_pending_at -= 1
    li._pc_flush()
    assert got == ["can you look up the weather"]  # bare "Jarvis": a moment for the question
    li._pc_heard(4, piece, now + 11.5, False)
    li._pc_flush(force=True)
    assert got[-1] == "what time is it"


def test_bare_jarvis_from_the_call_gets_a_yes() -> None:
    """ "Jarvis" then quiet: he's handed "" (says "Yes?" and opens the follow-up window)."""
    import time

    from jarvis.voice import listener as L

    got: list[str] = []
    li = L.Listener(VOICE, lambda s: None, lambda t: None, None, got.append)
    li.transcribe = lambda a, careful=False: "Jarvis."  # type: ignore[method-assign]
    li._pc_heard(1, np.full(RATE, 3000, np.int16), time.monotonic(), False)
    li._pc_flush()
    assert got == []
    li._pc_pending_at -= L.BARE_NAME_S + 0.1
    li._pc_flush()
    assert got == [""]


def test_laughter_is_not_a_follow_up() -> None:
    from jarvis.voice.listener import worth_answering

    assert not worth_answering("Hahahaha")
    assert not worth_answering("haha lol")
    assert not worth_answering("house.")
    assert worth_answering("and tomorrow?")


def test_second_person_saying_jarvis_starts_a_new_request() -> None:
    import time

    from jarvis.voice import listener as L

    got: list[str] = []
    li = L.Listener(VOICE, lambda s: None, lambda t: None, None, got.append)
    said = iter(["Jarvis, what's the time", "Jarvis, play some music"])
    li.transcribe = lambda a, careful=False: next(said)  # type: ignore[method-assign]
    piece = np.full(RATE, 3000, np.int16)
    now = time.monotonic()
    li._pc_heard(1, piece, now, False)
    li._pc_heard(2, piece, now + 1.2, False)
    li._pc_flush(force=True)
    assert got == ["what's the time", "play some music"]


def test_envelope_follows_loudness():
    import numpy as np

    from jarvis.voice.tts import envelope

    rate = 1000
    quiet = np.zeros(100, dtype=np.float32)
    loud = np.full(100, 0.3, dtype=np.float32)
    env = envelope(np.concatenate([quiet, loud]), rate, step=0.05)
    assert len(env) == 4
    assert env[0] == 0 and env[1] == 0 and env[2] > 0.9
    assert envelope(np.zeros(0, dtype=np.float32), rate) == []


async def test_pc_ear_answers_when_discord_bot_is_deaf(monkeypatch, tmp_path):
    import asyncio

    from jarvis.voice import service as svc

    monkeypatch.setattr(svc, "BOT_GRACE_S", 0.01)
    handled: list[str] = []

    class Fake:
        bot_in_call = True
        bot_hears = staticmethod(lambda: False)
        _bot_covers = svc.VoiceService._bot_covers
        feed: list[dict] = []

        def emit(self, name, data):
            self.feed.append(data)

        async def _handle(self, text, from_pc=False, urgent=False):
            handled.append(text)

    f = Fake()
    await svc.VoiceService._unless_bot_hears(f, "jarvis hi", True)  # type: ignore[arg-type]
    assert handled == ["jarvis hi"]
    assert f.feed[0]["step"] == "in" and f.feed[0]["text"] == "jarvis hi"  # on the Discord page
    f.bot_hears = staticmethod(lambda: True)  # type: ignore[assignment]
    await svc.VoiceService._unless_bot_hears(f, "jarvis again", True)  # type: ignore[arg-type]
    assert handled == ["jarvis hi"]  # the bot hears the call itself: no double answer
    await asyncio.sleep(0)


def test_playback_never_clips_and_mac_gets_its_own_rate(monkeypatch):
    import numpy as np

    from jarvis.voice import tts

    loud = np.sin(np.linspace(0, 200, 22050)).astype(np.float32) * 1.6
    monkeypatch.setattr(tts.sys, "platform", "win32")
    out, rate = tts.fit_output(loud, 22050, 48000)
    assert np.max(np.abs(out)) <= 0.97 + 1e-6
    monkeypatch.setattr(tts.sys, "platform", "darwin")
    out, rate = tts.fit_output(loud, 22050, 48000)
    assert rate == 48000 and abs(len(out) - 48000) <= 2
    assert np.max(np.abs(out)) <= 0.97 + 1e-6  # also after resampling (it overshoots)
    monkeypatch.setattr(tts.sys, "platform", "win32")
    assert tts.fit_output(loud, 22050, 48000)[1] == 22050  # Windows as before


def test_a_sure_wake_with_a_misheard_name_is_answered_and_a_miss_is_logged(caplog) -> None:
    import logging

    import numpy as np

    from jarvis.voice import listener as L

    heard: list[str] = []
    li = L.Listener(VOICE, lambda s: None, heard.append)
    rec = L.CommandRecorder(noise_floor=100)
    rec.add(np.full(1280, 3000, np.int16))
    li.transcribe = lambda audio, careful=False: "Garvis, open YouTube."  # type: ignore
    li._finish(rec, sure=True, follow=False)
    assert heard == ["open YouTube"]

    li.transcribe = lambda audio, careful=False: "Garvis, open YouTube."  # type: ignore
    li._finish(rec, sure=False, follow=False)   # half-heard, but the name came first: counts
    assert heard == ["open YouTube", "open YouTube"]

    li.transcribe = lambda audio, careful=False: "open YouTube garvis"  # type: ignore
    li._finish(rec, sure=False, follow=False)   # half-heard and not first: doesn't count
    assert len(heard) == 2

    li.transcribe = lambda audio, careful=False: "open the door"  # type: ignore
    with caplog.at_level(logging.INFO, logger="jarvis.voice.listener"):
        li._finish(rec, sure=True, follow=False)
    assert len(heard) == 2
    assert "the name wasn't in the words: 'open the door'" in caplog.text

"""Voice: text cleanup, greeting, end-of-speech detection, asset downloads, prefs validation.
No microphone or speaker is used."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import httpx
import numpy as np
import pytest

from jarvis.voice import assets
from jarvis.voice.listener import RATE, CommandRecorder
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
    assert any(quiet.add(_block(10)) for _ in range(60)) and not quiet.heard_speech
    loud = CommandRecorder(noise_floor=100)
    steps = 0
    while not loud.add(_block(3000)):
        steps += 1
    assert steps * 1280 / RATE <= 10.1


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

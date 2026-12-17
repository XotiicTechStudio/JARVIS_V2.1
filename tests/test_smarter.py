"""Shorter answers, no filler, fewer repeats, lessons from corrections, Discord 'call X Y'
and the floor on what the Discord bot says to people."""

from __future__ import annotations

from datetime import datetime

from jarvis.core.chat import (
    MessageView,
    answer_budget,
    is_correction,
    is_filler,
    is_glitch,
    lessons_note,
    make_lesson,
    shorten_old,
    wants_thinking,
)
from jarvis.core.decency import REFUSED, clean_text, harmful
from jarvis.discord_bot.routing import parse_say


def _m(i: int, role: str, text: str) -> MessageView:
    return MessageView(i, role, text, datetime.now(), None, "ok", None)


def test_everyday_questions_are_fast_and_short() -> None:
    assert not wants_thinking("what time is it", voice=False)
    assert wants_thinking("explain how a 3D printer works", voice=False)
    assert answer_budget("open notepad", voice=True, think=False) == 160
    assert answer_budget("explain step by step how to slice", False, False) == 900
    assert answer_budget("anything", False, True) is None


def test_filler_endings_dropped() -> None:
    for s in ("Let me know if you need anything else!", "What's next, sir?",
              "Is there anything else I can help with?", "How can I assist you today?",
              "If you'd like me to do more, just say.", "What would you like to do next?"):
        assert is_filler(s), s
    for s in ("Notepad is open.", "NEXORA is up $412 today.", "Let me check the printer."):
        assert not is_filler(s), s


def test_old_long_replies_shortened() -> None:
    long = "word " * 200
    assert len(shorten_old(long, "assistant", 0, 10)) < 300
    assert shorten_old(long, "assistant", 9, 10) == long  # the latest stays whole
    assert shorten_old(long, "user", 0, 10) == long


def test_lessons_from_corrections() -> None:
    hist = [_m(1, "user", "Open up roadblocks"), _m(2, "assistant", "Edge is open."),
            _m(3, "user", "I said open the Roblox app")]
    assert is_correction(hist[-1].content)
    lesson = make_lesson(hist, hist[-1].content)
    assert lesson and lesson["asked"] == "Open up roadblocks" and "Roblox" in lesson["fix"]
    note = lessons_note([lesson], "open roblox please")
    assert "Edge is open." in note and "Roblox app" in note
    assert make_lesson(hist[:2] + [_m(3, "user", "thanks")], "thanks") is None


def test_discord_call_someone_a_name() -> None:
    job = parse_say("Call Rover a clown")
    assert job and job.words == "Rover, you're a clown." and job.to == "Rover"
    job = parse_say("call Kai a bot in general chat")
    assert job and job.where == "general"
    assert parse_say("call Rover") is None and parse_say("call me later") is None


def test_floor_on_what_the_bot_says() -> None:
    assert harmful("go kill yourself") and harmful("kys")
    assert harmful("Rover you f@ggot".replace("@", "a"))
    assert not harmful("this game is killing me") and not harmful("Nigeria is big")
    assert not harmful("Rover, you're a clown and you play like a potato")
    assert clean_text("Nice one. Now kys.") == "Nice one."
    assert clean_text("kys") == REFUSED


def test_glitch_tokens_dropped() -> None:
    assert is_glitch("lpVtbl") and is_glitch(" _InputIterator ")
    assert not is_glitch("Tokyo") and not is_glitch("NEXORA") and not is_glitch("iPhone 15")

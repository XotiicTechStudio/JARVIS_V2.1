"""Focus mode: distraction matching, the nudge rule, and a whole (fast) block."""
import asyncio
import sys

from jarvis.core import focus as F


def test_distraction_by_app_or_whole_word_in_title():
    assert F.distraction(("chrome", "Lofi beats - YouTube - Google Chrome")) == "YouTube"
    assert F.distraction(("steamwebhelper", "Steam")) == "Steam"
    assert F.distraction(("Code", "notes-about-youtube_dl.py - VS Code")) is None
    assert F.distraction(("JARVIS", "JARVIS - YouTube helper")) is None
    assert F.distraction(None) is None


def test_nudge_after_two_looks_then_not_again_for_three_minutes():
    b = F.start_block(1, "essay", 0)
    assert b.minutes == F.MIN_MINUTES                    # clamped to 5
    yt = ("chrome", "x - YouTube")
    assert F.check(b, yt, 20) == ""                      # a glance is fine
    assert F.check(b, yt, 40) == "nudge:YouTube"
    assert F.check(b, yt, 60) == ""                      # not again so soon
    assert F.check(b, ("Code", "essay.md"), 80) == ""
    assert F.check(b, yt, 100) == "" and F.check(b, yt, 120) == ""
    assert F.check(b, yt, 260) == "nudge:YouTube"
    assert F.check(b, None, b.until) == "end"


async def test_a_block_runs_nudges_and_ends_by_itself():
    said: list[str] = []
    t = [0.0]

    async def say(text):
        said.append(text)

    looks = iter([("chrome", "YouTube"), ("chrome", "YouTube"), ("Code", "x")])
    f = F.Focus(say, front=lambda: next(looks, ("Code", "x")), clock=lambda: t[0], every=0.01)
    b = f.start(5, "the essay")
    for _ in range(3):
        t[0] += 20
        await asyncio.sleep(0.03)
    t[0] = b.until
    for _ in range(50):
        await asyncio.sleep(0.01)
        if f.block is None:
            break
    assert any("YouTube" in s for s in said)
    assert said[-1].startswith("Focus block done: 5 minutes on the essay") and f.block is None
    assert f.stop() is None


def test_the_real_front_window_reader():
    got = F.front_window()
    assert got is None if sys.platform != "win32" else (got is None or isinstance(got[1], str))

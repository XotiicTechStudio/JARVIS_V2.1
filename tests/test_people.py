"""People JARVIS knows (introductions in calls)."""

from __future__ import annotations

import pytest

from jarvis.core import people as P
from jarvis.tools.base import ToolBox


async def test_remember_find_and_prompt(services) -> None:
    ppl = services.people
    await ppl.remember("Sam", "plays Valorant, talks fast", alias="SamTheMan")
    await ppl.remember("sam", "likes pizza")          # same person, note added
    await ppl.remember("Sam", "likes pizza")          # no duplicate note
    p = await ppl.find("samtheman")
    assert p is not None and p.name == "Sam" and p.notes.count("likes pizza") == 1
    assert "Sam (also: SamTheMan): plays Valorant" in await ppl.prompt_block()
    with pytest.raises(ValueError):
        await ppl.remember("<script>")


async def test_tools(services) -> None:
    box = ToolBox(services.permissions)
    P.install(box, services.people)
    assert await box.call("remember_person", {"name": "Mia", "note": "from Texas"}) == \
        "Remembered Mia."
    assert "from Texas" in await box.call("recall_person", {"name": "mia"})
    assert "don't know" in await box.call("recall_person", {"name": "Zed"})


def test_split_intro() -> None:
    assert P.split_intro("my name is sam, what time is it?") == ("Sam", "what time is it?")
    assert P.split_intro("This is Mia here. Open Spotify") == ("Mia", "Open Spotify")
    assert P.split_intro("I'm hungry, what should I eat") == (None, "I'm hungry, what should I eat")
    assert P.split_intro("what's my name is a song") == (None, "what's my name is a song")

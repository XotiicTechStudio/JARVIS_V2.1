"""Memory map and the recall/remember tools every brain gets."""

from __future__ import annotations

from datetime import datetime

from jarvis.core.memory import MemoryView, memory_map


def mv(i: int, text: str, kind: str = "fact") -> MemoryView:
    now = datetime(2026, 12, 10)
    return MemoryView(i, text, kind, "user", False, now, now)


def test_map_links_memories_that_share_a_topic() -> None:
    m = memory_map([mv(1, "The user plays Minecraft with Sam"),
                    mv(2, "The user builds redstone farms in Minecraft"),
                    mv(3, "Sam is the user's brother", "person"),
                    mv(4, "The user likes pizza", "preference")])
    names = {t["key"] for t in m["topics"]}  # type: ignore[union-attr]
    assert {"minecraft", "sam"} <= names
    assert "user" not in names and "likes" not in names
    by_id = {n["id"]: n for n in m["memories"]}  # type: ignore[union-attr]
    assert "minecraft" in by_id[1]["topics"] and "minecraft" in by_id[2]["topics"]
    assert "sam" in by_id[3]["topics"]
    assert m["kinds"]["person"] == 1  # type: ignore[index]


async def test_recall_and_remember_tools(services) -> None:
    from jarvis.tools.base import JARVIS

    box = services.chat.tools
    assert {"recall", "remember"} <= set(box.tools)
    assert "remember" not in box.guest_names() and "recall" not in box.guest_names()
    out = await box.call("remember", {"fact": "The user has a cat called Nova", "kind": "fact"},
                         JARVIS)
    assert "Saved" in out
    again = await box.call("remember", {"fact": "The user has a cat called Nova"}, JARVIS)
    assert "already" in again
    found = await box.call("recall", {"query": "cat"}, JARVIS)
    assert "Nova" in found
    learned = [m for m in await services.memory.search("Nova") if m.source == "auto"]
    assert learned  # marked as learned, so the user sees and can delete it


async def test_get_to_know_only_on_fresh_install(services) -> None:
    from jarvis.core.getknow import QUESTIONS, Interview

    iv = Interview(services.prefs)
    await iv.first_run(fresh=False)  # an update: never asks
    assert not iv.active
    iv2 = Interview(services.prefs)
    await iv2.first_run(fresh=True)  # already seen: stays off
    assert not iv2.active
    await iv2.restart()
    assert iv2.current() == QUESTIONS[0]
    await iv2.advance()
    assert iv2.current() == QUESTIONS[1]


def test_update_picks_the_file_for_this_system() -> None:
    from jarvis.system.updates import installer_ext

    assert installer_ext("darwin") == ".dmg"
    assert installer_ext("win32") == ".exe"
    assert installer_ext("linux") == ".appimage"


async def test_page_shot_refuses_private_addresses() -> None:
    from jarvis.tools.pageshot import shot

    assert await shot("http://127.0.0.1:8080") is None
    assert await shot("file:///C:/Windows/win.ini") is None

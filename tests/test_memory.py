import pytest

from fakes import fake_ollama
from jarvis.core.actors import USER, agent
from jarvis.core.approvals import NotAllowed
from jarvis.core.memory import fts_query, parse_remember, prompt_block
from jarvis.models.ollama import OllamaClient
from jarvis.ui.pages.memory import MemoryPage


def test_parse_remember():
    assert parse_remember("remember that my sister is Amy.") == "my sister is Amy"
    assert parse_remember("Jarvis, remember: I hate cilantro") == "I hate cilantro"
    assert parse_remember("please remember I wake at 7") == "I wake at 7"
    assert parse_remember("do you remember my sister?") is None
    assert parse_remember("remember") is None


def test_fts_query_is_safe():
    assert fts_query("") == ""
    assert fts_query("What is my sister's name?") == '"sisters"* OR "name"*'
    q = fts_query('x" OR 1=1; DROP TABLE memories -- NEAR(')
    assert '"drop"*' in q and ";" not in q and "(" not in q


async def test_memory_crud_search_and_user_only(services):
    mem = services.memory
    a = await mem.add(USER, "My sister is called Amy", "person")
    b = await mem.add(USER, "I prefer short answers", "preference", pinned=True)
    await mem.add(USER, "My car is a blue Civic")
    with pytest.raises(NotAllowed):
        await mem.add(agent("forge"), "agents can't write memory")
    with pytest.raises(ValueError):
        await mem.add(USER, "   ")
    with pytest.raises(ValueError):
        await mem.add(USER, "x" * 501)
    found = await mem.search("sisters")  # stemmed match
    assert [m.id for m in found] == [a]
    rel = await mem.relevant("what's my sister's name?")
    assert {m.id for m in rel} == {a, b}  # match + pinned
    await mem.update(USER, a, text_="My sister is called Amelia")
    assert (await mem.search("Amelia"))[0].id == a and not await mem.search("Amy")
    await mem.delete(USER, a)
    assert not await mem.search("sister")
    assert (await mem.search())[0].id == b  # pinned first
    actions = [e.action for e in await services.audit.recent(10)]
    assert "memory.delete" in actions and "memory.update" in actions
    assert prompt_block(await mem.search()).startswith("What you remember")


async def test_chat_remember_and_recall(services):
    transport, seen = fake_ollama()
    services.models.client = OllamaClient("http://x", transport=transport)
    await services.models.refresh()
    chat = services.chat
    cid = await chat.new_conversation()
    [c async for c in chat.send(cid, "remember that my dog is called Rex")]
    assert (await services.memory.search("dog"))[0].source == "chat"
    assert "just saved this" in seen[-1][1]["messages"][0]["content"]
    [c async for c in chat.send(cid, "what is my dog called?")]
    system = seen[-1][1]["messages"][0]["content"]
    assert "my dog is called Rex" in system and "just saved" not in system


async def test_memory_page(services, qtbot, monkeypatch):
    page = MemoryPage(services)
    qtbot.addWidget(page)
    page.input.setText("I live in Leeds")
    await page.save()
    assert page.table.rowCount() == 1 and page.table.item(0, 1).text() == "I live in Leeds"
    page.table.selectRow(0)
    page.start_edit()
    page.input.setText("I live in York")
    await page.save()
    assert page.table.item(0, 1).text() == "I live in York"
    page.table.selectRow(0)
    await page.toggle_pin()
    assert page.table.item(0, 0).text() == "★"
    page.input.setText("")
    await page.save()
    assert page.error.isVisibleTo(page)
    page.table.selectRow(0)
    await page.forget(confirm=False)
    assert page.table.rowCount() == 0


async def test_learned_facts_are_marked_audited_and_deduped(services):
    m = services.memory
    first = await m.learn("The user has a dog named Rex.")
    assert first is not None
    assert await m.learn("The user has a dog named Rex") is None  # near duplicate
    saved = [x for x in await m.search() if x.id == first][0]
    assert saved.source == "auto"
    entries = await services.audit.recent(limit=5)
    assert any(e.action == "memory.learn" and e.actor == "system:core" for e in entries)


def test_only_lasting_facts_are_learned():
    from jarvis.core.chat import lasting_fact, parse_facts

    junk = ["The user wants something normal", "The user mentioned they are hearing them",
            "The user is holding on", "The user is waiting for a response",
            "The user is feeling impatient", "The user is asking to say something finally",
            "The user asked Jarvis to open chrome", "The user thinks you are slow",
            "The user is happy", "The user said hello", "The user likes your voice",
            "The user used informal language", "The user is sharing their screen",
            "The user's message contains a joke", "The user hates someone",
            "The user did not do anything", "The user is moving on",
            "The user wants me to stop", "The user is currently in a bad mood"]
    keep = ["The user's name is Sam", "The user likes Roblox games",
            "The user has a dog named Max", "The user is building a JARVIS assistant",
            "The user works at a pizza shop", "The user is learning Python",
            "The user owns an NVIDIA RTX 4070", "The user is a student",
            "The user mentioned a friend named Alex", "The user dislikes being called names"]
    assert [j for j in junk if lasting_fact(j)] == []
    assert [k for k in keep if not lasting_fact(k)] == []
    assert parse_facts("The user is holding on\nThe user likes Roblox games\nNONE") == [
        "The user likes Roblox games"]


async def test_forget_needs_approval_and_the_exact_text(services):
    from jarvis.core.permissions import Risk

    mem, box = services.memory, services.tools
    a = await mem.add(USER, "My car is a blue Civic")
    forget = box.tools["forget"]
    assert forget.risk == Risk.ASK                       # the user's click in Approvals
    assert f"#{a}" in await box.tools["recall"].run({"query": "car"})
    wrong = await forget.run({"id": a, "text": "My bike is red"})
    assert wrong.startswith("Not done") and await mem.search("Civic")
    assert (await forget.run({"id": 999, "text": "x"})).startswith("Not done")
    ok = await forget.run({"id": a, "text": "my car is a  blue civic"})
    assert ok.startswith("Forgot") and not await mem.search("Civic")
    # the whole app came up with the new tools in it
    import sys

    assert "reminder_save" in box.tools
    assert ("screen_point" in box.tools) == (sys.platform == "win32")

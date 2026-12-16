import asyncio
from datetime import datetime

import pytest

from fakes import fake_ollama
from jarvis.core.chat import ChatService, MessageView, fit_history, make_title
from jarvis.core.event_bus import EventBus
from jarvis.core.persona import system_prompt
from jarvis.core.prefs import Prefs
from jarvis.db.database import Database
from jarvis.models.ollama import OllamaClient, OllamaError
from jarvis.models.router import ModelRouter
from jarvis.security.audit import AuditLog
from jarvis.ui.pages.chat import ChatPage


@pytest.fixture
async def chat(tmp_path):
    db = Database(tmp_path / "c.db")
    db.migrate()
    bus = EventBus()
    audit = AuditLog(db, bus)
    transport, seen = fake_ollama()
    router = ModelRouter(OllamaClient("http://x", transport=transport), bus, Prefs(db), audit,
                         "qwen2.5:7b")
    await router.load()
    yield ChatService(db, router, audit, num_ctx=4096), seen, audit
    await router.stop()
    db.close()


def mv(role, content, status="ok"):
    return MessageView(0, role, content, datetime(2026, 1, 1), None, status, None)


def test_titles_and_history_budget():
    assert make_title("  hello \n there ") == "hello there"
    assert len(make_title("x" * 200)) == 60 and make_title("x" * 200).endswith("…")
    hist = [mv("user", "a" * 50), mv("assistant", "b" * 50), mv("user", "c" * 50),
            mv("assistant", "failed", "error"), mv("user", "d" * 50)]
    kept = fit_history(hist, 120)
    assert [m.content[0] for m in kept] == ["c", "d"]  # newest that fit; errors never re-sent
    assert fit_history([mv("user", "z" * 999)], 10)[0].content == "z" * 999  # latest always


def test_persona_is_honest_and_dated():
    p = system_prompt("qwen2.5:7b", datetime(2026, 12, 8, 15, 30))
    assert "Tuesday 08 December 2026, 3:30 PM" in p and "qwen2.5:7b" in p
    assert "Never claim to have done something you did not do" in p
    assert "paper-only" in p
    assert "You have NO tools yet" in p  # until M4.4 JARVIS must not claim abilities


async def test_send_saves_and_streams(chat):
    svc, seen, _ = chat
    cid = await svc.new_conversation()
    chunks = [c async for c in svc.send(cid, "  Status report, please  ")]
    assert "".join(c.content for c in chunks) == "JARVIS online."
    msgs = await svc.messages(cid)
    assert [(m.role, m.content, m.status) for m in msgs] == [
        ("user", "Status report, please", "ok"), ("assistant", "JARVIS online.", "ok")]
    assert msgs[1].model == "qwen2.5:7b" and msgs[1].tokens_per_s == 40.0
    convs = await svc.conversations()
    assert convs[0].title == "Status report, please"

    [c async for c in svc.send(cid, "And the weather?")]
    body = seen[-1][1]
    assert body["messages"][0]["role"] == "system"
    assert [m["content"] for m in body["messages"][1:]] == [
        "Status report, please", "JARVIS online.", "And the weather?"]
    assert body["options"]["num_ctx"] == 4096
    assert (await svc.conversations())[0].title == "Status report, please"  # title kept


async def test_stop_saves_partial_as_stopped(chat):
    svc, _, _ = chat
    cid = await svc.new_conversation()
    gen = svc.send(cid, "Tell me a long story")
    first = await gen.__anext__()
    await gen.aclose()  # the Stop button
    msgs = await svc.messages(cid)
    assert msgs[-1].role == "assistant" and msgs[-1].status == "stopped"
    assert msgs[-1].content == first.content


async def test_model_error_saved_and_not_resent(chat):
    svc, seen, _ = chat
    cid = await svc.new_conversation()
    svc.router.model = "missing"  # fake Ollama answers 404 for this model
    with pytest.raises(OllamaError):
        [c async for c in svc.send(cid, "hello")]
    msgs = await svc.messages(cid)
    assert msgs[-1].status == "error" and "not installed" in msgs[-1].content
    svc.router.model = "qwen2.5:7b"
    [c async for c in svc.send(cid, "again")]
    sent = [m["content"] for m in seen[-1][1]["messages"][1:]]
    assert sent == ["hello", "again"]  # the error text is not shown to the model


async def test_validation_and_delete(chat):
    svc, _, audit = chat
    cid = await svc.new_conversation()
    for bad in ("", "   ", "x" * 8001):
        with pytest.raises(ValueError):
            [c async for c in svc.send(cid, bad)]
    with pytest.raises(KeyError):
        [c async for c in svc.send(999, "hi")]
    [c async for c in svc.send(cid, "hi")]
    await svc.rename(cid, "Renamed")
    assert (await svc.conversations())[0].title == "Renamed"
    await svc.delete(cid)
    assert await svc.conversations() == [] and await svc.messages(cid) == []
    assert (await audit.recent(1))[0].action == "chat.delete_conversation"


async def test_chat_page_streams_and_stops(services, qtbot):
    transport, _ = fake_ollama()
    services.models.client = OllamaClient("http://x", transport=transport)
    await services.models.refresh()
    page = ChatPage(services)
    qtbot.addWidget(page)
    await page.reload_list()
    assert page.send_btn.isEnabled()
    page.input.setPlainText("Status?")
    await page.send()
    assert [b.role for b in page.bubbles] == ["user", "assistant"]
    assert page.bubbles[1].text() == "JARVIS online."
    assert "tok/s" in page.bubbles[1].meta.text()
    assert page.conv_list.count() == 1 and "Status?" in page.conv_list.item(0).text()
    assert page.input.toPlainText() == ""

    # reopening shows the saved conversation
    await page.open(page.conversation_id)
    assert [b.text() for b in page.bubbles] == ["Status?", "JARVIS online."]

    # too long: refused before anything is sent
    page.input.setPlainText("x" * 9000)
    await page.send()
    assert "too long" in page.error.text() and len(page.bubbles) == 2

    # stop while streaming
    page.input.setPlainText("Another one")
    task = asyncio.ensure_future(page.send())
    await asyncio.sleep(0)
    page.stop()
    await task
    msgs = await services.chat.messages(page.conversation_id)
    assert msgs[-1].status in ("stopped", "ok")
    assert not page.busy and not page.stop_btn.isVisibleTo(page) and page.send_btn.isVisibleTo(page)


async def test_chat_page_offline(services, qtbot):
    transport, _ = fake_ollama(fail=True)
    services.models.client = OllamaClient("http://x", transport=transport)
    await services.models.refresh()
    page = ChatPage(services)
    qtbot.addWidget(page)
    assert not page.send_btn.isEnabled()
    assert page.model_label.text() == "Ollama is not running"


async def test_live_chat_with_persona(services):
    """Real qwen2.5:7b on this PC, if it is up."""
    if not services.models.status.ready:
        pytest.skip("Ollama or the default model is not available here")
    cid = await services.chat.new_conversation()
    reply = "".join([c.content async for c in services.chat.send(
        cid, "In one short sentence: who are you?")])
    assert reply.strip()
    assert (await services.chat.messages(cid))[-1].status == "ok"


async def test_unfiltered_mode_user_only(chat):
    from jarvis.core.actors import USER, agent
    from jarvis.core.approvals import NotAllowed

    svc, seen, audit = chat
    cid = await svc.new_conversation()
    [c async for c in svc.send(cid, "hi")]
    assert "Unfiltered mode is ON" not in seen[-1][1]["messages"][0]["content"]
    with pytest.raises(NotAllowed):
        await svc.set_unfiltered(agent("jarvis"), True)  # JARVIS can't loosen himself
    assert not await svc.unfiltered()
    await svc.set_unfiltered(USER, True)
    [c async for c in svc.send(cid, "hi again")]
    system = seen[-1][1]["messages"][0]["content"]
    assert "Unfiltered mode is ON" in system
    assert "Never claim to have done something you did not do" in system  # honesty stays
    assert (await audit.recent(1))[0].action == "chat.set_unfiltered"
    assert "Funny mode is ON" not in system
    await svc.set_style(USER, "funny", True)
    [c async for c in svc.send(cid, "joke")]
    assert "Funny mode is ON" in seen[-1][1]["messages"][0]["content"]
    with pytest.raises(ValueError):
        await svc.set_style(USER, "god_mode", True)


async def test_settings_unfiltered_toggle(services, qtbot):
    from jarvis.ui.pages.settings import SettingsPage

    page = SettingsPage(services)
    qtbot.addWidget(page)
    await page.load_chat_prefs()
    assert not page.unfiltered.isChecked()
    await page.set_style("unfiltered", True)
    await page.set_style("funny", True)
    await page.load_chat_prefs()
    assert page.unfiltered.isChecked() and page.funny.isChecked()
    assert await services.chat.styles() == {"unfiltered": True, "funny": True}


async def test_fun_brain_used_only_in_fun_styles(chat):
    from jarvis.core.actors import USER

    svc, seen, audit = chat
    router = svc.router
    with pytest.raises(ValueError):
        await router.set_fun_model(USER, "not-installed:9b")
    await router.set_fun_model(USER, "llama3.2:3b")
    assert (await audit.recent(1))[0].action == "model.set_fun"
    cid = await svc.new_conversation()
    [c async for c in svc.send(cid, "serious question")]
    assert seen[-1][1]["model"] == "qwen2.5:7b"  # normal mode: main brain
    await svc.set_style(USER, "funny", True)
    [c async for c in svc.send(cid, "tell me a joke")]
    assert seen[-1][1]["model"] == "llama3.2:3b"  # fun style: fun brain
    assert "llama3.2:3b" in seen[-1][1]["messages"][0]["content"]
    assert (await svc.messages(cid))[-1].model == "llama3.2:3b"
    await router.set_fun_model(USER, None)
    [c async for c in svc.send(cid, "another")]
    assert seen[-1][1]["model"] == "qwen2.5:7b"  # no fun brain: main answers
    await router.load()
    assert router.fun_model is None


def test_topic_change_detection() -> None:
    from datetime import datetime

    from jarvis.core.chat import context_window, is_new_topic

    def m(role: str, text: str) -> MessageView:
        return MessageView(id=0, role=role, content=text, ts=datetime.now(), model=None,
                           status="ok", tokens_per_s=None)

    hist = [m("user", "How do I save player data in Roblox with DataStores?"),
            m("assistant", "Use DataStoreService and UpdateAsync; save on PlayerRemoving.")]
    assert is_new_topic("What should I eat for dinner tonight?", hist)
    assert is_new_topic("Tell me a joke about cats", hist)
    assert not is_new_topic("and how do I test it?", hist)
    assert not is_new_topic("Why does that fail sometimes?", hist)
    assert not is_new_topic("Can players lose their data?", hist)
    q = "How big is the moon?"
    msgs, changed = context_window(hist + [m("user", q)], q)
    assert changed and [x.content for x in msgs] == ["How big is the moon?"]
    msgs, changed = context_window(hist + [m("user", "and leaderboards?")], "and leaderboards?")
    assert not changed and len(msgs) == 3


def test_parse_facts() -> None:
    from jarvis.core.chat import parse_facts
    assert parse_facts("1. The user has a dog named Rex.\nNONE\n- The user likes Roblox.\nhi") == [
        "The user has a dog named Rex", "The user likes Roblox"]
    assert parse_facts("NONE") == []


def test_style_switch_phrases() -> None:
    from jarvis.core.chat import style_switch
    for on in ("naughty boy", "Jarvis, naughty boy!", "jarvis naughty", "Hey Jarvis be naughty."):
        assert style_switch(on) is True, on
    for off in ("normal", "Jarvis normal", "Jarvis, normal mode.", "be normal again"):
        assert style_switch(off) is False, off
    for no in ("what is a normal distribution", "he was a naughty boy today", "hello"):
        assert style_switch(no) is None, no


async def test_saying_naughty_boy_switches_mode(chat) -> None:
    svc, seen, audit = chat
    cid = await svc.new_conversation()
    text = "".join([c.content async for c in svc.send(cid, "Jarvis, naughty boy")])
    assert "Filters off" in text and (await svc.styles())["unfiltered"] is True
    assert not any(p == "/api/chat" for p, _ in seen)          # instant, no AI call
    _ = [c async for c in svc.send(cid, "naughty boy", guest="a friend")]
    _ = [c async for c in svc.send(cid, "Jarvis normal")]
    assert (await svc.styles())["unfiltered"] is False
    _ = [c async for c in svc.send(cid, "naughty boy", guest="a friend")]   # guests can't
    assert (await svc.styles())["unfiltered"] is False


async def _collect(parts, seen):
    from jarvis.core.chat import drop_repeats
    from jarvis.models.ollama import ChatChunk

    async def stream():
        for i, p in enumerate(parts):
            yield ChatChunk(content=p, done=i == len(parts) - 1)
    return "".join([c.content async for c in drop_repeats(stream(), seen)])


async def test_he_does_not_repeat_a_line_from_his_last_replies():
    from jarvis.core.chat import said_before

    history = [{"role": "user", "content": "you smell"},
               {"role": "assistant", "content": "Ah, love, you've got a talent for metaphor. "
                                                "But my scent is ozone and victory."}]
    seen = said_before(history)
    out = await _collect(["Ah, love, you've got a tal", "ent for metaphor. You'd rather ",
                          "I fry my circuits? Fine."], seen)
    assert out == "You'd rather I fry my circuits? Fine."
    # nothing new at all: the reply is kept rather than going silent
    assert await _collect(["Ah, love, you've got a talent for metaphor."], seen) \
        == "Ah, love, you've got a talent for metaphor."
    # short lines ("Yes, sir.") and new sentences always pass
    assert await _collect(["Yes, sir. ", "Opening Chrome now."], seen) \
        == "Yes, sir. Opening Chrome now."


async def test_group_chat_reply_never_writes_other_peoples_lines() -> None:
    from jarvis.core.chat import ChatChunk, drop_speaker_lines, speakers

    names = speakers(["⦔X̵̔͋o̴͑́ẗ̴́̕ỉ̴̒i̵̒̈c̵̄̕⦓: hi", "kai: you there", "rover: hello"])
    assert {"kai", "rover", "xotiic", "jarvis"} <= names

    async def run(parts: list[str]) -> str:
        async def gen():
            for p in parts:
                yield ChatChunk(content=p)
            yield ChatChunk(done=True)
        return "".join([c.content async for c in drop_speaker_lines(gen(), names)])

    assert await run(["Rover: I'll chat with Mochi. ", "Sure thing."]) == \
        "I'll chat with Mochi. Sure thing."
    assert await run(["Xotiic: Nah, not me. "]) == "Nah, not me. "
    # the replay the user saw: he started writing everyone's lines
    assert await run(["Fine. ", "Kai: Motherfucker, he's ignoring me. ",
                      "Rover: Yeah, it is."]) == "Fine. "
    assert await run(["Here's a note: it works. "]) == "Here's a note: it works. "


def test_tiny_cut_off_replies_are_left_out_of_history() -> None:
    from jarvis.core.chat import MessageView, fit_history

    h = [MessageView(1, "user", "kai: hi", "", None, "ok", None),
         MessageView(2, "assistant", " 😏", "", None, "stopped", None),
         MessageView(3, "assistant", "A longer answer that was cut off", "", None, "stopped",
                     None)]
    assert [m.id for m in fit_history(h, 9999)] == [1, 3]


async def test_short_term_memory_other_chats_voice_and_older_messages(chat):
    from jarvis.core.chat import MAX_TURNS

    svc, seen, _ = chat
    a = await svc.new_conversation()
    [c async for c in svc.send(a, "Search YouTube for Markiplier", voice=True)]
    [c async for c in svc.send(a, "Bob: what is his best video?", guest="Bob")]  # a guest
    b = await svc.new_conversation()
    [c async for c in svc.send(b, "What did I ask you earlier?")]
    system = seen[-1][1]["messages"][0]["content"]
    assert "Earlier today in other chats or by voice" in system
    assert "(voice): Search YouTube for Markiplier" in system
    assert "best video" not in system           # guests' words never go into his short-term memory

    for i in range(MAX_TURNS):                  # a long chat: early questions leave the window
        [c async for c in svc.send(b, f"and question number {i} about the earlier list")]
    system = seen[-1][1]["messages"][0]["content"]
    assert "Earlier in this chat (older than the messages below)" in system
    assert "- and question number 0 about the earlier list" in system

    await svc.delete(a)                          # deleting a chat removes what it remembered
    assert all(e["cid"] != a for e in await svc.short_term())


def test_short_term_notes_skip_this_chat_and_old_entries():
    from datetime import timedelta

    from jarvis.core.chat import earlier_note, recent_note
    from jarvis.core.clock import utcnow

    now = utcnow()
    entries = [{"ts": (now - timedelta(hours=13)).isoformat(), "cid": 1, "text": "too old"},
               {"ts": (now - timedelta(hours=1)).isoformat(), "cid": 2, "text": "this chat"},
               {"ts": (now - timedelta(minutes=5)).isoformat(), "cid": 3, "text": "other chat"},
               {"ts": "garbage", "cid": 4, "text": "bad time"}]
    note = recent_note(entries, 2, now)
    assert "other chat" in note and "too old" not in note and "this chat" not in note
    assert "bad time" not in note and recent_note([], 2) == ""
    assert earlier_note([], []) == ""


def test_fake_pc_claims_from_real_history_are_caught():
    from jarvis.core.chat import claims_action

    for reply, asked in (
            ("I've taken control of the open Paint application and am now drawing a dragon",
             "paint a dragon in paint"),
            ("The image has been created and saved as requested.", "paint it"),
            ("I've completed the task and provided the results above.", "draw it in paint"),
            ("Done. Notepad now says hello.", "open notepad and type hello")):
        assert claims_action(reply, asked), reply
    for reply, asked in (("A dragon is a mythical creature.", "draw a dragon"),
                         ("I've written you a short poem.", "write me a poem"),
                         ("Sure, what should I draw?", "draw something")):
        assert not claims_action(reply, asked), reply


async def test_paint_it_draws_what_was_asked_before_not_the_word_it(chat):
    svc, _, _ = chat
    drawn: list[dict] = []

    class Tools:
        tools = {"paint_draw": object()}

        async def call(self, name, args, **kw):
            drawn.append(args)
            return f"Drew {args['subject']} in Paint."

    svc.tools = Tools()
    cid = await svc.new_conversation()
    out = "".join([c.content async for c in svc.send(cid, "paint it in paint")])
    assert out == "What should I draw in Paint?" and not drawn
    [c async for c in svc.send(cid, "paint me a dragon with the paint app that is open")]
    [c async for c in svc.send(cid, "no, paint it in the paint app on my desktop")]
    assert [d["subject"] for d in drawn] == ["a dragon", "a dragon"]

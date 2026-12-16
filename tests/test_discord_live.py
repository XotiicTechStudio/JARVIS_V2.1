"""Discord call extras: who's talking, live status card, searches/plans posted with @mention,
saying things in the call for the owner, starting the AI-friend chat in a set channel."""

from __future__ import annotations

import asyncio
from typing import Any

from jarvis.discord_bot import live
from jarvis.discord_bot.bot import JarvisBot


class Msg:
    def __init__(self, ch: Chan, content: str) -> None:
        self.ch, self.content = ch, content

    async def edit(self, content: str, embed: Any = None) -> None:
        self.content, self.embed = content, embed
        self.ch.edits.append(content)


class Chan:
    def __init__(self, name: str = "general-vc") -> None:
        self.name, self.sent, self.edits, self.mentions = name, [], [], []
        self.embeds: list[Any] = []
        self.guild = type("G", (), {"name": "My Server"})()
        self.members: list[Any] = []

    async def send(self, text: str, embed: Any = None, allowed_mentions: Any = None) -> Msg:
        self.sent.append(text)
        self.embeds.append(embed)
        self.mentions.append(allowed_mentions)
        return Msg(self, text)


class VC:
    def __init__(self, ch: Chan) -> None:
        self.channel = ch

    def is_connected(self) -> bool:
        return True

    def is_playing(self) -> bool:
        return False


def test_post_rules_and_real_sources_only():
    assert live.should_post("what's the weather", "Sunny.", ["web_search"])
    assert live.should_post("make me a plan for leg day", "Squats.", [])
    assert live.should_post("hi", "1. a\n2. b\n3. c", [])
    assert not live.should_post("how are you", "Good, thanks!", [])
    assert not live.should_post("search it", "", ["web_search"])
    res = ["1. A\n   https://a.com/x\n   s\n2. B\n   https://b.org/y.\n",
           "https://a.com/x again https://html.duckduckgo.com/html/?q=1"]
    assert live.sources(res) == ["https://a.com/x", "https://b.org/y"]
    text = live.post_text(42, "Bob", "find a recipe", "Here it is.", ["https://a.com/x"])
    assert text.startswith("<@42> asked: “find a recipe”") and "<https://a.com/x>" in text


async def test_card_is_one_message_edited_and_coalesced(monkeypatch):
    monkeypatch.setattr(live, "EDIT_EVERY_S", 0.01)
    ch = Chan()
    c = live.LiveCard(ch.send)
    for s in ("a", "b", "c"):   # only the latest text is written
        c.show(s)
    await asyncio.sleep(0.1)
    assert len(ch.sent) == 1 and c.text == "c"
    c.show("d")
    await asyncio.sleep(0.1)
    assert len(ch.sent) == 1 and ch.edits[-1] == "d"
    await c.close()
    assert "left the call" in ch.edits[-1]


def bot_with(ask) -> tuple[JarvisBot, Chan, list[str]]:
    bot = JarvisBot("t", 1, lambda a: "", ask, None, lambda n, d: None)  # type: ignore[arg-type]
    ch = Chan()
    bot.vc = VC(ch)
    spoken: list[str] = []

    async def say_all(sentences: list[str]) -> None:
        spoken.extend(sentences)

    bot._say_all = say_all  # type: ignore[method-assign]
    bot._start_card(ch)
    return bot, ch, spoken


async def test_a_search_in_the_call_is_spoken_posted_and_the_asker_pinged(monkeypatch):
    monkeypatch.setattr(live, "EDIT_EVERY_S", 0.01)
    seen = {}

    async def ask(name, text, uid, on_tool):
        seen.update(name=name, text=text, uid=uid)
        on_tool({"tool": "web_search", "state": "running", "args": {"query": "best tacos"}})
        await asyncio.sleep(0.05)  # a real search takes a moment
        on_tool({"tool": "web_search", "state": "done",
                 "result": "1. Tacos\n   https://tacos.example/best\n   yum"})
        yield "The best tacos are at Taco Place."

    bot, ch, spoken = bot_with(ask)
    await bot.handle(77, "Bob", "search the best tacos near me")
    await asyncio.sleep(0.1)
    assert seen == {"name": "Bob", "text": "search the best tacos near me", "uid": 77}
    assert spoken == ["The best tacos are at Taco Place."]
    post = [m for m in ch.sent if m.startswith("<@77>")]
    assert post and "<https://tacos.example/best>" in post[0]
    assert any("Searching the web: best tacos" in e for e in ch.edits + ch.sent)
    assert "Listening" in (ch.edits or ch.sent)[-1]


async def test_owner_tools_say_in_call_and_friend_channel():
    async def ask(*a):
        yield ""

    bot, ch, spoken = bot_with(ask)
    said = await bot.say_to_call("Hey Bob, dinner is ready.", "Bob")
    assert said == "Said it in the call to Bob."
    assert spoken == ["Hey Bob, dinner is ready."]
    bot.vc = None
    assert "not in a Discord call" in await bot.say_to_call("hi")
    assert "No AI friend" in await bot.friend_chat_in(111111111111111111, "games")


def test_live_panel_shows_who_was_heard_who_he_talks_to_and_the_call():
    t = [1000.0]
    p = live.LivePanel(lambda: ["Bob", "Mochi"], clock=lambda: t[0])
    text, embed = p.render()
    assert "Listening" in text and embed["color"] == live.COLORS["listening"]
    p.heard("Bob", "what's the weather")
    p.set("thinking", "Bob", "what's the weather")
    t[0] += 12
    p.set("tool", "Bob", "Searching the web: weather")
    text, embed = p.render()
    fields = {f["name"]: f["value"] for f in embed["fields"]}
    assert "Searching the web: weather" in text and embed["color"] == live.COLORS["tool"]
    assert "**Bob** · 12 s ago" in fields["🎧 Last heard"]
    assert "what's the weather" in fields["🎧 Last heard"]
    assert fields["💬 Talking to"] == "**Bob**" and fields["👥 In the call (2)"] == "Bob, Mochi"
    assert fields["🕒 Timeline"].count("\n") == 1   # thinking, then the search
    for i in range(10):
        p.set("tool", "Bob", f"step {i}")
    assert len(p.timeline) == 6                       # only the last few
    p.set("listening")
    assert "💬 Talking to" not in {f["name"] for f in p.render()[1]["fields"]}

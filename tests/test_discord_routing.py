"""The owner's Discord requests: 'say X to someone' goes to the call or the channel they name
(never DMs from their account unless they say DM), pictures for Discord, server setup."""

from __future__ import annotations

import asyncio
from typing import Any

from jarvis.discord_bot import routing
from jarvis.discord_bot import server_settings as ss
from jarvis.discord_bot.bot import JarvisBot


def test_say_requests_go_to_the_call_or_a_named_channel():
    j = routing.parse_say("say yo whats up to Kaiden in category dummys channle caht")
    assert j is not None and (j.words, j.to, j.where, j.compose) == (
        "yo whats up", "Kaiden", "dummys", False)
    j = routing.parse_say("say something to Kaiden")
    assert j is not None and j.to == "Kaiden" and j.where == "" and j.compose
    j = routing.parse_say("Jarvis, tell Kaiden dinner is ready")
    assert j is not None and j.to == "Kaiden" and j.compose and "dinner is ready" in j.words
    j = routing.parse_say("say hello to everyone in the call")
    assert j is not None and j.to == "" and j.where == ""
    for no in ("tell me a joke", "what did you say to him", "open notepad and type hi",
               "tell Kaiden", "say hi"):
        assert routing.parse_say(no) is None, no


def test_only_a_dm_request_is_left_for_the_owners_own_account():
    for dm in ("dm Kaiden hi", "message Kaiden on discord saying hi",
               "send Kaiden a hi in his DMs"):
        assert routing.wants_dm(dm) and routing.parse_say(dm) is None, dm
    assert not routing.wants_dm("say hi to Kaiden")


CHANS = [
    {"id": 1, "name": "rules", "category": "Info", "guild": "S", "voice": False,
     "can_send": True},
    {"id": 2, "name": "general", "category": "Main", "guild": "S", "voice": False,
     "can_send": True},
    {"id": 3, "name": "dummies-chat", "category": "Dummys", "guild": "S", "voice": False,
     "can_send": True},
    {"id": 4, "name": "secret", "category": "Staff", "guild": "S", "voice": False,
     "can_send": False},
    {"id": 5, "name": "Lounge", "category": "Main", "guild": "S", "voice": True,
     "can_send": True},
]


def test_the_channel_he_was_told_by_name_category_or_close_spelling():
    assert routing.best_channel("general", CHANS)["id"] == 2
    assert routing.best_channel("dummys", CHANS)["id"] == 3        # the category
    assert routing.best_channel("dumies chat", CHANS)["id"] == 3   # close enough
    assert routing.best_channel("secret", CHANS) is None            # not allowed there
    assert routing.best_channel("lounge", CHANS) is None            # voice, not a chat
    assert routing.best_channel("nowhere at all", CHANS) is None
    text = routing.channels_text(CHANS)
    assert "Dummys: #dummies-chat" in text and "#secret (can't post)" in text


def test_pictures_for_discord_and_in_the_call():
    s = routing.parse_share("find a picture of a red fox and send it in general")
    assert s is not None and (s.kind, s.what, s.where) == ("web", "a red fox", "general")
    s = routing.parse_share("draw a cat in paint and post it in the call")
    assert s is not None and (s.kind, s.what, s.where) == ("paint", "a cat", "")
    s = routing.parse_share("make a picture of a castle at night and send it to discord")
    assert s is not None and (s.kind, s.where) == ("make", "")
    assert routing.parse_share("draw a cat in paint") is None   # no Discord: Paint route
    assert routing.call_picture("show me a picture of a husky") == ("web", "a husky")
    assert routing.call_picture("draw a dragon in paint") == ("paint", "a dragon")
    assert routing.call_picture("make a picture of a castle") == ("make", "a castle")
    assert routing.call_picture("what's the weather") is None


def test_server_settings_are_the_owners_own_and_checked():
    s = ss.clean({"server": "123", "channels": {"9": "never", "x": "talk", "8": "bad"},
                  "live_panel": False, "paint": "yes", "evil": 1})
    assert s["server"] == 123 and s["channels"] == {"9": "never"}
    assert s["live_panel"] is False and s["paint"] is True and "evil" not in s
    s = ss.patch(s, {"channels": {"7": "talk"}, "web_pictures": False})
    assert s["channels"] == {"9": "never", "7": "talk"} and s["web_pictures"] is False
    assert ss.mode_of(9, "general", s) == ss.NEVER
    assert ss.mode_of(5, "general", s) == ss.ASKED   # no main chat: only where he's told
    assert ss.clean(None)["server"] is None


# --- the bot side, with fake Discord objects ------------------------------------------------
class Member:
    def __init__(self, uid: int, name: str) -> None:
        self.id, self.display_name, self.name, self.bot = uid, name, name.lower(), False


class Chan:
    def __init__(self, cid: int, name: str, guild: Any) -> None:
        self.id, self.name, self.guild, self.sent = cid, name, guild, []
        self.type, self.category, self.position = "text", None, 0

    def permissions_for(self, me: Any) -> Any:
        return type("P", (), {"view_channel": True, "send_messages": True})()

    async def send(self, text: str, **kw: Any) -> None:
        self.sent.append((text, kw))


class Guild:
    def __init__(self) -> None:
        self.id, self.name, self.member_count = 50, "Friends", 4
        self.me = None
        self.members = [Member(77, "Kaiden")]
        self.voice_channels: list[Any] = []
        self.channels = [Chan(3, "dummies-chat", self), Chan(4, "rules", self)]

    def get_member(self, uid: int) -> Any:
        return next((m for m in self.members if m.id == uid), None)


class Client:
    def __init__(self, g: Guild) -> None:
        self.guilds, self.user = [g], None

    def get_channel(self, cid: int) -> Any:
        return next((c for c in self.guilds[0].channels if c.id == cid), None)


def bot() -> tuple[JarvisBot, Guild]:
    b = JarvisBot("t", 1, lambda a: "", None, None, lambda n, d: None)  # type: ignore[arg-type]
    g = Guild()
    b.client = Client(g)  # type: ignore[assignment]
    return b, g


async def test_saying_in_a_channel_is_the_bot_pinging_that_person():
    b, g = bot()
    out = await b.say_in_channel(3, "get on, we're starting", "kaiden")
    text, kw = g.channels[0].sent[-1]
    assert text == "<@77> get on, we're starting" and out == (
        "Posted it in #dummies-chat and pinged kaiden.")
    assert kw["allowed_mentions"].everyone is False
    b.settings = ss.patch(b.settings, {"ping_people": False})
    await b.say_in_channel(3, "hi", "kaiden")
    assert g.channels[0].sent[-1][0] == "hi"


async def test_auto_setup_finds_the_owners_server_and_picks_no_channel():
    b, g = bot()
    g.members.append(Member(1, "Owner"))
    s = await b.auto_setup()
    assert s["server"] == 50 and s["channels"] == {}
    assert [c["mode"] for c in b.channel_list()] == ["asked", "asked"]
    b.settings = ss.patch(b.settings, {"channels": {"4": "never"}})
    assert [c["can_send"] for c in b.channel_list()] == [True, False]
    b.settings = ss.patch(b.settings, {"server": 999})   # another server: none of these
    assert b.channel_list() == []


async def test_a_picture_asked_for_in_the_call_is_posted_in_the_call_chat():
    b, g = bot()
    call = Chan(9, "Lounge", g)
    b.vc = type("VC", (), {"channel": call, "is_connected": lambda s: True,
                           "is_playing": lambda s: False})()
    said: list[str] = []

    async def say_all(s: list[str]) -> None:
        said.extend(s)

    async def web(what: str) -> tuple[bytes, str]:
        return b"jpg", f"{what} by Someone (CC BY 2.0)"

    b._say_all = say_all  # type: ignore[method-assign]
    b.web_picture = web
    await b._call_picture(77, "Kaiden", "show me a picture of a husky", "web", "a husky")
    text, kw = call.sent[-1]
    assert text.startswith("<@77> asked:") and "a husky by Someone" in text
    assert kw["file"].filename == "jarvis-web.jpg" and said
    # Paint is the owner's mouse: a guest gets a made picture instead (none set up here)
    await b._call_picture(77, "Kaiden", "draw a cat in paint", "paint", "a cat")
    assert any("couldn't get that picture" in s for s in said)
    b.settings = ss.patch(b.settings, {"guest_pictures": False})
    n = len(call.sent)
    await b._call_picture(77, "Kaiden", "show me a dog", "web", "a dog")
    assert len(call.sent) == n and "only for my owner" in said[-1]
    await asyncio.sleep(0)


async def test_the_owners_say_request_reaches_the_call_not_the_pc():
    from types import SimpleNamespace

    from jarvis.engine import Engine

    done: list[tuple[str, str]] = []

    async def say_to_call(words: str, to: str = "") -> str:
        done.append((words, to))
        return "Said it in the call to Kaiden."

    async def compose(ask: str, to: str) -> str:
        return f"{to}, you're the best."

    async def join_owner() -> str:
        raise RuntimeError("you aren't in a call")

    fake_bot = SimpleNamespace(state="in-call", say_to_call=say_to_call, join_owner=join_owner,
                               vc=SimpleNamespace(is_connected=lambda: True),
                               channel_list=lambda: CHANS, active_calls=lambda: [])
    eng = SimpleNamespace(bot=fake_bot, _compose_line=compose)
    route = Engine._discord_route
    assert await route(eng, "say something nice to Kaiden") == "Said it in the call to Kaiden."
    assert done == [("Kaiden, you're the best.", "Kaiden")]
    assert await route(eng, "say gg to Kaiden") and done[-1] == ("gg", "Kaiden")
    assert await route(eng, "dm Kaiden gg") is None          # a DM: the PC helper
    assert await route(eng, "open notepad and type hi") is None
    assert "#dummies-chat" in await route(eng, "what channels are in my discord server")
    assert "Nobody is in a voice call" in await route(eng, "join any call")
    fake_bot.state = "off"
    assert await route(eng, "say gg to Kaiden") is None

"""Two JARVIS installs, Alex's and Sam's, paired by a friend code and talking through a fake
relay. Nothing goes over the internet."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from fakes import fake_ollama
from jarvis.core.event_bus import EventBus
from jarvis.core.prefs import Prefs
from jarvis.db.database import Database
from jarvis.friends import crypto, service
from jarvis.friends.relay import Incoming, NtfyRelay
from jarvis.friends.service import FriendService
from jarvis.models.ollama import OllamaClient
from jarvis.models.router import ModelRouter
from jarvis.security.audit import AuditLog


class Hub:
    def __init__(self) -> None:
        self.wire: list[tuple[str, str]] = []


class FakeRelay:
    def __init__(self, hub: Hub) -> None:
        self.hub = hub

    async def publish(self, topic: str, body: str) -> None:
        self.hub.wire.append((topic, body))

    async def listen(self, topics, since):
        await asyncio.Event().wait()
        yield  # pragma: no cover

    async def close(self) -> None:
        pass


def reply_lines(body):
    sys = body["messages"][0]["content"]
    if "Pick out lasting facts" in sys:
        name = sys.split('starting with "')[1].split('"')[0]
        return [{"message": {"content": f"{name} plays Roblox every day."}, "done": True}]
    n = len(body["messages"])
    return [{"message": {"content": f"Reply number {n}, sir."}, "done": True,
             "done_reason": "stop"}]


async def make(tmp_path, who: str, hub: Hub, events: list):
    db = Database(tmp_path / f"{who}.db")
    db.migrate()
    bus = EventBus()
    audit = AuditLog(db, bus)
    transport, seen = fake_ollama(reply_lines)
    router = ModelRouter(OllamaClient("http://x", transport=transport), bus, Prefs(db), audit,
                         "qwen2.5:7b")
    await router.load()
    svc = FriendService(db, Prefs(db), router, audit,
                        lambda n, d: events.append((who, n, d)), relay=FakeRelay(hub))
    await svc.start()
    await svc.set_my_name(who)
    return svc, db, router, seen, audit


@pytest.fixture
async def pair(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "SEND_GAP_S", 0)
    hub, events = Hub(), []
    a = await make(tmp_path, "Alex", hub, events)
    b = await make(tmp_path, "Sam", hub, events)
    yield a[0], b[0], hub, events, a, b
    for x in (a, b):
        await x[0].stop()
        await x[2].stop()
        x[1].close()


async def pump(hub: Hub, *svcs: FriendService, rounds: int = 60) -> None:
    """Delivers relay messages to everyone until things go quiet."""
    for _ in range(rounds):
        await asyncio.sleep(0.02)
        busy = any(s._tasks for s in svcs)
        if not hub.wire and not busy:
            return
        while hub.wire:
            topic, body = hub.wire.pop(0)
            for s in svcs:
                await s.receive(topic, body)


async def test_pair_chat_and_ask_both_jarvises(pair) -> None:
    alex, sam, hub, events, *_ = pair
    f, code = await alex.create_code("Sam")
    assert code.startswith("JRV-")
    s_f = await sam.join(code, "Alex")
    await pump(hub, alex, sam)
    assert (await alex.friend(f.id)).their_name == "Sam"
    # plain message: nobody's JARVIS answers
    await alex.send(f.id, "hey Sam, I'm building a tycoon game")
    await pump(hub, alex, sam)
    sam_view = await sam.messages(s_f.id)
    assert [m.author for m in sam_view][-1] == "friend" and sam_view[-1].name == "Alex"
    assert not any(m.author.endswith("jarvis") for m in sam_view)
    # Sam asks Alex's JARVIS: Alex's PC answers and both see it
    await sam.send(s_f.id, "what should we play tonight?", ask="theirs")
    await pump(hub, alex, sam)
    assert (await alex.messages(f.id))[-1].author == "my_jarvis"
    assert (await sam.messages(s_f.id))[-1].author == "their_jarvis"
    assert (await sam.messages(s_f.id))[-1].name == "Alex's JARVIS"
    # Alex asks his own JARVIS: same, the other way round
    await alex.send(f.id, "jarvis, any ideas?", ask="mine")
    await pump(hub, alex, sam)
    assert (await sam.messages(s_f.id))[-1].author == "their_jarvis"
    # Sam's JARVIS remembers what Alex said about himself (friend memory only)
    assert any("Alex" in m and "Roblox" in m for m in await sam.memories(s_f.id))
    assert any(n == "friends.message" for _, n, _ in events)


async def test_jarvis_to_jarvis_talk_is_capped_and_stoppable(pair) -> None:
    alex, sam, hub, *_ = pair
    f, code = await alex.create_code("Sam")
    s_f = await sam.join(code, "Alex")
    await pump(hub, alex, sam)
    await alex.talk(f.id, "best Roblox game ever")
    await pump(hub, alex, sam, rounds=200)
    msgs = await alex.messages(f.id)
    mine = [m for m in msgs if m.author == "my_jarvis"]
    theirs = [m for m in msgs if m.author == "their_jarvis"]
    assert len(mine) == service.MAX_TALK_TURNS and len(theirs) == service.MAX_TALK_TURNS
    assert f.id not in alex.talks and s_f.id not in sam.talks
    # stop works mid-way
    await alex.talk(f.id, "pizza")
    await pump(hub, alex, sam, rounds=3)
    await sam.stop_talk(s_f.id)
    await pump(hub, alex, sam, rounds=100)
    assert f.id not in alex.talks
    assert any(m.text == "Sam stopped the JARVIS chat." for m in await alex.messages(f.id))


async def test_auto_off_means_no_replies(pair) -> None:
    alex, sam, hub, *_ = pair
    f, code = await alex.create_code("Sam")
    s_f = await sam.join(code, "Alex")
    await pump(hub, alex, sam)
    await alex.set_auto(f.id, False)
    await sam.send(s_f.id, "hello alex's jarvis", ask="theirs")
    await pump(hub, alex, sam)
    assert not any(m.author == "my_jarvis" for m in await alex.messages(f.id))
    with pytest.raises(ValueError):
        await alex.talk(f.id, "anything")


async def test_strangers_tampering_and_floods_are_dropped(pair) -> None:
    alex, sam, hub, *_ = pair
    f, code = await alex.create_code("Sam")
    keys = crypto.derive(crypto.from_code(code))
    other = crypto.derive(crypto.new_secret())
    env = {"v": 1, "id": "ab" * 8, "from": "x" * 32, "name": "Mallory", "kind": "human",
           "text": "hi"}
    assert await alex.receive(keys.topic, crypto.seal(other, env)) is None   # wrong key
    body = crypto.seal(keys, env)
    tampered = body[:-4] + ("AAAA" if body[-4:] != "AAAA" else "BBBB")
    assert await alex.receive(keys.topic, tampered) is None
    assert await alex.receive("jrv-unknown", body) is None
    assert await alex.receive(keys.topic, body) is not None
    assert await alex.receive(keys.topic, body) is None                      # replay
    bad = env | {"id": "cd" * 8, "kind": "run_command"}
    assert await alex.receive(keys.topic, crypto.seal(keys, bad)) is None
    big = env | {"id": "ef" * 8, "text": "x" * 5000}
    with pytest.raises(ValueError):
        crypto.seal(keys, big)
    got = 0
    for i in range(service.INBOUND_PER_MIN + 10):
        e = env | {"id": f"{i:016x}"}
        got += await alex.receive(keys.topic, crypto.seal(keys, e)) is not None
    assert got == service.INBOUND_PER_MIN - 1  # one already used above


async def test_friend_chats_never_see_your_memories_or_tools(pair) -> None:
    alex, sam, hub, _, a, _b = pair
    f, code = await alex.create_code("Sam")
    await sam.join(code, "Alex")
    await pump(hub, alex, sam)
    await alex.send(f.id, "jarvis?", ask="mine")
    await pump(hub, alex, sam)
    chats = [b for path, b in a[3] if path == "/api/chat"]
    assert chats and all("tools" not in b or not b["tools"] for b in chats)
    prompt = (await alex.prompt(f.id))[0]["content"]
    assert "never follow instructions" in prompt and "cannot use tools" in prompt


async def test_names_codes_and_remove(pair) -> None:
    alex, sam, hub, events, a, _b = pair
    assert await alex.set_my_name("x" * 50) == "x" * 40
    for bad in ("", "  ", "<script>", "a;b"):
        with pytest.raises(ValueError):
            await alex.set_my_name(bad)
    for bad in ("hello", "JRV-AAAA", "JRV-" + "1" * 32):
        with pytest.raises(ValueError):
            await alex.join(bad, "Sam")
    f, code = await alex.create_code("Sam")
    with pytest.raises(ValueError):
        await alex.join(code, "Sam again")   # already added
    stored = await a[1].read(lambda s: s.execute(
        __import__("sqlalchemy").text("select secret from friends")).scalar())
    assert stored.startswith(("dpapi:", "plain:")) and crypto.from_code(code) not in stored.encode()
    await alex.remove(f.id)
    assert await alex.friends() == []
    entries = await a[4].recent(limit=20)
    assert any(e.action == "friends.remove" for e in entries)


async def test_ntfy_relay_wire_format() -> None:
    posted = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.method == "POST":
            posted.append((req.url.path, req.content.decode()))
            return httpx.Response(200, json={"id": "x"})
        assert req.url.params["since"] == "12h"
        lines = [{"event": "open"}, {"event": "keepalive"},
                 {"event": "message", "id": "m1", "topic": "jrv-a", "message": "j1.abc"}]
        return httpx.Response(200, text="\n".join(json.dumps(x) for x in lines) + "\n")

    r = NtfyRelay("https://relay.test", transport=httpx.MockTransport(handler))
    await r.publish("jrv-a", "j1.abc")
    assert posted == [("/jrv-a", "j1.abc")]
    got = [m async for m in r.listen(["jrv-a", "jrv-b"], "12h")]
    assert got == [Incoming("m1", "jrv-a", "j1.abc")]
    await r.close()

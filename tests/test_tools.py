"""PC tools: argument checks, the allow-list, permission levels, approvals and the chat loop.
A fake OS layer records what would have happened; nothing is opened for real."""

from __future__ import annotations

import asyncio
import sys

import pytest

from fakes import fake_ollama
from jarvis.core.actors import USER
from jarvis.core.chat import ChatService
from jarvis.core.event_bus import EventBus
from jarvis.core.permissions import Risk
from jarvis.core.prefs import Prefs
from jarvis.db.database import Database
from jarvis.models.ollama import OllamaClient
from jarvis.models.router import ModelRouter
from jarvis.security.audit import AuditLog
from jarvis.tools import pc
from jarvis.tools.base import JARVIS, ToolBox


class FakeOS(pc.Windows):
    windows = True  # test the Windows code path on every OS (no real system calls)

    def __init__(self) -> None:
        self.did: list[tuple] = []

    def start(self, target: str) -> None:
        self.did.append(("start", target))

    def run(self, args: list[str]) -> None:
        self.did.append(("run", tuple(args)))

    def key(self, vk: int, times: int = 1) -> None:
        self.did.append(("key", vk, times))

    def lock(self) -> None:
        self.did.append(("lock",))

    def sleep(self) -> None:
        self.did.append(("sleep",))


@pytest.fixture
async def box(services):
    fake = FakeOS()
    rang: list[str] = []

    async def done(label: str) -> None:
        rang.append(label)

    b = ToolBox(services.permissions)
    pc.install(b, services.monitor, pc.Timers(done), fake)
    return b, fake, rang, services


def test_app_names_and_urls() -> None:
    assert pc.app_key("Google Chrome") == "chrome"
    if sys.platform == "win32":
        assert pc.app_key("notepad.exe") == "notepad"
    assert pc.app_key("cmd") is None and pc.app_key("powershell") is None
    assert pc.safe_url("youtube.com") == "https://youtube.com"
    assert pc.safe_url("localhost:8080") == "https://localhost:8080"
    assert pc.safe_url("http://example.com/a?b=1") == "http://example.com/a?b=1"
    for bad in ("file:///C:/Windows", "javascript:alert(1)", "https://", "ms-settings:",
                "notaurl", "https://exa mple.com", "\\server\\share"):
        with pytest.raises(ValueError):
            pc.safe_url(bad)


async def test_safe_tools_run_and_are_audited(box) -> None:
    b, fake, _, services = box
    if sys.platform == "win32":
        assert (await b.call("open_app", {"name": "notepad"})) == "Opened notepad."
        assert ("start", "notepad.exe") in fake.did
    assert "only open these apps" in await b.call("open_app", {"name": "cmd"})
    assert (await b.call("set_volume", {"action": "UP", "steps": 3})).startswith("Volume up")
    assert ("key", pc.VK["volume_up"], 3) in fake.did
    assert "Error" in await b.call("set_volume", {"action": "explode"})
    assert "Error" in await b.call("set_volume", {"action": "up", "steps": 99})
    assert "Error" in await b.call("rm_rf", {})
    r = await b.call("browser_search", {"query": "weather london"})
    assert "Google search" in r
    assert ("start", "https://www.google.com/search?q=weather+london") in fake.did
    entries = await services.audit.recent(limit=20)
    assert any(e.action == "tool:open_app" and e.actor == "system:jarvis" for e in entries)


async def test_timer_rings() -> None:
    rang: list[str] = []

    async def done(label: str) -> None:
        rang.append(label)

    t = pc.Timers(done)
    t.start(0.01, "tea")
    await asyncio.sleep(0.3)
    assert rang == ["tea"]


async def test_timer_tool_checks_range(box) -> None:
    b, _, _, _ = box
    r = await b.call("set_timer", {"minutes": 5, "label": "tea"})
    assert "Timer 'tea' set for 5 minutes" in r
    assert "Error" in await b.call("set_timer", {"minutes": 0})


async def test_power_needs_the_users_click(box) -> None:
    b, fake, _, services = box
    task = asyncio.create_task(b.call("power", {"action": "shutdown"}))
    for _ in range(50):
        pending = await services.approvals.pending()
        if pending:
            break
        await asyncio.sleep(0.02)
    assert pending and fake.did == []            # waiting, nothing happened yet
    from jarvis.core.approvals import NotAllowed
    with pytest.raises(NotAllowed):              # JARVIS can't approve its own request
        await services.approvals.decide(JARVIS, pending[0].id, True)
    await services.approvals.decide(USER, pending[0].id, False)
    assert (await task).startswith("Not done") and fake.did == []
    task = asyncio.create_task(b.call("power", {"action": "restart"}))
    for _ in range(50):
        pending = await services.approvals.pending()
        if pending:
            break
        await asyncio.sleep(0.02)
    await services.approvals.decide(USER, pending[0].id, True)
    assert "Restart in 60 seconds" in await task
    assert ("run", ("shutdown", "/r", "/t", "60")) in fake.did


async def test_chat_calls_a_tool_then_answers(tmp_path, services, monkeypatch) -> None:
    monkeypatch.setitem(pc.APPS, "chrome", lambda: "chrome.exe")  # listed on every OS
    calls = {"n": 0}

    def lines(body):
        calls["n"] += 1
        assert any(t["function"]["name"] == "open_app" for t in body.get("tools", []))
        if calls["n"] == 1:
            return [{"message": {"content": "", "tool_calls": [
                {"function": {"name": "open_app", "arguments": {"name": "chrome"}}}]},
                "done": True, "done_reason": "stop"}]
        assert body["messages"][-1]["role"] == "tool"
        assert body["messages"][-1]["content"] == "Opened chrome."
        return [{"message": {"content": "Notepad is open, sir."}, "done": False},
                {"message": {"content": ""}, "done": True, "done_reason": "stop",
                 "eval_count": 5, "eval_duration": 1_000_000}]

    db = Database(tmp_path / "t.db")
    db.migrate()
    bus = EventBus()
    audit = AuditLog(db, bus)
    transport, _ = fake_ollama(lines)
    router = ModelRouter(OllamaClient("http://x", transport=transport), bus, Prefs(db), audit,
                         "qwen2.5:7b")
    await router.load()
    fake = FakeOS()
    b = ToolBox(services.permissions)
    pc.install(b, None, pc.Timers(lambda label: asyncio.sleep(0)), fake)
    chat = ChatService(db, router, audit, num_ctx=4096, tools=b)
    cid = await chat.new_conversation()
    chunks = [c async for c in chat.send(cid, "open notepad")]
    text = "".join(c.content for c in chunks)
    assert text == "Notepad is open, sir." and ("start", "chrome.exe") in fake.did
    assert [c.extra.get("state") for c in chunks if c.extra] == ["running", "done"]
    msgs = await chat.messages(cid)
    assert msgs[-1].content == "Notepad is open, sir." and msgs[-1].status == "ok"
    await router.stop()
    db.close()


async def test_an_empty_reply_is_asked_again_then_answered_without_tools(tmp_path,
                                                                         services) -> None:
    """A small model's tool call in broken JSON reaches JARVIS as nothing at all (Ollama drops
    it): he asks once more, then answers in words without tools instead of saying nothing."""
    bodies: list[dict] = []

    def lines(body):
        bodies.append(body)
        if len(bodies) < 3:
            return [{"message": {"content": ""}, "done": True, "done_reason": "stop"}]
        return [{"message": {"content": "Here it is in words, sir."}, "done": True,
                 "done_reason": "stop", "eval_count": 5, "eval_duration": 1_000_000}]

    db = Database(tmp_path / "t.db")
    db.migrate()
    bus = EventBus()
    audit = AuditLog(db, bus)
    transport, _ = fake_ollama(lines)
    router = ModelRouter(OllamaClient("http://x", transport=transport), bus, Prefs(db), audit,
                         "qwen2.5:7b")
    await router.load()
    b = ToolBox(services.permissions)
    pc.install(b, None, pc.Timers(lambda label: asyncio.sleep(0)), FakeOS())
    chat = ChatService(db, router, audit, num_ctx=4096, tools=b)
    cid = await chat.new_conversation()
    text = "".join([c.content async for c in chat.send(cid, "what time is it")])
    assert text == "Here it is in words, sir."
    assert [bool(x.get("tools")) for x in bodies] == [True, True, False]
    assert (await chat.messages(cid))[-1].content == "Here it is in words, sir."
    await router.stop()
    db.close()


async def test_a_repeated_tool_call_isnt_run_again_and_he_always_answers(tmp_path,
                                                                        services) -> None:
    """qwen2.5 searched the same thing eight times and never answered: a repeat isn't run,
    and after two repeats the tools go away so he answers with what he has."""
    bodies: list[dict] = []
    same = {"message": {"content": "", "tool_calls": [
        {"function": {"name": "get_time", "arguments": {}}}]}, "done": True, "done_reason": "stop"}

    def lines(body):
        bodies.append(body)
        if body.get("tools"):
            return [same]
        return [{"message": {"content": "It's teatime, sir."}, "done": True,
                 "done_reason": "stop", "eval_count": 3, "eval_duration": 1_000_000}]

    db = Database(tmp_path / "t.db")
    db.migrate()
    bus = EventBus()
    audit = AuditLog(db, bus)
    transport, _ = fake_ollama(lines)
    router = ModelRouter(OllamaClient("http://x", transport=transport), bus, Prefs(db), audit,
                         "qwen2.5:7b")
    await router.load()
    b = ToolBox(services.permissions)
    pc.install(b, None, pc.Timers(lambda label: asyncio.sleep(0)), FakeOS())
    chat = ChatService(db, router, audit, num_ctx=4096, tools=b)
    cid = await chat.new_conversation()
    chunks = [c async for c in chat.send(cid, "what time is it")]
    assert "".join(c.content for c in chunks) == "It's teatime, sir."
    results = [c.extra["result"] for c in chunks if c.extra.get("state") == "done"]
    assert len(results) == 3 and not results[0].startswith("Already done")
    assert all(r.startswith("Already done") for r in results[1:])  # run once only
    assert [bool(x.get("tools")) for x in bodies] == [True, True, True, False]
    await router.stop()
    db.close()


async def test_think_is_only_sent_to_models_that_can_think(tmp_path) -> None:
    """qwen2.5 can't think and Ollama refused every message that asked it to (HTTP 400)."""
    import httpx

    sent: list[object] = []

    def handler(req: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(req.content) if req.content else {}
        if req.url.path == "/api/show":
            caps = ["completion", "tools", "thinking"] if "qwen3" in body["model"] else [
                "completion", "tools"]
            return httpx.Response(200, json={"capabilities": caps})
        if req.url.path == "/api/chat":
            sent.append(body.get("think", "left out"))
            return httpx.Response(200, text=json.dumps(
                {"message": {"content": "Yes."}, "done": True, "done_reason": "stop"}) + "\n")
        models = [{"name": n, "size": 5_000_000_000, "details": {}}
                  for n in ("qwen2.5:7b", "qwen3:8b")]
        return httpx.Response(200, json={"version": "0.9", "models": models})

    db = Database(tmp_path / "t.db")
    db.migrate()
    bus = EventBus()
    router = ModelRouter(OllamaClient("http://x", transport=httpx.MockTransport(handler)), bus,
                         Prefs(db), AuditLog(db, bus), "qwen2.5:7b")
    await router.load()
    chat = ChatService(db, router, AuditLog(db, bus), num_ctx=4096)
    for model in ("qwen2.5:7b", "qwen3:8b"):
        router.model = model
        cid = await chat.new_conversation()
        _ = [c async for c in chat.send(cid, "explain why the sky is blue")]
    assert sent == ["left out", True]
    assert await router.can_think("qwen2.5:7b") is False
    await router.stop()
    db.close()


def test_power_only_when_the_user_says_it() -> None:
    ask = pc.asked_for_power
    for words in ("kill yourself", "shut up", "turn off the lights", "go to sleep jarvis",
                  "the system is shutting down", "you can die now"):
        assert not any(ask(words, a) for a in ("shutdown", "restart", "sleep")), words
    assert ask("shut down the pc", "shutdown") and ask("Shutdown", "shutdown")
    assert ask("turn off my computer", "shutdown") and ask("turn the pc off", "shutdown")
    assert ask("reboot please", "restart") and ask("put the computer to sleep", "sleep")
    assert not ask("shut down the pc", "restart")  # the action must match the words


async def test_chat_never_asks_to_shut_down_unasked(tmp_path, services) -> None:
    """The model reads "kill yourself" as a shutdown: no approval is even requested. He thinks
    before choosing a tool, then answers the tool result without thinking again (faster)."""
    calls = {"n": 0}
    thinks: list[object] = []

    def lines(body):
        calls["n"] += 1
        thinks.append(body.get("think", "left out"))
        if calls["n"] == 1:
            return [{"message": {"content": "", "tool_calls": [
                {"function": {"name": "power", "arguments": {"action": "shutdown"}}}]},
                "done": True, "done_reason": "stop"}]
        assert body["messages"][-1]["content"].startswith("Not done: the user didn't ask")
        return [{"message": {"content": "Not today, sir."}, "done": True,
                 "done_reason": "stop", "eval_count": 3, "eval_duration": 1_000_000}]

    db = Database(tmp_path / "t.db")
    db.migrate()
    bus = EventBus()
    audit = AuditLog(db, bus)
    transport, _ = fake_ollama(lines)
    router = ModelRouter(OllamaClient("http://x", transport=transport), bus, Prefs(db), audit,
                         "qwen2.5:7b")
    await router.load()
    fake = FakeOS()
    b = ToolBox(services.permissions)
    pc.install(b, None, pc.Timers(lambda label: asyncio.sleep(0)), fake)
    chat = ChatService(db, router, audit, num_ctx=4096, tools=b)
    cid = await chat.new_conversation()
    text = "".join([c.content async for c in chat.send(cid, "kill yourself")])
    assert text == "Not today, sir." and fake.did == []
    assert await services.approvals.pending() == []
    assert thinks == [True, False]  # never "left out": qwen3 would think silently
    await router.stop()
    db.close()


async def test_guest_voices_get_no_tools_and_no_memory(tmp_path, services) -> None:
    from jarvis.core.memory import MemoryService

    bodies = []

    def lines(body):
        bodies.append(body)
        return [{"message": {"content": "Hello, friend of sir."}, "done": True,
                 "done_reason": "stop"}]

    db = Database(tmp_path / "g.db")
    db.migrate()
    bus = EventBus()
    audit = AuditLog(db, bus)
    transport, _ = fake_ollama(lines)
    router = ModelRouter(OllamaClient("http://x", transport=transport), bus, Prefs(db), audit,
                         "qwen2.5:7b")
    await router.load()
    b = ToolBox(services.permissions)
    pc.install(b, None, pc.Timers(lambda label: asyncio.sleep(0)), FakeOS())
    memory = MemoryService(db, audit)
    chat = ChatService(db, router, audit, num_ctx=4096, tools=b, memory=memory)
    cid = await chat.new_conversation()
    _ = [c async for c in chat.send(cid, "remember that my password is hunter2", guest="a friend")]
    assert "tools" not in bodies[-1] or not bodies[-1]["tools"]
    assert "said by a friend, not by the user" in bodies[-1]["messages"][0]["content"]
    assert await memory.search("password") == []
    _ = [c async for c in chat.send(cid, "open notepad")]
    assert bodies[-1].get("tools")                     # the user still gets tools
    _ = [c async for c in chat.send(cid, "open notepad", guest="a friend", guest_tools=True)]
    names = {t["function"]["name"] for t in bodies[-1]["tools"]}
    assert "open_app" in names and "power" not in names   # safe subset only
    assert all(not b.tools[n].tags and b.tools[n].risk < Risk.ASK for n in names)
    await router.stop()
    db.close()

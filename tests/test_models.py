import json

import httpx
import pytest

from jarvis.core.actors import USER
from jarvis.core.event_bus import EventBus
from jarvis.core.prefs import Prefs
from jarvis.core.presence import Presence, PresenceChanged
from jarvis.db.database import Database
from jarvis.models.ollama import OllamaClient, OllamaError, OllamaUnavailable, parse_chunk
from jarvis.models.router import ModelRouter, ModelStatusChanged
from jarvis.security.audit import AuditLog
from jarvis.ui.main_window import MainWindow, model_chip
from jarvis.ui.pages.settings import SettingsPage

TAGS = {"models": [
    {"name": "qwen2.5:7b", "size": 4_683_087_332,
     "details": {"family": "qwen2", "parameter_size": "7.6B", "quantization_level": "Q4_K_M"}},
    {"name": "llama3.2:3b", "size": 2_000_000_000, "details": {}},
]}


def fake_ollama(chat_lines=None, fail=False):
    """An httpx transport that behaves like Ollama's API."""
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        if fail:
            raise httpx.ConnectError("refused", request=req)
        seen.append((req.url.path, json.loads(req.content) if req.content else None))
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.40.21"})
        if req.url.path == "/api/tags":
            return httpx.Response(200, json=TAGS)
        if req.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [
                {"name": "qwen2.5:7b", "size": 5_000_000_000, "size_vram": 5_000_000_000}]})
        if req.url.path == "/api/chat":
            body = json.loads(req.content)
            if body["model"] == "missing":
                return httpx.Response(404, json={"error": "model 'missing' not found"})
            lines = chat_lines or [
                {"message": {"content": "JARVIS "}, "done": False},
                {"message": {"content": "online."}, "done": False},
                {"message": {"content": ""}, "done": True, "done_reason": "stop",
                 "eval_count": 40, "eval_duration": 1_000_000_000,
                 "prompt_eval_count": 12},
            ]
            return httpx.Response(200, text="\n".join(json.dumps(x) for x in lines) + "\n")
        return httpx.Response(404, json={"error": "not found"})

    return httpx.MockTransport(handler), seen


def test_parse_chunk_tool_calls_and_errors():
    c = parse_chunk({"message": {"content": "", "tool_calls": [
        {"function": {"name": "ui.presence_mode", "arguments": {"mode": "hologram"}}},
        {"function": {"name": "x", "arguments": "{\"a\": 1}"}},
        {"function": {"name": "y", "arguments": "not json"}},
        {"function": {}},
    ]}, "done": False})
    assert [t.name for t in c.tool_calls] == ["ui.presence_mode", "x", "y"]
    assert c.tool_calls[1].arguments == {"a": 1}
    assert c.tool_calls[2].arguments == {"_raw": "not json"}
    done = parse_chunk({"done": True, "eval_count": 50, "eval_duration": 2_000_000_000})
    assert done.tokens_per_second == 25.0
    with pytest.raises(OllamaError):
        parse_chunk({"error": "boom"})


async def test_client_streams_and_lists():
    transport, seen = fake_ollama()
    client = OllamaClient("http://127.0.0.1:11434/", transport=transport)
    assert await client.version() == "0.40.21"
    models = await client.list_models()
    assert [m.name for m in models] == ["llama3.2:3b", "qwen2.5:7b"]
    assert models[1].quantization == "Q4_K_M"
    msgs = [{"role": "user", "content": "hi"}]
    chunks = [c async for c in client.chat_stream("qwen2.5:7b", msgs, tools=[{"type": "function"}])]
    assert "".join(c.content for c in chunks) == "JARVIS online."
    assert chunks[-1].done and chunks[-1].prompt_tokens == 12
    assert seen[-1][1]["stream"] is True and seen[-1][1]["tools"]
    with pytest.raises(OllamaError, match="not found"):
        [c async for c in client.chat_stream("missing", [])]
    await client.close()


async def test_client_unavailable():
    transport, _ = fake_ollama(fail=True)
    client = OllamaClient("http://127.0.0.1:1", transport=transport)
    with pytest.raises(OllamaUnavailable):
        await client.version()
    with pytest.raises(OllamaUnavailable):
        [c async for c in client.chat_stream("m", [])]
    await client.close()


@pytest.fixture
async def router_parts(tmp_path):
    db = Database(tmp_path / "m.db")
    db.migrate()
    bus = EventBus()
    yield db, bus, Prefs(db), AuditLog(db, bus)
    db.close()


async def test_router_status_switch_and_presence(router_parts):
    db, bus, prefs, audit = router_parts
    presence = Presence(bus)
    states, statuses = [], []

    async def on_p(e):
        states.append(e.state)

    async def on_s(e):
        statuses.append(e.status)

    bus.subscribe(PresenceChanged, on_p)
    bus.subscribe(ModelStatusChanged, on_s)
    transport, _ = fake_ollama()
    router = ModelRouter(OllamaClient("http://x", transport=transport), bus, prefs, audit,
                         "qwen2.5:7b", presence)
    await router.load()
    assert router.status.ready and router.status.version == "0.40.21" and len(statuses) == 1

    result = await router.test()
    assert result.reply == "JARVIS online." and result.tokens_per_s == 40.0
    assert states == ["thinking", "idle"]  # thinking only while really generating

    with pytest.raises(ValueError):
        await router.set_model(USER, "not-installed:1b")
    await router.set_model(USER, "llama3.2:3b")
    assert router.model == "llama3.2:3b" and await prefs.get("model.active") == "llama3.2:3b"
    assert (await audit.recent(1))[0].action == "model.switch"

    # a new router (next app start) remembers the choice
    router2 = ModelRouter(OllamaClient("http://x", transport=transport), bus, prefs, audit,
                          "qwen2.5:7b")
    await router2.load()
    assert router2.model == "llama3.2:3b"
    await router.stop()
    await router2.stop()


async def test_router_offline_and_not_installed(router_parts):
    _, bus, prefs, audit = router_parts
    transport, _ = fake_ollama(fail=True)
    router = ModelRouter(OllamaClient("http://x", transport=transport), bus, prefs, audit,
                         "qwen2.5:7b")
    await router.load()
    assert not router.status.online and router.status.error == "Ollama is not running"
    with pytest.raises(OllamaUnavailable):
        [c async for c in router.chat([{"role": "user", "content": "hi"}])]
    await router.stop()

    transport, _ = fake_ollama()
    router = ModelRouter(OllamaClient("http://x", transport=transport), bus, prefs, audit,
                         "phi4:14b")
    await router.load()
    assert router.status.online and not router.status.ready
    assert "not installed" in router.status.error
    await router.stop()


async def test_prefs_validate(router_parts):
    _, _, prefs, _ = router_parts
    assert await prefs.get("x.y", 5) == 5
    await prefs.set("x.y", {"a": [1, 2]})
    assert await prefs.get("x.y") == {"a": [1, 2]}
    for bad in ("", "Upper", "a b", "../x"):
        with pytest.raises(ValueError):
            await prefs.set(bad, 1)


async def test_settings_page_and_chip(services, qtbot):
    page = SettingsPage(services)
    qtbot.addWidget(page)
    await page.reload()
    st = services.models.status
    text, state = model_chip(services)
    if st.ready:
        assert state == "ok" and page.status.text().startswith("ACTIVE")
        assert any("●" in page.table.item(r, 0).text() for r in range(page.table.rowCount()))
    else:
        assert state in ("bad", "warn") and page.table.rowCount() >= 0
    window = MainWindow(services)
    qtbot.addWidget(window)
    assert window.model_chip.text() == text


async def test_live_ollama_answers(services):
    """Runs only when the real Ollama with the default model is up on this PC."""
    if not services.models.status.ready:
        pytest.skip("Ollama or the default model is not available here")
    result = await services.models.test()
    assert result.reply and result.total_s > 0

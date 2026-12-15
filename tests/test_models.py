import pytest

from fakes import fake_ollama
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
        assert state == "ok" and page.status.text().startswith("MAIN")
        assert any("[MAIN" in page.table.item(r, 0).text() for r in range(page.table.rowCount()))
    else:
        assert state in ("bad", "warn") and page.table.rowCount() >= 0
    window = MainWindow(services)
    qtbot.addWidget(window)
    assert window.model_chip.plain == text


async def test_live_ollama_answers(services):
    """Runs only when the real Ollama with the default model is up on this PC."""
    if not services.models.status.ready:
        pytest.skip("Ollama or the default model is not available here")
    result = await services.models.test()
    assert result.reply and result.total_s > 0


async def test_unload_frees_only_jarvis_own_models(router_parts):
    import httpx

    db, bus, prefs, audit = router_parts
    freed = []

    def handler(req):
        if req.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": "qwen3:8b"},
                                                        {"name": "someone-elses:7b"}]})
        if req.url.path == "/api/generate":
            body = __import__("json").loads(req.content)
            freed.append((body["model"], body["keep_alive"]))
            return httpx.Response(200, json={"done": True})
        return httpx.Response(404)
    router = ModelRouter(OllamaClient("http://x", transport=httpx.MockTransport(handler)), bus,
                         prefs, audit, "qwen3:8b")
    await router.unload({"qwen3:8b", "gemma4:e4b"})
    assert freed == [("qwen3:8b", "0")]          # another app's model stays loaded


async def test_ollama_down_is_started_once_and_waited_for(monkeypatch):
    from jarvis.models import router as R

    starts: list[int] = []
    r = R.ModelRouter.__new__(R.ModelRouter)
    r.status = R.ModelStatus(False, "m", False, error="down")
    r._started_at, r.start_wait_s = -1e9, 3.0

    def start() -> bool:
        starts.append(1)
        return True

    async def refresh():
        r.status = R.ModelStatus(len(starts) > 0, "m", True)
        return r.status

    r.starter, r.refresh = start, refresh  # type: ignore[method-assign]
    assert await r.wake() and len(starts) == 1
    r.status = R.ModelStatus(False, "m", False)
    assert not await r.wake() and len(starts) == 1     # not again within a minute
    r.starter = None
    r._started_at = -1e9
    assert not await r.wake()


def test_ollama_is_only_started_on_this_pc(monkeypatch):
    from jarvis.services import ollama_starter

    assert ollama_starter("http://localhost:11434") is None          # tests: switched off
    monkeypatch.delenv("JARVIS_NO_OLLAMA_START")
    assert ollama_starter("http://127.0.0.1:11434") is not None
    assert ollama_starter("http://192.168.1.20:11434") is None       # someone else's Ollama

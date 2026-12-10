"""Cloud brains (Claude, ChatGPT, DeepSeek...): the user's own key, nothing sent without one."""

import json

import httpx
import pytest

from jarvis.engine import BadRequest, Engine
from jarvis.models import cloud as cloudmod
from jarvis.models.cloud import (
    Cloud,
    CloudError,
    check_key,
    check_url,
    is_cloud,
    split_name,
    to_anthropic,
    to_openai,
)
from jarvis.models.ollama import ChatChunk, ToolCall


def test_names_keys_and_addresses_are_checked():
    assert is_cloud("cloud/claude/claude-opus-5-5") and not is_cloud("qwen3:8b")
    assert split_name("cloud/deepseek/deepseek-chat") == ("deepseek", "deepseek-chat")
    with pytest.raises(CloudError):
        split_name("cloud/nobody/x")
    assert check_key("  sk-abc12345  ") == "sk-abc12345"
    for bad in ("short", "has space in it", "x" * 400, "two\nlines123"):
        with pytest.raises(ValueError):
            check_key(bad)
    assert check_url("https://openrouter.ai/api/v1/") == "https://openrouter.ai/api/v1"
    assert check_url("http://localhost:1234/v1") == "http://localhost:1234/v1"
    for bad in ("http://evil.example.com", "ftp://x", "https://x.com/a b"):
        with pytest.raises(ValueError):
            check_url(bad)


def test_keys_live_only_in_env_and_can_be_removed(tmp_path):
    env = tmp_path / ".env"
    env.write_text("OTHER=1\n")
    c = Cloud(env)
    assert not c.configured("claude") and not c.available("cloud/claude/claude-opus-5-5")
    c.set_key("claude", "sk-ant-test-123456")
    assert c.configured("claude") and c.available("cloud/claude/claude-opus-5-5")
    assert all("sk-ant" not in json.dumps(r) for r in c.status())  # never shown back
    c.set_key("custom", "key-123456789", "https://example.org/v1")
    assert c.base_url("custom") == "https://example.org/v1"
    c.set_key("claude", None)
    assert not c.configured("claude") and "OTHER=1" in env.read_text()


def test_claude_messages_pair_every_tool_call_with_a_result():
    msgs = [
        {"role": "system", "content": "You are JARVIS."},
        {"role": "assistant", "content": "Hello sir."},  # a greeting first: Claude needs user
        {"role": "user", "content": "weather and time?"},
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "weather", "arguments": {"city": "Leeds"}}},
            {"function": {"name": "clock", "arguments": {}}}]},
        {"role": "tool", "content": "rain", "tool_name": "weather"},
        # only one result: JARVIS skipped the second call
        {"role": "user", "content": "thanks", "images": ["aGk="]},
    ]
    system, out = to_anthropic(msgs)
    assert system == "You are JARVIS."
    assert out[0]["role"] == "user"
    use = next(m for m in out if m["role"] == "assistant" and isinstance(m["content"], list))
    ids = [b["id"] for b in use["content"] if b["type"] == "tool_use"]
    results = next(m for m in out if isinstance(m["content"], list)
                   and m["content"][0].get("type") == "tool_result")["content"]
    assert [r["tool_use_id"] for r in results] == ids
    assert results[0]["content"] == "rain" and "not run" in results[1]["content"]
    assert out[-1]["content"][0]["type"] == "image"


def test_claudes_own_turn_goes_back_exactly_as_it_came():
    raw = [{"type": "thinking", "thinking": "", "signature": "sig"},
           {"type": "tool_use", "id": "toolu_1", "name": "clock", "input": {}}]
    _, out = to_anthropic([{"role": "user", "content": "time?"},
                           {"role": "assistant", "content": "", "_raw": raw,
                            "tool_calls": [{"function": {"name": "clock", "arguments": {}}}]},
                           {"role": "tool", "content": "12:00"}])
    assert out[1]["content"] is raw
    assert out[2]["content"][0]["tool_use_id"] == "toolu_1"


def test_openai_messages_pair_every_tool_call_with_a_result():
    out = to_openai([{"role": "system", "content": "sys"},
                     {"role": "user", "content": "hi"},
                     {"role": "assistant", "content": "", "tool_calls": [
                         {"function": {"name": "a", "arguments": {"x": 1}}},
                         {"function": {"name": "b", "arguments": {}}}]},
                     {"role": "tool", "content": "done"}])
    calls = out[2]["tool_calls"]
    assert json.loads(calls[0]["function"]["arguments"]) == {"x": 1}
    assert [m["tool_call_id"] for m in out[3:]] == [c["id"] for c in calls]
    assert "not run" in out[4]["content"]


async def test_openai_compatible_streaming_text_and_tool_calls(tmp_path, monkeypatch):
    sent = {}

    def handler(request):
        sent["auth"] = request.headers["authorization"]
        sent["body"] = json.loads(request.content)
        events = [
            {"choices": [{"delta": {"content": "Hel"}}]},
            {"choices": [{"delta": {"content": "lo"}}]},
            {"choices": [{"delta": {"tool_calls": [
                {"index": 0, "function": {"name": "clock", "arguments": '{"tz":'}}]}}]},
            {"choices": [{"delta": {"tool_calls": [
                {"index": 0, "function": {"arguments": '"UTC"}'}}]},
                "finish_reason": "tool_calls"}]},
        ]
        text = "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"
        return httpx.Response(200, text=text)

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    c = Cloud(tmp_path / ".env")
    c.set_key("deepseek", "sk-deepseek-123")
    chunks = [x async for x in c.chat("cloud/deepseek/deepseek-chat",
                                      [{"role": "user", "content": "hi"}],
                                      tools=[{"type": "function", "function": {"name": "clock"}}])]
    assert "".join(x.content for x in chunks) == "Hello"
    assert chunks[-1].done and chunks[-1].tool_calls == (ToolCall("clock", {"tz": "UTC"}),)
    assert sent["auth"] == "Bearer sk-deepseek-123" and sent["body"]["model"] == "deepseek-chat"


async def test_a_bad_key_gives_plain_words_never_the_key(tmp_path, monkeypatch):
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(
        transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"error": "no"})), **kw))
    c = Cloud(tmp_path / ".env")
    c.set_key("openai", "sk-secret-999999")
    with pytest.raises(CloudError) as e:
        [x async for x in c.chat("cloud/openai/gpt-x", [{"role": "user", "content": "hi"}])]
    assert "API key" in str(e.value) and "sk-secret" not in str(e.value)
    with pytest.raises(CloudError):  # not set up at all: nothing is sent
        [x async for x in c.chat("cloud/claude/claude-opus-5-5", [])]


async def test_router_sends_cloud_brains_to_the_cloud(services, monkeypatch):
    r = services.models
    seen = {}

    async def fake_chat(self, name, messages, tools=None, think=False):
        seen["name"] = name
        yield ChatChunk(content="from the cloud", done=True)

    monkeypatch.setattr(Cloud, "chat", fake_chat)
    with pytest.raises(ValueError):  # no key yet: can't be picked
        await r.set_model(_user(), "cloud/claude/claude-opus-5-5")
    r.cloud.set_key("claude", "sk-ant-test-123456")
    await r.set_model(_user(), "cloud/claude/claude-opus-5-5")
    assert r.status.ready and r.status.version == "cloud"
    out = [c async for c in r.chat([{"role": "user", "content": "hi"}])]
    assert out[0].content == "from the cloud" and seen["name"] == "cloud/claude/claude-opus-5-5"


def _user():
    from jarvis.core.actors import USER

    return USER


async def test_engine_keeps_a_key_only_when_the_company_accepts_it(services, monkeypatch):
    import io

    e = Engine(services, io.StringIO())

    async def models(self, provider):
        if self.key(provider) == "sk-bad-1234567":
            raise CloudError("Claude didn't accept the API key.")
        return ["claude-haiku-5-5", "claude-opus-5-5"]

    monkeypatch.setattr(Cloud, "models", models)
    with pytest.raises(BadRequest):
        await e.cloud_set_key({"provider": "claude", "key": "sk-bad-1234567"})
    assert not services.models.cloud.configured("claude")
    st = await e.cloud_set_key({"provider": "claude", "key": "sk-good-1234567"})
    claude = next(p for p in st["providers"] if p["id"] == "claude")
    assert claude["configured"] and claude["models"][0] == "cloud/claude/claude-opus-5-5"
    assert "sk-good" not in json.dumps(st) and "own account" in st["notice"]
    assert "cloud/claude/claude-opus-5-5" in (await e.models_list({}))["cloud"]
    with pytest.raises(BadRequest):  # a failed retry keeps the key that worked
        await e.cloud_set_key({"provider": "claude", "key": "sk-bad-1234567"})
    assert services.models.cloud.key("claude") == "sk-good-1234567"
    rows = [await services.audit.recent(20)] if hasattr(services.audit, "recent") else []
    assert all("sk-good" not in json.dumps(str(r)) for r in rows)
    await e.cloud_remove({"provider": "claude"})
    assert not services.models.cloud.configured("claude")


def test_module_never_logs_keys():
    import inspect

    src = inspect.getsource(cloudmod)
    assert "log.info(" not in src and "print(" not in src

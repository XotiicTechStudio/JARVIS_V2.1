"""Cloud brains: Claude, ChatGPT, DeepSeek or any OpenAI-compatible service, as optional brains.

Each person uses their OWN account and pays the company directly: they paste their own API key
in Settings (saved in .env, never shown again, never logged, never in the installer). Nothing is
sent anywhere until a key is added AND a cloud brain is picked for a job. Permissions don't change:
every tool call still goes through JARVIS's permission checks and approvals on this PC.

A cloud brain's name is "cloud/<provider>/<model>", e.g. "cloud/claude/claude-opus-5-5".
Messages arrive in JARVIS's (Ollama-style) format and are converted for each company here.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jarvis.models.ollama import ChatChunk, OllamaError, ToolCall

log = logging.getLogger(__name__)

PREFIX = "cloud/"
CLAUDE_DEFAULT = "claude-opus-5-5"
# Claude models that take server-side refusal fallbacks ("default" routing)
_FALLBACK_MODELS = ("claude-fable-5", "claude-opus-5", "claude-sonnet-5-5")


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    key_env: str
    base_url: str          # OpenAI-compatible ones ("" for Claude)
    key_page: str
    note: str


PROVIDERS: dict[str, Provider] = {p.id: p for p in (
    Provider("claude", "Claude (Anthropic)", "ANTHROPIC_API_KEY", "",
             "https://platform.claude.com",
             "Needs a Claude API account (pay per use). A Claude Pro/Max chat plan doesn't "
             "include the API."),
    Provider("openai", "ChatGPT (OpenAI)", "OPENAI_API_KEY", "https://api.openai.com/v1",
             "https://platform.openai.com/api-keys",
             "Needs an OpenAI API account (pay per use). ChatGPT Plus doesn't include the API."),
    Provider("deepseek", "DeepSeek", "DEEPSEEK_API_KEY", "https://api.deepseek.com",
             "https://platform.deepseek.com/api_keys",
             "Needs a DeepSeek API account with credit."),
    Provider("custom", "Other (OpenAI-compatible)", "JARVIS_CUSTOM_AI_KEY", "",
             "",
             "Any service with an OpenAI-compatible API (OpenRouter, Groq, Gemini, Grok, "
             "LM Studio...). Give its base URL and key."),
)}
CUSTOM_URL_ENV = "JARVIS_CUSTOM_AI_URL"


class CloudError(OllamaError):
    """A cloud brain failed, in words the user can act on (never contains the key)."""


def is_cloud(name: str | None) -> bool:
    return bool(name) and str(name).startswith(PREFIX)


def split_name(name: str) -> tuple[str, str]:
    rest = name[len(PREFIX):]
    provider, _, model = rest.partition("/")
    if provider not in PROVIDERS or not model:
        raise CloudError(f"{name!r} isn't a cloud brain name")
    return provider, model


def check_key(key: str) -> str:
    key = key.strip()
    if not 8 <= len(key) <= 300 or re.search(r"\s", key):
        raise ValueError("That doesn't look like an API key (one line, no spaces).")
    return key


def check_url(url: str) -> str:
    url = url.strip().rstrip("/")
    if not re.fullmatch(r"https://[A-Za-z0-9.\-]+(:\d+)?(/[\w.\-/]*)?", url) and not \
            re.fullmatch(r"http://(localhost|127\.0\.0\.1)(:\d+)?(/[\w.\-/]*)?", url):
        raise ValueError("The address must start with https:// (or http://localhost for a "
                         "program on this PC).")
    return url


class Cloud:
    """Keys (from .env), model lists and streaming chat for every cloud provider."""

    def __init__(self, env_path: Path) -> None:
        self.env_path = env_path

    def _env(self) -> dict[str, str]:
        from jarvis.link import read_env

        return read_env(self.env_path)

    def key(self, provider: str) -> str:
        return self._env().get(PROVIDERS[provider].key_env, "")

    def base_url(self, provider: str) -> str:
        p = PROVIDERS[provider]
        return self._env().get(CUSTOM_URL_ENV, "") if provider == "custom" else p.base_url

    def configured(self, provider: str) -> bool:
        return bool(self.key(provider)) and (provider != "custom" or bool(self.base_url("custom")))

    def available(self, name: str) -> bool:
        try:
            return self.configured(split_name(name)[0])
        except CloudError:
            return False

    def status(self) -> list[dict[str, Any]]:
        env = self._env()
        return [{"id": p.id, "label": p.label, "configured": bool(env.get(p.key_env)),
                 "key_page": p.key_page, "note": p.note,
                 "base_url": env.get(CUSTOM_URL_ENV, "") if p.id == "custom" else p.base_url}
                for p in PROVIDERS.values()]

    def set_key(self, provider: str, key: str | None, base_url: str | None = None) -> None:
        """Saves (or with None, removes) a provider's key in .env."""
        from jarvis.config.envfile import set_values

        p = PROVIDERS.get(provider)
        if p is None:
            raise ValueError("Unknown cloud provider.")
        values: dict[str, str | None] = {p.key_env: None if key is None else check_key(key)}
        if provider == "custom":
            values[CUSTOM_URL_ENV] = None if key is None else check_url(base_url or "")
        set_values(self.env_path, values)

    # --- model lists (asked from the company, never guessed) --------------------------------
    async def models(self, provider: str) -> list[str]:
        if not self.configured(provider):
            return []
        if provider == "claude":
            import anthropic

            client = anthropic.AsyncAnthropic(api_key=self.key("claude"), max_retries=1,
                                              timeout=20)
            try:
                ids = [m.id async for m in client.models.list()]
            except anthropic.AuthenticationError:
                raise CloudError("Claude didn't accept the API key.") from None
            except anthropic.APIError as e:
                raise CloudError(f"Couldn't get Claude's models ({_short(e)}).") from None
            return [i for i in ids if i.startswith("claude")]
        import httpx

        try:
            async with httpx.AsyncClient(timeout=20) as c:
                r = await c.get(f"{self.base_url(provider)}/models",
                                headers={"Authorization": f"Bearer {self.key(provider)}"})
        except httpx.HTTPError:
            raise CloudError(f"Couldn't reach {PROVIDERS[provider].label}.") from None
        if r.status_code in (401, 403):
            raise CloudError(f"{PROVIDERS[provider].label} didn't accept the API key.")
        if r.status_code != 200:
            raise CloudError(f"{PROVIDERS[provider].label} answered {r.status_code}.")
        ids = sorted(str(m.get("id")) for m in r.json().get("data") or [] if m.get("id"))
        if provider == "openai":  # chat models only (not images, audio, embeddings...)
            ids = [i for i in ids if re.match(r"(gpt|o\d|chatgpt)", i)
                   and not re.search(r"(audio|realtime|tts|transcribe|image|embedding|search)", i)]
        return ids

    # --- chat --------------------------------------------------------------------------------
    async def chat(self, name: str, messages: list[dict[str, Any]],
                   tools: list[dict[str, Any]] | None = None,
                   think: bool | None = False) -> AsyncIterator[ChatChunk]:
        provider, model = split_name(name)
        if not self.configured(provider):
            raise CloudError(f"{PROVIDERS[provider].label} isn't set up: add your API key in "
                             "Settings > Cloud brains.")
        if provider == "claude":
            async for c in self._claude(model, messages, tools, think):
                yield c
        else:
            async for c in self._openai(provider, model, messages, tools):
                yield c

    async def _claude(self, model: str, messages: list[dict[str, Any]],
                      tools: list[dict[str, Any]] | None,
                      think: bool | None) -> AsyncIterator[ChatChunk]:
        import anthropic

        client = anthropic.AsyncAnthropic(api_key=self.key("claude"), max_retries=2)
        system, msgs = to_anthropic(messages)
        kw: dict[str, Any] = {"model": model, "max_tokens": 64000, "messages": msgs}
        if system:
            kw["system"] = system
        if tools:
            kw["tools"] = [{"name": t["function"]["name"],
                            "description": t["function"].get("description", ""),
                            "input_schema": t["function"].get("parameters")
                            or {"type": "object", "properties": {}},
                            "eager_input_streaming": True}
                           for t in tools if isinstance(t.get("function"), dict)]
        if not model.startswith(("claude-haiku-4", "claude-3", "claude-sonnet-4-5")):
            # quick spoken replies: low effort; hard ones: high (thinking is adaptive)
            kw["output_config"] = {"effort": {False: "low", None: "medium"}.get(think, "high")}
        if model.startswith(_FALLBACK_MODELS):  # a declined request is re-run on a fallback
            kw["betas"] = ["server-side-fallback-2026-07-01"]
            kw["fallbacks"] = "default"
        start = time.monotonic()
        said = False
        for attempt in range(3):
            try:
                async with client.beta.messages.stream(**kw) as stream:
                    async for event in stream:
                        if event.type == "text" and event.text:
                            said = True
                            yield ChatChunk(content=event.text)
                    final = await stream.get_final_message()
                break
            except ValueError:  # tool input JSON it couldn't parse at all: ask again
                if attempt == 2 or said:
                    raise CloudError("Claude sent a tool call that couldn't be read.") from None
            except anthropic.AuthenticationError:
                raise CloudError("Claude didn't accept the API key. Check it in Settings > "
                                 "Cloud brains.") from None
            except anthropic.PermissionDeniedError:
                raise CloudError("Your Claude account can't use that model.") from None
            except anthropic.NotFoundError:
                raise CloudError(f"Claude has no model called {model}.") from None
            except anthropic.RateLimitError:
                raise CloudError("Claude is rate-limiting your account; try again in a "
                                 "minute.") from None
            except anthropic.APIStatusError as e:
                raise CloudError(f"Claude: {_short(e)}") from None
            except anthropic.APIConnectionError:
                raise CloudError("Couldn't reach Claude (internet?).") from None
        stop = str(final.stop_reason or "")
        calls: list[ToolCall] = []
        if stop == "refusal":
            if not said:
                yield ChatChunk(content="Claude declined to answer that.")
        elif not (stop == "max_tokens"):  # a truncated tool input is never run
            for b in final.content:
                if b.type == "tool_use" and isinstance(b.input, dict):
                    calls.append(ToolCall(str(b.name), dict(b.input)))
        raw = final.to_dict().get("content", [])
        yield ChatChunk(tool_calls=tuple(calls), done=True, done_reason=stop,
                        prompt_tokens=int(final.usage.input_tokens or 0),
                        eval_tokens=int(final.usage.output_tokens or 0),
                        eval_seconds=time.monotonic() - start,
                        extra={"raw_content": raw} if calls else {})

    async def _openai(self, provider: str, model: str, messages: list[dict[str, Any]],
                      tools: list[dict[str, Any]] | None) -> AsyncIterator[ChatChunk]:
        import httpx

        label = PROVIDERS[provider].label
        body: dict[str, Any] = {"model": model, "messages": to_openai(messages), "stream": True}
        if tools:
            body["tools"] = tools  # JARVIS's tool format is already OpenAI's
        start = time.monotonic()
        parts: dict[int, list[str]] = {}  # tool call index -> [name, args text]
        finish = ""
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(300, connect=20)) as c, \
                    c.stream("POST", f"{self.base_url(provider)}/chat/completions", json=body,
                             headers={"Authorization": f"Bearer {self.key(provider)}"}) as r:
                if r.status_code != 200:
                    text = (await r.aread()).decode("utf-8", "replace")
                    raise CloudError(_http_error(label, r.status_code, text))
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        d = json.loads(data)
                    except ValueError:
                        continue
                    for ch in d.get("choices") or []:
                        delta = ch.get("delta") or {}
                        if delta.get("content"):
                            yield ChatChunk(content=str(delta["content"]))
                        for tc in delta.get("tool_calls") or []:
                            slot = parts.setdefault(int(tc.get("index", 0)), ["", ""])
                            fn = tc.get("function") or {}
                            slot[0] += fn.get("name") or ""
                            slot[1] += fn.get("arguments") or ""
                        finish = ch.get("finish_reason") or finish
        except httpx.HTTPError:
            raise CloudError(f"Couldn't reach {label} (internet?).") from None
        calls = []
        for _, (fname, args) in sorted(parts.items()):
            try:
                parsed = json.loads(args) if args.strip() else {}
            except ValueError:
                parsed = {"_raw": args}
            if fname:
                calls.append(ToolCall(fname, parsed if isinstance(parsed, dict) else {}))
        yield ChatChunk(tool_calls=tuple(calls), done=True, done_reason=finish,
                        eval_seconds=time.monotonic() - start)


# --- message conversion --------------------------------------------------------------------
def to_anthropic(messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """JARVIS's messages -> (system text, Claude messages). Tool calls get ids so each result
    is matched to its call; a turn Claude itself wrote is sent back exactly as it came."""
    system: list[str] = []
    out: list[dict[str, Any]] = []
    pending: list[str] = []

    def unanswered() -> None:  # every tool call needs a result, even ones JARVIS skipped
        while pending:
            add_result(pending.pop(0), "(not run: too many tools at once)")

    def add_result(tid: str, text: str) -> None:
        block = {"type": "tool_result", "tool_use_id": tid, "content": text}
        last = out[-1] if out else None
        if last and last["role"] == "user" and isinstance(last["content"], list) \
                and last["content"] and last["content"][0].get("type") == "tool_result":
            last["content"].append(block)
        else:
            out.append({"role": "user", "content": [block]})

    for m in messages:
        role, content = m.get("role"), str(m.get("content") or "")
        if role != "tool":
            unanswered()
        if role == "system":
            if content:
                system.append(content)
        elif role == "tool":
            if pending:
                add_result(pending.pop(0), content or "(no output)")
            else:
                out.append({"role": "user", "content": f"[tool result] {content}"})
        elif role == "assistant":
            raw = m.get("_raw")
            if isinstance(raw, list) and raw:
                out.append({"role": "assistant", "content": raw})
                pending = [str(b["id"]) for b in raw if b.get("type") == "tool_use"]
                continue
            calls = m.get("tool_calls") or []
            blocks: list[dict[str, Any]] = [{"type": "text", "text": content}] if content else []
            pending = []
            for i, c in enumerate(calls):
                fn = c.get("function") or {}
                tid = f"toolu_jv{len(out)}_{i}"
                args = fn.get("arguments")
                blocks.append({"type": "tool_use", "id": tid, "name": str(fn.get("name", "")),
                               "input": args if isinstance(args, dict) else {}})
                pending.append(tid)
            if blocks:
                out.append({"role": "assistant", "content": blocks if calls else content})
        else:
            images = m.get("images") or []
            if images:
                out.append({"role": "user", "content": [
                    *({"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                   "data": b}} for b in images),
                    {"type": "text", "text": content or "(picture)"}]})
            elif content:
                out.append({"role": "user", "content": content})
    unanswered()
    if out and out[0]["role"] != "user":
        out.insert(0, {"role": "user", "content": "(the conversation so far)"})
    return "\n\n".join(system), out


def to_openai(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    pending: list[str] = []
    def unanswered() -> None:
        while pending:
            out.append({"role": "tool", "tool_call_id": pending.pop(0),
                        "content": "(not run: too many tools at once)"})

    for m in messages:
        role, content = m.get("role"), str(m.get("content") or "")
        if role != "tool":
            unanswered()
        if role == "tool":
            if pending:
                out.append({"role": "tool", "tool_call_id": pending.pop(0),
                            "content": content or "(no output)"})
            else:
                out.append({"role": "user", "content": f"[tool result] {content}"})
        elif role == "assistant":
            calls = m.get("tool_calls") or []
            pending = []
            msg: dict[str, Any] = {"role": "assistant", "content": content or None}
            if calls:
                msg["tool_calls"] = []
                for i, c in enumerate(calls):
                    fn = c.get("function") or {}
                    tid = f"call_{len(out)}_{i}"
                    pending.append(tid)
                    args = fn.get("arguments")
                    msg["tool_calls"].append({"id": tid, "type": "function", "function": {
                        "name": str(fn.get("name", "")),
                        "arguments": json.dumps(args if isinstance(args, dict) else {})}})
            if content or calls:
                out.append(msg)
        elif role == "system":
            out.append({"role": "system", "content": content})
        else:
            images = m.get("images") or []
            if images:
                out.append({"role": "user", "content": [
                    *({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b}"}}
                      for b in images),
                    {"type": "text", "text": content or "(picture)"}]})
            else:
                out.append({"role": "user", "content": content})
    unanswered()
    return out


def _short(e: Exception) -> str:
    msg = getattr(e, "message", "") or str(e)
    return re.sub(r"\s+", " ", str(msg))[:160]


def _http_error(label: str, status: int, text: str) -> str:
    try:
        err = json.loads(text).get("error")
        msg = err.get("message") if isinstance(err, dict) else str(err or "")
    except (ValueError, AttributeError):
        msg = ""
    if status in (401, 403):
        return f"{label} didn't accept the API key. Check it in Settings > Cloud brains."
    if status == 402 or "balance" in (msg or "").lower() or "quota" in (msg or "").lower():
        return f"Your {label} account is out of credit."
    if status == 429:
        return f"{label} is rate-limiting your account; try again in a minute."
    if status == 404:
        return f"{label} doesn't have that model."
    detail = re.sub(r"\s+", " ", msg or "")[:160]
    return f"{label}: {status} {detail}".strip()

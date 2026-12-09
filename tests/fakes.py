"""Fake Ollama HTTP API for tests (an httpx MockTransport)."""

import json

import httpx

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
            if callable(chat_lines):
                lines = chat_lines(body)
            else:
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

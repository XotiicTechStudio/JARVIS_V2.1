"""Models the agents think with. Local Ollama first (free); nothing is sent anywhere else."""

from __future__ import annotations

import os
from typing import Protocol

import aiohttp


class ModelError(RuntimeError):
    pass


class Model(Protocol):
    name: str

    async def complete(self, messages: list[dict[str, str]]) -> str:
        """The reply text, or ModelError (unreachable, missing model, bad reply)."""
        ...


def estimate_tokens(text: str) -> int:
    """A rough count (about 4 characters per token) for budgets; not a billing number."""
    return max(1, len(text) // 4)


class OllamaModel:
    """A model on this PC's Ollama (http://127.0.0.1:11434 or $OLLAMA_HOST)."""

    def __init__(self, name: str, host: str | None = None, timeout_s: float = 180) -> None:
        self.name = name
        self.host = (host or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
        if not self.host.startswith("http"):
            self.host = "http://" + self.host
        self.timeout = aiohttp.ClientTimeout(total=timeout_s)

    async def complete(self, messages: list[dict[str, str]]) -> str:
        body = {"model": self.name, "messages": messages, "stream": False,
                "options": {"temperature": 0.3}}
        try:
            async with aiohttp.ClientSession(timeout=self.timeout) as s, \
                    s.post(self.host + "/api/chat", json=body) as r:
                if r.status == 404:
                    raise ModelError(f"model {self.name} is not downloaded in Ollama")
                if r.status != 200:
                    raise ModelError(f"Ollama answered {r.status}")
                data = await r.json()
        except (aiohttp.ClientError, TimeoutError) as e:
            raise ModelError(f"Ollama isn't reachable at {self.host} ({type(e).__name__})") from e
        text = ((data or {}).get("message") or {}).get("content")
        if not isinstance(text, str):
            raise ModelError("Ollama sent no reply text")
        return text


async def local_models(host: str | None = None) -> list[str]:
    """Models downloaded in Ollama ([] when it isn't running)."""
    base = (host or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3)) as s, \
                s.get(base + "/api/tags") as r:
            data = await r.json()
    except (aiohttp.ClientError, TimeoutError, ValueError):
        return []
    return [m.get("name", "") for m in data.get("models", []) if isinstance(m, dict)]

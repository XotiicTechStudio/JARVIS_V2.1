"""What the call sees in its text chat (Discord bots can't share their screen):

- a live status card, one message edited in place: listening, thinking about whose question,
  searching the web for what, answering whom;
- searches and plans posted after the answer, with the asker @mentioned, so the links and
  steps aren't lost when he only says them out loud.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

log = logging.getLogger("jarvis.discord.live")

EDIT_EVERY_S = 1.5      # Discord limits edits; a calmer card is easier to read anyway
WEB_TOOLS = ("web_search", "read_webpage", "open_website", "browser_search")
_PLAN_ASK = re.compile(r"\b(plan|steps?|list|schedule|recipe|guide|how (do|to|can) i|"
                       r"search|look (it |that )?up|find|links?|sources?)\b", re.I)
_LIST_LINE = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+\S", re.M)
_URL = re.compile(r"https?://[^\s)>\]]+")


def tool_words(tool: str, args: dict[str, Any]) -> str:
    a = str(args.get("query") or args.get("url") or "")[:80]
    return {"web_search": f"Searching the web: {a}", "read_webpage": f"Reading {a}",
            "open_website": f"Opening {a}", "browser_search": f"Searching: {a}",
            "recall": "Checking his memory"}.get(tool, f"Using {tool.replace('_', ' ')}")


def should_post(request: str, answer: str, tools: list[str]) -> bool:
    """Post it in the chat when it's worth keeping: he searched or read the web, the person
    asked for a plan/steps/links, or the answer is a list."""
    if not answer.strip():
        return False
    if any(t in WEB_TOOLS for t in tools):
        return True
    if _PLAN_ASK.search(request):
        return True
    return len(_LIST_LINE.findall(answer)) >= 3


def sources(results: list[str], limit: int = 5) -> list[str]:
    """Links from the web tools' real results (never invented), first ones first."""
    seen: list[str] = []
    for r in results:
        for u in _URL.findall(r):
            u = u.rstrip(".,;")
            if u not in seen and "duckduckgo.com" not in u:
                seen.append(u)
    return seen[:limit]


def post_text(uid: int, name: str, request: str, answer: str, links: list[str]) -> str:
    out = f"<@{uid}> asked: “{request.strip()[:300]}”\n\n{answer.strip()}"
    if links:
        out += "\n\n**Sources**\n" + "\n".join(f"<{u}>" for u in links)
    return out


class LiveCard:
    """One status message in the call's text chat, edited at most every EDIT_EVERY_S."""

    def __init__(self, send: Callable[[str], Awaitable[Any]]) -> None:
        self._send = send            # posts a new message and returns it (has .edit)
        self.msg: Any = None
        self.text = ""
        self._want = ""
        self._last = 0.0
        self._task: asyncio.Task[None] | None = None

    def show(self, text: str) -> None:
        """Ask for the card to say this (coalesced: only the latest text is written)."""
        self._want = text
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._flush())

    async def _flush(self) -> None:
        while self._want != self.text:
            wait = EDIT_EVERY_S - (time.monotonic() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            text = self._want
            try:
                if self.msg is None:
                    self.msg = await self._send(text)
                else:
                    await self.msg.edit(content=text)
            except Exception:  # a card that can't be written must never stop the call
                log.info("status card couldn't be updated", exc_info=True)
                return
            self.text, self._last = text, time.monotonic()

    async def close(self, text: str = "📴 JARVIS left the call.") -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
        if self.msg is not None:
            with contextlib.suppress(Exception):
                await self.msg.edit(content=text)
        self.msg, self.text, self._want = None, "", ""


def card(state: str, who: str = "", what: str = "") -> str:
    head = "🔴 **JARVIS · live**"
    line = {"listening": "👂 Listening. Say “Jarvis” to talk to me.",
            "thinking": f"🤔 Thinking about **{who}**'s question: “{what[:120]}”",
            "tool": f"🔎 {what} (for **{who}**)",
            "answering": f"🗣️ Answering **{who}**",
            "speaking": f"🗣️ Talking to **{who}**" if who else "🗣️ Talking"}.get(state, state)
    return f"{head}\n{line}"

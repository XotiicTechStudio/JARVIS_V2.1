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

EDIT_EVERY_S = 1.1      # Discord allows 5 edits per 5 s: fast but never rate-limited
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
    """One status message in the call's text chat, edited at most every EDIT_EVERY_S. The
    payload is whatever send/edit take (text, or text plus an embed); only the latest is
    written."""

    def __init__(self, send: Callable[[Any], Awaitable[Any]],
                 edit: Callable[[Any, Any], Awaitable[Any]] | None = None) -> None:
        self._send = send            # posts a new message and returns it
        self._edit = edit or (lambda msg, p: msg.edit(content=p))
        self.msg: Any = None
        self.text: Any = ""
        self._want: Any = ""
        self._last = 0.0
        self._task: asyncio.Task[None] | None = None

    def show(self, payload: Any) -> None:
        """Ask for the card to show this (coalesced: only the latest is written)."""
        self._want = payload
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._flush())

    async def _flush(self) -> None:
        while self._want != self.text:
            wait = EDIT_EVERY_S - (time.monotonic() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            payload = self._want
            try:
                if self.msg is None:
                    self.msg = await self._send(payload)
                else:
                    await self._edit(self.msg, payload)
            except Exception:  # a card that can't be written must never stop the call
                log.info("status card couldn't be updated", exc_info=True)
                return
            self.text, self._last = payload, time.monotonic()

    async def close(self, payload: Any = "📴 JARVIS left the call.") -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
        if self.msg is not None:
            with contextlib.suppress(Exception):
                await self._edit(self.msg, payload)
        self.msg, self.text, self._want = None, "", ""


def card(state: str, who: str = "", what: str = "") -> str:
    head = "🔴 **JARVIS · live**"
    return f"{head}\n{state_line(state, who, what)}"


def state_line(state: str, who: str = "", what: str = "") -> str:
    return {"listening": "👂 Listening. Say “Jarvis” to talk to me.",
            "hearing": f"👂 Heard **{who}**: listening…",
            "thinking": f"🤔 Thinking about **{who}**'s question: “{what[:120]}”",
            "tool": f"🔎 {what} (for **{who}**)",
            "answering": f"🗣️ Answering **{who}**",
            "speaking": f"🗣️ Talking to **{who}**" if who else "🗣️ Talking"}.get(state, state)


COLORS = {"listening": 0x38B6FF, "hearing": 0xFFC83D, "thinking": 0xA66BFF, "tool": 0xFF8A3D,
          "answering": 0x2EE08A, "speaking": 0x2EE08A}
ICONS = {"hearing": "👂", "thinking": "🤔", "tool": "🔎", "answering": "🗣️", "speaking": "🗣️",
         "posted": "📌", "cut": "✋", "listening": "👂"}
SPIN = "◐◓◑◒"


class LivePanel:
    """The live panel's state: what he is doing, who he heard and what they said, who he is
    talking to, who is in the call and a short timeline. render() gives the Discord message."""

    def __init__(self, members: Callable[[], list[str]] = list,
                 clock: Callable[[], float] = time.time) -> None:
        self.members, self.clock = members, clock
        self.state, self.who, self.what = "listening", "", ""
        self.heard_name, self.heard_text, self.heard_at = "", "", 0.0
        self.timeline: list[tuple[float, str]] = []
        self.frame = 0

    def set(self, state: str, who: str = "", what: str = "") -> None:
        changed = (state, who, what) != (self.state, self.who, self.what)
        self.state, self.who, self.what = state, who, what
        if changed and state != "listening":
            self.log(ICONS.get(state, "•") + " " + state_line(state, who, what).split(" ", 1)[-1])

    def heard(self, name: str, text: str) -> None:
        self.heard_name, self.heard_text, self.heard_at = name, text, self.clock()

    def log(self, line: str) -> None:
        self.timeline.append((self.clock(), line[:140]))
        del self.timeline[:-6]

    def active(self) -> bool:
        return self.state != "listening"

    def render(self) -> tuple[str, dict[str, Any]]:
        """(plain text above, embed as a dict)."""
        self.frame += 1
        spin = SPIN[self.frame % len(SPIN)] + " " if self.active() else ""
        now = self.clock()
        line = state_line(self.state, self.who, self.what)
        fields: list[dict[str, Any]] = []
        if self.heard_name:
            ago = int(now - self.heard_at)
            when = "just now" if ago < 3 else f"{ago} s ago" if ago < 60 else f"{ago // 60} min ago"
            fields.append({"name": "🎧 Last heard", "inline": True,
                           "value": f"**{self.heard_name}** · {when}\n> {self.heard_text[:180]}"})
        if self.who and self.active():
            fields.append({"name": "💬 Talking to", "inline": True, "value": f"**{self.who}**"})
        people = self.members()
        if people:
            fields.append({"name": f"👥 In the call ({len(people)})", "inline": False,
                           "value": ", ".join(people[:20])[:1000]})
        if self.timeline:
            fields.append({"name": "🕒 Timeline", "inline": False, "value": "\n".join(
                f"`{time.strftime('%H:%M:%S', time.localtime(t))}` {x}"
                for t, x in self.timeline[-6:])[:1000]})
        embed = {"title": "🔴  J.A.R.V.I.S. · LIVE", "description": f"## {spin}{line}",
                 "color": COLORS.get(self.state, 0x38B6FF), "fields": fields,
                 "footer": {"text": "Live from JARVIS · updates every second · by XotiicTech"}}
        return f"🔴 **JARVIS · live** · {line}", embed

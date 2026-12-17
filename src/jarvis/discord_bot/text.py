"""Text chat for the Discord bot. JARVIS answers when someone @mentions him, replies to one of
his messages, or (only you, the owner) DMs him. Discord gives bots the text of those messages
without the privileged Message Content intent, so the bot never reads anything else.

Smart parts: each channel keeps its own short conversation with him (who said what), so
follow-ups work; replies may be longer than in calls and use Discord markdown. Nothing goes
into JARVIS's long-term memory, and "delete Discord data" wipes the channel conversations.
Limits: one answer at a time, a short cooldown per person, pings are never sent."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

MAX_DISCORD = 2000     # Discord's message length limit
MAX_IN = 1500          # longest message we pass on
COOLDOWN_S = 4.0       # per person
TEXT_IDLE_S = 5 * 60   # a channel's conversation is deleted after 5 quiet minutes
RESEARCH_TOOLS = {"web_search", "read_webpage", "get_time"}  # what everyone else may use


def clean_prompt(content: str, bot_id: int) -> str:
    """Removes the bot's own @mention and trims; other mentions become plain text."""
    text = re.sub(rf"<@!?{bot_id}>", "", content)
    text = re.sub(r"<@[!&]?\d+>", "@someone", text)
    text = re.sub(r"<#\d+>", "#channel", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_IN]


def split_message(text: str, limit: int = MAX_DISCORD - 10) -> list[str]:
    """Splits a long answer into Discord-sized parts at paragraph, line or sentence breaks,
    keeping ``` code blocks closed in every part. Slurs and self-harm lines never go out."""
    from jarvis.core.decency import clean_text

    text = clean_text(text).strip()
    parts: list[str] = []
    while len(text) > limit:
        cut = max(text.rfind("\n\n", 0, limit), text.rfind("\n", 0, limit))
        if cut < limit // 2:
            cut = text.rfind(". ", 0, limit) + 1
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    if text:
        parts.append(text)
    out: list[str] = []
    open_block = False
    for p in parts:
        if open_block:
            p = "```\n" + p
        open_block = p.count("```") % 2 == 1
        if open_block:
            p += "\n```"
        out.append(p)
    return out


@dataclass
class Cooldown:
    seconds: float = COOLDOWN_S
    last: dict[int, float] = field(default_factory=dict)

    def ready(self, user_id: int, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        if t - self.last.get(user_id, -1e9) < self.seconds:
            return False
        self.last[user_id] = t
        return True


FRIEND_TURNS = 30      # replies to the AI friend before he pauses (restart with /jarvis-friend)
FRIEND_DELAY_S = 5.0   # wait between replies, so two bots never flood a channel
FRIEND_QUIET_S = 40.0  # they said nothing (and aren't typing) this long: he keeps it going
FRIEND_NUDGES = 3      # at most this many "keep it going" messages in a row
TYPING_S = 10.0        # Discord's "is typing" lasts about this long


@dataclass
class FriendChat:
    """A conversation with another AI bot (your friend's). Only the owner starts or stops it;
    it pauses by itself after FRIEND_TURNS replies."""
    friend_id: int | None = None
    friend_name: str = ""
    channel_id: int | None = None
    turns: int = 0
    last: float = 0.0
    typing_until: float = 0.0   # the friend bot shows "is typing" until then
    heard_at: float = 0.0       # the friend's last message
    nudges: int = 0             # keep-it-going messages since the friend last spoke

    @property
    def active(self) -> bool:
        return self.channel_id is not None and self.turns < FRIEND_TURNS

    def start(self, channel_id: int) -> None:
        self.channel_id, self.turns = channel_id, 0

    def stop(self) -> None:
        self.channel_id = None

    def wait_s(self, now: float | None = None) -> float:
        t = time.monotonic() if now is None else now
        return max(0.0, self.last + FRIEND_DELAY_S - t)

    def typing(self, now: float | None = None) -> bool:
        return (time.monotonic() if now is None else now) < self.typing_until

    def saw_typing(self, now: float | None = None) -> None:
        self.typing_until = (time.monotonic() if now is None else now) + TYPING_S

    def heard(self, now: float | None = None) -> None:
        self.heard_at = time.monotonic() if now is None else now
        self.typing_until, self.nudges = 0.0, 0

    def should_nudge(self, now: float | None = None) -> bool:
        """They went quiet after his message: time for him to keep it going?"""
        t = time.monotonic() if now is None else now
        return (self.active and not self.typing(t) and self.nudges < FRIEND_NUDGES
                and self.last > self.heard_at and t - self.last >= FRIEND_QUIET_S)

    def took_turn(self, now: float | None = None) -> None:
        self.turns += 1
        self.last = time.monotonic() if now is None else now


NAME = re.compile(r"(?<![\w@/.])jarvis(?![\w/.])", re.I)


def says_name(content: str) -> bool:
    """"jarvis, what's 2+2" or "hey Jarvis!": his name as a word. Not in a link, a file name or
    a longer word (jarvisbot, jarvis.exe, /jarvis-join)."""
    return bool(NAME.search(re.sub(r"https?://\S+", "", content or "")))

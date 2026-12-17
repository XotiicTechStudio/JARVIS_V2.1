"""What the owner means by Discord requests, worked out in code (small models get this wrong).

"say hi to Kaiden" / "tell Kaiden dinner's ready" -> said out loud in the Discord call by the
bot, never typed from the owner's own account. "... in the dummies channel" (or "in category
dummies chat") -> posted by the bot in that text channel, @mentioning that person. Only a
request that says DM ("dm Kaiden ...", "message Kaiden on discord") is left for the PC helper,
which types it from the owner's account.

Pictures for Discord: "find a picture of a red fox and send it in general", "draw a cat in paint
and post it in the call", "make a picture of a castle and send it to discord"."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Any

_LEAD = (r"^\s*(?:hey\s+|ok(?:ay)?\s+)?(?:jarvis[,\s]+)?(?:please\s+|can you\s+|could you\s+|"
         r"go\s+|now\s+)?")
DM = re.compile(r"\b(?:dm|d\.m\.?|direct message|private message|pm|"
                r"message\s+@?\w+\s+on\s+discord|in (?:the |their |his |her )?dms?)\b", re.I)
_WHERE = r"(?:\s+(?:in|on|into|to)\s+(?P<where>(?:the\s+)?(?:category\s+)?[\w' #-]{2,60}?" \
         r"\s*(?:channel|channle|chanel|chat|caht|text|vc|call)s?(?:\s+(?:chat|caht))?" \
         r"(?:\s+(?:in|on|from)\s+(?:the\s+)?[\w' -]{2,40}?(?:\s+server)?)?))?"
SAY_TO = re.compile(_LEAD + r"(?:say|tell|yell)\s+(?P<words>.+?)\s+to\s+@?(?P<who>[\w.]{2,32})"
                    + _WHERE + r"\s*[.!]?\s*$", re.I | re.S)
TELL = re.compile(_LEAD + r"(?:tell|ask|remind|greet|roast|thank|compliment)\s+@?"
                  r"(?P<who>[\w.]{2,32})(?:\s+(?:that\s+|to\s+)?(?P<words>.+?))?" + _WHERE
                  + r"\s*[.!]?\s*$", re.I | re.S)
# "call Rover a clown" / "call Kai stupid": a name for someone, said to them in the call
CALL_NAME = re.compile(_LEAD + r"(?:call|name)\s+@?(?P<who>[\w.]{2,32})\s+(?:an?\s+|the\s+)?"
                       r"(?P<words>(?!on\b|at\b|back\b|now\b|later\b|me\b|in\b)[^.!?]{2,120}?)"
                       + _WHERE + r"\s*[.!]?\s*$", re.I | re.S)
NOT_PEOPLE = {"me", "us", "you", "yourself", "it", "this", "that", "them", "him", "her",
              "jarvis", "the", "a", "my", "your", "what", "how", "why", "when", "where", "who",
              "something", "anything", "about", "if", "is", "are"}
VERB_WORDS = {"greet": "say hi to", "roast": "roast", "thank": "thank",
              "compliment": "compliment", "remind": "remind", "ask": "ask"}
# vague words: he writes the line himself ("say something nice to Kaiden")
VAGUE = re.compile(r"^(?:something|anything|a (?:joke|compliment|roast|fun fact|riddle))"
                   r"(?:\s+\w+){0,4}$|^(?:hi|hello|hey|goodnight|good night|bye)$", re.I)
CALL_WORDS = re.compile(r"\b(?:call|vc|voice)\b", re.I)
# channels he doesn't post in unless the owner names them exactly
QUIET = re.compile(r"rule|announce|welcome|verif|log|audit|mod-?only|staff|news|readme|info",
                   re.I)


@dataclass
class SayJob:
    words: str          # the exact words, or what to write when compose is True
    to: str             # who it's for ("" = everyone)
    where: str = ""     # a text channel the owner named ("" = the call)
    compose: bool = False


def wants_dm(text: str) -> bool:
    return bool(DM.search(text or ""))


def clean_where(where: str) -> str:
    """'the category dummys channle caht' -> 'dummys'."""
    w = re.sub(r"\b(?:the|category|channel|channle|chanel|chat|caht|text|server)\b", " ",
               where or "", flags=re.I)
    return re.sub(r"[\s#]+", " ", w).strip(" -").lower()


def parse_say(text: str) -> SayJob | None:
    """A 'say this to someone' request, or None. DMs are not this (see wants_dm)."""
    t = (text or "").strip()
    if not t or wants_dm(t) or len(t) > 600:
        return None
    first = re.match(_LEAD + r"(\w+)", t, re.I)
    verb = first.group(1).lower() if first else ""
    if verb in ("call", "name"):
        c = CALL_NAME.match(t)
        if c is None or c.group("who").lower() in NOT_PEOPLE | {"everyone", "everybody", "all"}:
            return None
        art = re.match(_LEAD + r"(?:call|name)\s+@?[\w.]+\s+(an?|the)\s", t, re.I)
        said = c.group("words").strip(" ,:\"'“”")
        return SayJob(f"{c.group('who')}, you're {art.group(1) + ' ' if art else ''}{said}.",
                      c.group("who"), _where(c))
    m = SAY_TO.match(t) if verb in ("say", "tell", "yell") else None
    if m is None or m.group("who").lower() in NOT_PEOPLE:
        m = TELL.match(t)
        if m is None or m.group("who").lower() in NOT_PEOPLE:
            return None
        said = (m.group("words") or "").strip()
        if verb == "tell" and not said:
            return None
        # "tell Kaiden he's late" -> he rewrites it to Kaiden ("Kaiden, you're late")
        words = f"{VERB_WORDS.get(verb, 'tell')} {m.group('who')}: {said}".strip(": ")
        return SayJob(words, m.group("who"), _where(m), compose=True)
    who, words = m.group("who"), m.group("words").strip(" ,:\"'“”")
    if who.lower() in ("everyone", "everybody", "all", "chat"):
        who = ""
    if not words:
        return None
    return SayJob(words, who, _where(m), compose=bool(VAGUE.match(words)))


def _where(m: re.Match[str]) -> str:
    raw = m.group("where") or ""
    if not raw or CALL_WORDS.search(raw) and not re.search(r"chat|caht|text", raw, re.I):
        return ""                      # "in the call" / "in vc": the call itself
    return clean_where(raw) or ""


def best_channel(where: str, channels: list[dict[str, Any]],
                 prefer_guild: Any = None) -> dict[str, Any] | None:
    """The text channel the owner meant: by name, by category, or close to either. Only
    channels the bot may post in. With several servers: a server named in the request ("in
    general in Friends"), else the server of the call he's in, else the first match."""
    want = clean_where(where)
    if not want:
        return None
    ok = [c for c in channels if c.get("can_send") and not c.get("voice")]
    want = re.sub(r"^(?:in|on)\s+", "", want)
    m = re.match(r"(?P<ch>.+?)\s+(?:in|on|from)\s+(?P<g>.+)$", want)
    if m:
        named = [c for c in ok if str(c.get("guild", "")).lower().startswith(m.group("g"))
                 or m.group("g") in str(c.get("guild", "")).lower()]
        if named:
            ok, want = named, m.group("ch")
    if prefer_guild is not None:   # the server he's in a call in comes first
        ok = sorted(ok, key=lambda c: c.get("guild_id") != prefer_guild)

    def norm(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()

    w = norm(want)
    exact = [c for c in ok if norm(c["name"]) == w]
    if exact:
        return exact[0]
    in_cat = [c for c in ok if norm(c.get("category") or "") == w]
    if in_cat:   # a category: its first chat channel that isn't a rules/news one
        return next((c for c in in_cat if not QUIET.search(c["name"])), in_cat[0])
    part = [c for c in ok if w in norm(c["name"]) or norm(c["name"]) in w]
    if part:
        return part[0]
    names = {norm(c["name"]): c for c in ok} | {norm(c.get("category") or ""): c for c in ok
                                                if c.get("category")}
    close = difflib.get_close_matches(w, list(names), n=1, cutoff=0.6)
    return names[close[0]] if close else None


def channels_text(channels: list[dict[str, Any]]) -> str:
    """The server map, for his answers: category -> channels, and where he may talk."""
    out: list[str] = []
    for guild in sorted({c["guild"] for c in channels}):
        out.append(f"Server {guild}:")
        cats: dict[str, list[str]] = {}
        for c in channels:
            if c["guild"] != guild:
                continue
            tag = "voice" if c.get("voice") else (
                "can post" if c.get("can_send") and not QUIET.search(c["name"])
                else "only if asked" if c.get("can_send") else "can't post")
            cats.setdefault(c.get("category") or "(no category)", []).append(
                f"#{c['name']} ({tag})")
        for cat, chans in cats.items():
            out.append(f"  {cat}: " + ", ".join(chans))
    return "\n".join(out) or "I can't see any Discord servers right now."


# --- pictures -----------------------------------------------------------------------------
_SEND = r"(?:\s+(?:and\s+)?(?:then\s+)?(?:send|post|share|put|drop)\s+(?:it|that|them)?" \
        r"\s*(?:in|on|to|into)\s+(?P<where>.{2,60}?))\s*[.!]?\s*$"
SHARE_WEB = re.compile(_LEAD + r"(?:find|get|grab|look up|search(?: for)?|pull up)\s+"
                       r"(?:me\s+)?(?:an?\s+|some\s+)?(?:image|picture|pic|photo)s?\s+(?:of\s+)?"
                       r"(?P<what>.+?)(?:\s+(?:on|from|off)\s+(?:the\s+)?(?:web|internet|"
                       r"online|google))?" + _SEND, re.I | re.S)
SHARE_PAINT = re.compile(_LEAD + r"(?:draw|paint|sketch)\s+(?:me\s+)?(?P<what>.+?)\s+"
                         r"(?:in|on|with)\s+(?:ms\s*)?paint" + _SEND, re.I | re.S)
SHARE_MAKE = re.compile(_LEAD + r"(?:make|generate|create|draw|render)\s+(?:me\s+)?(?:an?\s+)?"
                        r"(?:image|picture|pic|drawing|art(?:work)?)\s+(?:of\s+)?(?P<what>.+?)"
                        + _SEND, re.I | re.S)


@dataclass
class ShareJob:
    kind: str     # "web", "paint" or "make"
    what: str
    where: str    # "" = the call's chat; else a channel name


def parse_share(text: str) -> ShareJob | None:
    """'... and send it in general / to discord / in the call'; None when nothing is sent."""
    t = (text or "").strip()
    for kind, rx in (("paint", SHARE_PAINT), ("web", SHARE_WEB), ("make", SHARE_MAKE)):
        m = rx.match(t)
        if m:
            where = m.group("where")
            if not re.search(r"discord|channel|chat|caht|call|vc|#|\bin\b|general", where, re.I) \
                    and not re.match(r"[\w' -]+$", where):
                continue
            w = "" if re.fullmatch(r"(?:the\s+)?(?:discord|call|vc|voice(?: chat)?|call chat)",
                                   where.strip().lower()) else clean_where(
                re.sub(r"\bdiscord\b", " ", where, flags=re.I))
            return ShareJob(kind, m.group("what").strip(" .!?"), w)
    return None


WEB_ASK = re.compile(_LEAD + r"(?:find|get|grab|show|look up|search(?: for)?|pull up)\s+(?:me\s+|us"
                     r"\s+)?(?:an?\s+|some\s+)?(?:image|picture|pic|photo)s?\s+(?:of\s+)?"
                     r"(?P<what>.{2,120}?)(?:\s+(?:on|from|off)\s+(?:the\s+)?(?:web|internet|"
                     r"online|google))?\s*[.!?]?\s*$", re.I | re.S)
PAINT_ASK = re.compile(_LEAD + r"(?:draw|paint|sketch)\s+(?:me\s+|us\s+)?(?P<what>.{2,120}?)\s+"
                       r"(?:in|on|with)\s+(?:ms\s*)?paint\s*[.!?]?\s*$", re.I | re.S)


def call_picture(text: str) -> tuple[str, str] | None:
    """A picture asked for out loud in a call: ("web" | "paint" | "make", what), or None."""
    from jarvis.discord_bot.images import picture_request

    t = (text or "").strip()
    for kind, rx in (("paint", PAINT_ASK), ("web", WEB_ASK)):
        m = rx.match(t)
        if m:
            return kind, m.group("what").strip(" .!?")
    want = picture_request(t)
    return ("make", want) if want else None

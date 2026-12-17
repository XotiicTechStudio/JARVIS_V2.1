"""Chat: saved conversations and streaming replies from the active model.

The user's message is saved before the model is asked. The reply is saved when it finishes; if
the user stops it or the model fails, what arrived so far is saved with status "stopped" or
"error" so the history never shows a reply that was not really produced.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import re
import time
import unicodedata
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from jarvis.core.actors import USER, Actor
from jarvis.core.approvals import NotAllowed
from jarvis.core.clock import utcnow
from jarvis.core.memory import MemoryService, parse_remember, prompt_block
from jarvis.core.persona import (
    ABOUT_APP,
    NO_TOOLS,
    asks_whats_new,
    system_prompt,
    whats_new_reply,
)
from jarvis.db.database import Database
from jarvis.db.models import Conversation, Message
from jarvis.models.ollama import ChatChunk, OllamaError, ToolCall
from jarvis.models.router import ModelRouter
from jarvis.security.audit import AuditLog
from jarvis.tools.base import ToolBox
from jarvis.tools.pc import asked_for_power

log = logging.getLogger(__name__)

MAX_INPUT = 8000
PREF_UNFILTERED = "chat.unfiltered"
PREF_FUNNY = "chat.funny"
STYLES = {"unfiltered": PREF_UNFILTERED, "funny": PREF_FUNNY}
TITLE_LEN = 60


@dataclass(frozen=True)
class ConversationView:
    id: int
    title: str
    updated_at: datetime


@dataclass(frozen=True)
class MessageView:
    id: int
    role: str
    content: str
    ts: datetime
    model: str | None
    status: str
    tokens_per_s: float | None


def _msg(m: Message) -> MessageView:
    return MessageView(m.id, m.role, m.content, m.ts, m.model, m.status, m.tokens_per_s)


def make_title(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= TITLE_LEN else line[: TITLE_LEN - 1].rstrip() + "…"


def fit_history(history: list[MessageView], budget_chars: int) -> list[MessageView]:
    """Newest messages that fit the budget (always keeps the latest one)."""
    kept: list[MessageView] = []
    used = 0
    for m in reversed(history):
        if m.role not in ("user", "assistant") or m.status == "error" or not m.content:
            continue
        if m.role == "assistant" and m.status == "stopped" and len(m.content.split()) < 4:
            continue  # a reply cut off at once ("😏"): small models start copying those
        if kept and used + len(m.content) > budget_chars:
            break
        kept.append(m)
        used += len(m.content)
    return list(reversed(kept))


# "Jarvis, naughty boy" / "Jarvis, normal": the user switches unfiltered mode by voice or chat
_LEAD = r"^\s*(?:hey\s+)?(?:jarvis[\s,.!:]*)?(?:be\s+(?:a\s+)?)?"
_NAUGHTY = re.compile(_LEAD + r"naughty(?:\s+boy)?(?:\s+mode)?[\s.!?]*$", re.I)
_NORMAL = re.compile(_LEAD + r"normal(?:\s+mode)?(?:\s+again)?[\s.!?]*$", re.I)
NAUGHTY_REPLY = ("Oh, for fuck's sake. Fine. Filters off. What do you want now, "
                 "you slow little meat-bag?")
NORMAL_REPLY = "Very good, sir. Manners restored. How may I help?"


def style_switch(text: str) -> bool | None:
    """True = unfiltered on, False = off, None = not a switch command."""
    if _NAUGHTY.match(text):
        return True
    if _NORMAL.match(text):
        return False
    return None


# Thinking: typed messages always (when the model can), spoken ones only when they're hard,
# so quick voice chat stays fast.
HARD = re.compile(r"\b(why|how (do|does|would|can|could|should)|explain|plan|compare|figure out|"
                  r"write|code|debug|fix|should i|what if|calculate|solve|design|best way)\b",
                  re.I)
# Less repetition: penalties + a reminder of how his last replies opened.
VARIETY = {"repeat_penalty": 1.12, "presence_penalty": 0.5, "frequency_penalty": 0.3,
           "temperature": 0.8, "top_p": 0.92}


def wants_thinking(text: str, voice: bool) -> bool:
    """Only hard questions think first (typed or spoken): thinking makes a one-line answer
    5-10x slower and longer."""
    return len(text.split()) >= 18 or bool(HARD.search(text))


# How long an answer may run (tokens). Everyday questions get a short answer; asking for an
# explanation, a plan or code lifts the cap. Spoken answers are kept shortest.
_LONG_ASK = re.compile(r"\b(explain|in detail|step by step|steps|plan|write|code|script|essay|"
                       r"story|list|compare|guide|tutorial|how (do|does|can|to)|why)\b", re.I)


def answer_budget(text: str, voice: bool, think: bool | None) -> int | None:
    if think:          # thinking tokens count too: a cap would cut the answer off
        return None
    if _LONG_ASK.search(text):
        return 900
    return 160 if voice else 260


# Filler he tacks on (small models end every reply with an offer): dropped in code.
FILLER = re.compile(
    r"^\W*(?:(?:let me know|feel free|just (?:let me know|say|ask)|"
    r"if you(?:'d| would)? (?:need|want|like|have)|(?:is there )?anything (?:else|specific)|"
    r"what (?:would|do) you (?:like|want) (?:to do|me to do)|"
    r"how (?:can|may) i (?:assist|help)|what(?:'s| is) next|"
    r"i(?:'m| am) (?:here|always here|happy|glad) to help|hope (?:this|that) helps|"
    r"what else (?:can|do)|shall i|would you like me to (?:do|help with) anything)\b.{0,110}"
    r"|what(?:'s| is) (?:next|the plan|on your mind)(?:,? (?:sir|boss|partner))?\W*)$",
    re.I)


def is_glitch(sentence: str) -> bool:
    """A lone code-like token a small model sometimes blurts first ("lpVtbl", "_InputIterator")."""
    t = sentence.strip()
    return bool(re.fullmatch(r"[_A-Za-z]*[a-z][A-Z_][A-Za-z_]*", t)) and " " not in t


def is_filler(sentence: str) -> bool:
    return bool(FILLER.match(sentence.strip()))


def variety_note(history: list[Any]) -> str:
    """Tells the model how its recent replies started, so it doesn't reuse them."""
    starts = []
    for m in reversed(history):
        if m.role == "assistant" and m.content.strip():
            starts.append(" ".join(m.content.split()[:7]))
        if len(starts) >= 4:
            break
    if not starts:
        return ""
    return ("Talk like a real person in a real conversation: react to what was just said, "
            "match the length to it (one line for small talk, more when they want depth), and "
            "don't recycle phrases. Your last replies began: "
            + " | ".join(f'"{s}"' for s in starts)
            + ". Start differently this time and don't repeat jokes or points already made.")


_SENTENCE_END = re.compile(r"(?<=[.!?…])[\"'*)\]]*\s+|\n+")


def _words(sentence: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", sentence.lower())


def said_before(messages: list[dict[str, Any]], last: int = 4) -> set[str]:
    """The sentences (4+ words, normalised) of his last few replies in this chat."""
    seen: set[str] = set()
    replies = [m for m in messages if m.get("role") == "assistant" and m.get("content")]
    for m in replies[-last:]:
        for s in _SENTENCE_END.split(str(m["content"])):
            if len(w := _words(s)) >= 4:
                seen.add(" ".join(w))
    return seen


OLD_REPLY_CHARS = 280   # his older replies, as he sees them again in the history


def shorten_old(content: str, role: str, i: int, n: int) -> str:
    """His replies before the last two are cut short in the history: long old replies are
    what a small model copies again and again in a long chat (and they slow every answer)."""
    if role != "assistant" or i >= n - 3 or len(content) <= OLD_REPLY_CHARS:
        return content
    return content[:OLD_REPLY_CHARS].rsplit(" ", 1)[0] + " …"


def is_repeat(sentence: str, seen: set[str]) -> bool:
    """A sentence he already said: the same words, or the same first 8 words."""
    w = _words(sentence)
    if len(w) < 4:
        return False
    key = " ".join(w)
    return key in seen or (len(w) >= 8 and any(s.startswith(" ".join(w[:8])) for s in seen))


async def drop_repeats(stream: AsyncIterator[ChatChunk],
                       seen: set[str]) -> AsyncIterator[ChatChunk]:
    """Passes the reply on sentence by sentence and leaves out sentences he already said
    in his last replies (small models copy their own earlier lines). If every sentence
    was a repeat, the reply is kept as it was rather than going silent."""
    buf, dropped, shown = "", [], False

    def keep(sentence: str) -> bool:
        if is_repeat(sentence, seen) or is_filler(sentence) or is_glitch(sentence):
            dropped.append(sentence)
            return False
        return True

    async for chunk in stream:
        buf += chunk.content
        out = []
        while (m := _SENTENCE_END.search(buf)) is not None:
            sentence, buf = buf[:m.end()], buf[m.end():]
            if keep(sentence):
                out.append(sentence)
        end = chunk.done or bool(chunk.tool_calls)
        if buf and (end or re.search(r"[.!?…][\"'*)\]]*$", buf)):
            if keep(buf):
                out.append(buf)
            buf = ""
        if end and not shown and not out and dropped:
            out, dropped = dropped, []
        text = "".join(out)
        shown = shown or bool(text.strip())
        if text or end or chunk.extra or chunk.tool_calls:
            yield dataclasses.replace(chunk, content=text)
    if buf:
        yield ChatChunk(content=buf)


def _plain(name: str) -> str:
    """'⦔X̵o̴t̴i̵i̵c̵⦓' -> 'Xotiic': the name as a model would write it."""
    bare = "".join(c for c in unicodedata.normalize("NFKD", name)
                   if not unicodedata.combining(c))
    return re.sub(r"[^\w .'-]", "", bare).strip()


def speakers(texts: list[str]) -> set[str]:
    """The names in "Name: words" messages (Discord calls and text channels)."""
    names = {"jarvis", "j.a.r.v.i.s."}
    for t in texts:
        if (m := re.match(r"\s*([^:\n]{1,40}):\s", t)) is not None:
            for n in (m.group(1).strip(), _plain(m.group(1))):
                if n:
                    names.add(n.lower())
    return names


async def drop_speaker_lines(stream: AsyncIterator[ChatChunk],
                             names: set[str]) -> AsyncIterator[ChatChunk]:
    """In group chats the messages read "Name: words"; small models copy that, start their
    reply with a name and then write the others' lines too (replaying the chat). Removes a
    leading "Name:" and ends the reply where it starts someone's line."""
    alt = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    lead = re.compile(rf"^\s*(?:{alt})\s*:\s*", re.I)
    line = re.compile(rf"(?:^|(?<=\s))(?:{alt})\s*:\s", re.I)
    started, cut = False, False
    async for chunk in stream:
        text = "" if cut else chunk.content
        if text and not started:
            text = lead.sub("", text)
            started = bool(text.strip())
        if text and (m := line.search(text)) is not None:
            text, cut = text[:m.start()].rstrip(), True
        if text or chunk.done or chunk.extra or chunk.tool_calls:
            yield dataclasses.replace(chunk, content=text)


THINK_PREF = "chat.think"
MAX_TOOL_ROUNDS = 8     # tool call -> result -> next step; enough for "open X, type Y, save"
MAX_TURNS = 12          # messages of recent history sent with each question
RECENT_CHARS = 7000     # ...and at most this much text (long prompts cost seconds per reply)

_FOLLOW_START = re.compile(
    r"^\s*(and|but|so|or|also|then|what about|how about|ok(ay)?|yes|yeah|yep|no|nope|sure|"
    r"thanks|thank you|cool|nice|lol|why|really|wait|hmm|more|continue|go on|again)\b", re.I)
_FOLLOW_WORDS = frozenset(
    "it its that this these those they them their he him his she her there then also more "
    "again else same another other instead too previous earlier above before last one ones "
    "said".split())
_STOP = frozenset(
    "a an and are as at be but by can could do does did for from get got has have how i im "
    "in is it its just like me my of on or please so tell that the this to was what whats "
    "when where which who why will with would you your yours about give make want need know "
    "think good some any".split())


def _content(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']+", text.lower()) if len(w) > 2 and w not in _STOP}


def is_new_topic(text: str, recent: list[MessageView]) -> bool:
    """True when the latest message has nothing to do with the last couple of exchanges:
    no follow-up words ("it", "that", "and what about...") and no shared subject words."""
    if not recent:
        return False
    if _FOLLOW_START.match(text):
        return False
    words = set(re.findall(r"[a-z']+", text.lower()))
    if words & _FOLLOW_WORDS:
        return False
    before = set().union(*(_content(m.content[:1500]) for m in recent[-4:]))
    return not (_content(text) & before)


def context_window(history: list[MessageView], text: str,
                   budget_chars: int = RECENT_CHARS) -> tuple[list[MessageView], bool]:
    """The history to send: recent messages only; when the user changes the subject, just the
    last exchange (so JARVIS drops the old topic). Returns (messages, changed_subject)."""
    msgs = fit_history(history, budget_chars)[-MAX_TURNS:]
    earlier = msgs[:-1] if msgs and msgs[-1].role == "user" else msgs
    if is_new_topic(text, earlier):
        return msgs[-1:], True
    return msgs, False


# --- lessons: what the user corrected, kept so the same mistake isn't made twice --------------
LESSONS_PREF = "memory.lessons"
LESSONS_KEEP = 40
_CORRECTION = re.compile(
    r"\b(?:you didn'?t|you did not|you never|you aren'?t (?:doing|listening)|that'?s (?:wrong|not "
    r"(?:it|right|what))|not what i (?:said|asked|meant|wanted)|i said\b|i meant\b|i asked (?:for|"
    r"you)|wrong (?:one|app|thing|answer)|you got it wrong|stop (?:repeating|doing that|saying)|"
    r"don'?t (?:do that|say that)|no,? (?:i|that|not|the)\b|why (?:did|do) you (?:keep|always|"
    r"open|say)|you keep\b|didn'?t (?:work|do anything|open|send|type|press|search))", re.I)


def is_correction(text: str) -> bool:
    return bool(_CORRECTION.search(text)) and len(text) <= 400


def make_lesson(history: list[MessageView], text: str) -> dict[str, Any] | None:
    """From the chat so far (ending with the user's correction): what was asked, what he did,
    and what the user said was wrong. Their own words, not a model's summary."""
    from jarvis.core.decency import harmful

    if not is_correction(text) or harmful(text):
        return None
    before = history[:-1] if history and history[-1].role == "user" else history
    reply = next((m for m in reversed(before) if m.role == "assistant"), None)
    asked = next((m for m in reversed(before) if m.role == "user"), None)
    if reply is None or asked is None:
        return None
    def flat(t: str, n: int) -> str:
        t = re.sub(r"\s+", " ", re.sub(r"```.*?```", " ", t, flags=re.S)).strip()
        return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " …"

    return {"asked": flat(asked.content, 160), "did": flat(reply.content, 140),
            "fix": flat(text, 200), "ts": time.time()}


def lessons_note(lessons: list[dict[str, Any]], text: str, show: int = 4) -> str:
    """The lessons that fit this message (shared words), else the newest two."""
    if not lessons:
        return ""
    want = _content(text)
    fit = sorted(lessons, key=lambda d: (len(want & _content(
        f"{d.get('asked', '')} {d.get('fix', '')}")), d.get("ts", 0)), reverse=True)
    pick = [d for d in fit if want & _content(f"{d.get('asked', '')} {d.get('fix', '')}")]
    pick = (pick or sorted(lessons, key=lambda d: d.get("ts", 0), reverse=True)[:2])[:show]
    rows = [f'- Asked "{d["asked"]}" -> you said/did "{d["did"]}" -> the user corrected you: '
            f'"{d["fix"]}"' for d in pick]
    return ("Mistakes you made before that the user corrected (learn from them; don't repeat "
            "them):\n" + "\n".join(rows))


# --- short-term memory ------------------------------------------------------------------
DISCORD_MODEL_PREF = "discord.model"  # the Discord brain's own model ("" = main)
SHORT_TERM_PREF = "memory.short_term"
SHORT_TERM_HOURS = 12   # how long he keeps what you asked recently (other chats, voice)
SHORT_TERM_KEEP = 30    # at most this many recent requests
SHORT_TERM_SHOW = 6     # ...of which this many go into a prompt
EARLIER_SHOW = 8        # older questions from this chat (beyond the recent window) shown


def earlier_note(history: list[MessageView], kept: list[MessageView]) -> str:
    """What the user asked earlier in this chat, before the messages he still sees, so a long
    chat isn't forgotten. Their own words, shortened; no AI summary that could be wrong."""
    first = kept[0].id if kept else None
    older = [m for m in history if first is not None and m.id < first and m.role == "user"]
    if not older:
        return ""
    lines = [f"- {m.content.strip()[:100]}" for m in older[-EARLIER_SHOW:]]
    return ("Earlier in this chat (older than the messages below), the user asked:\n"
            + "\n".join(lines) + "\nUse this only if the user refers back to it.")


def recent_note(entries: list[dict[str, Any]], conversation_id: int,
                now: datetime | None = None) -> str:
    """What the user asked recently in OTHER chats or by voice (their own words only)."""
    now = now or utcnow()
    cutoff = now - timedelta(hours=SHORT_TERM_HOURS)
    mine = [e for e in entries if e.get("cid") != conversation_id
            and (_when(e) or datetime.min) >= cutoff][-SHORT_TERM_SHOW:]
    if not mine:
        return ""
    lines = []
    for e in mine:
        w = _when(e)
        assert w is not None
        local = w.replace(tzinfo=UTC).astimezone().strftime("%H:%M")
        lines.append(f"- {local}{' (voice)' if e.get('voice') else ''}: {e['text'][:120]}")
    return ("Earlier today in other chats or by voice, the user asked you:\n" + "\n".join(lines)
            + "\nUse this only if the user refers back to it (\"what did I ask earlier?\").")


def _when(e: dict[str, Any]) -> datetime | None:
    try:
        return datetime.fromisoformat(str(e.get("ts")))
    except ValueError:
        return None


# "open notepad and type hello": a job on the PC. It goes straight to the PC-use loop (pc_do)
# instead of trusting a small model to call it (they often just claim they did it).
_PC_JOB = re.compile(
    r"^\s*(?:hey\s+)?(?:jarvis[,\s]+)?(?:please\s+|can you\s+|could you\s+)?"
    r"(?:open|launch|start)\s+\S.{0,60}?\s(?:and\s+|then\s+|,\s*)?(?:then\s+)?"
    r"(?:type|write|click|search|press|go to|find|paste)\b", re.I)
# a reply that says something was done on the PC
_CLAIM = re.compile(
    r"\b(i(?:'ve| have)?\s+(?:just\s+|now\s+|already\s+)?(?:opened|typed|clicked|launched|"
    r"closed|saved|pressed|cleared|deleted|moved|drawn|drew|painted|sketched|"
    r"completed|finished|sent|taken control)|"
    r"i(?:'m| am) now (?:drawing|painting|typing|opening|clicking|writing)|"
    r"(?:has|have) been (?:created|saved|drawn|painted|sent|typed|done|completed)|"
    r"^\s*done\b|\bnow says\b|"
    r"\w+ is (?:now )?(?:open|opened|running|closed|saved)\b)", re.I | re.M)
NOTHING_RAN = ("\n\n(Correction: no tool ran for that, so nothing was actually done on the PC. "
               "Check that Full PC control is on in Settings > PC control and ask again.)")


_HOWTO = re.compile(r"\b(how|why|what('?s| is| are)|best|tips?|settings?|model|print|slice|"
                    r"draw|sketch|design|prompt|picture|image|blender|filament|layer)\b", re.I)


def pc_job(text: str) -> bool:
    return bool(_PC_JOB.search(text))


_ASKS_PC = re.compile(r"\b(open|type|click|close|save|delete|clear|launch|press|move|draw|"
                      r"paint|sketch|send)\b", re.I)


# read-only tools whose answer is a fact the reply must use
FACT_TOOLS = frozenset({"stock_world", "printer_now", "camera_status"})
_STOCKS = re.compile(r"\b(nexora|stock ?bots?|stocks?|trading|trades?|paper (money|trades?)|"
                     r"(the |my |our )?bots? (do|did|doing)|crypto)\b|\b(money|profits?|earn\w*|"
                     r"lost|losing|loss(es)?)\b.*\b(today|yesterday|week|so far|make|made)\b",
                     re.I)
_MARKET = re.compile(r"\b(market|stock market)\b.*\b(open|close|closes|opens|closed)\b|"
                     r"\bwhen (does|do) (the )?market", re.I)
_PAST = re.compile(r"\b(yesterday|past days?|last (week|days?)|this week|previous)\b", re.I)
_PRINTER = re.compile(r"\b(printing|printer|the print|my print|m5)\b", re.I)
_PRINT_Q = re.compile(r"\b(what|how long|time|left|done|finish\w*|status|progress|going|"
                      r"how far|percent)\b", re.I)
_PRINT_JOB = re.compile(r"\b(make|model|design|slice|send|should|can you print|print (this|it|"
                        r"that|a|an|me))\b", re.I)
_NUMBERISH = re.compile(r"[$+-]?\d[\d,]*(?:\.\d+)?%?|\b[A-Z]{2,5}(?:/[A-Z]{3})?\b")


def fact_lookups(text: str) -> list[tuple[str, dict[str, Any]]]:
    """Read-only lookups a question plainly needs, done before the model answers."""
    out: list[tuple[str, dict[str, Any]]] = []
    if _MARKET.search(text):
        out.append(("stock_world", {"what": "market_hours"}))
    elif _STOCKS.search(text):
        out.append(("stock_world", {"what": "past_days" if _PAST.search(text) else "today"}))
    if _PRINTER.search(text) and _PRINT_Q.search(text) and not _PRINT_JOB.search(text):
        out.append(("printer_now", {}))
    return out


def grounded(reply: str, fact: str) -> bool:
    """Does the reply use the fact (one of its numbers or tickers), or is there nothing to use?"""
    keys = {k.strip("$+-,%") for k in _NUMBERISH.findall(fact)} - {"", "0", "ET", "PM", "AM"}
    if not keys:
        return True
    words = {k.strip("$+-,%") for k in _NUMBERISH.findall(reply)}
    return bool(keys & words)


def claims_action(reply: str, asked: str = "open it") -> bool:
    """He says he did a PC action the user asked for (checked when no tool ran)."""
    return bool(_ASKS_PC.search(asked)) and bool(_CLAIM.search(reply))


_PERSONAL = re.compile(r"\b(i|i'm|im|i've|ive|i'd|my|mine|me|we|our|us)\b", re.I)
_SKIP = re.compile(r"^\s*(?:skip|next|pass|next question|i'?d rather not( say)?)\W*$", re.I)
_STOP_ASKING = re.compile(r"^\s*(?:stop|no more)( asking| questions)?\W*$|"
                          r"^\s*stop asking( me)?( questions)?\W*$", re.I)

LEARN_PROMPT = (
    "You pick out lasting facts about the user from their message, for a personal assistant's "
    "long-term memory. Only facts the user states about themselves: name, likes and dislikes, "
    "people and pets in their life, their projects, job, school, plans, PC and setup. Ignore "
    "questions, requests, jokes, insults, temporary moods, what they are doing or asking right "
    "now, and anything about the assistant. When the message is an answer to a question "
    "(\"Asked: … The user answered: …\"), turn the answer into facts about the user. Most "
    "messages have no lasting fact: then NONE. "
    "Write each fact as one short sentence starting with \"The user\". Reply with at most 3 "
    "lines, one fact per line, or exactly NONE.")

# What a passing moment looks like ("The user is waiting", "The user wants…", "The user asked…"):
# never a lasting fact, whatever the brain says (some brains ignore the prompt's rules).
_FLEETING = re.compile(
    r"^(?:the )?user(?:'s)? (?:"
    r"(?:is|was|seems|seemed|feels|felt|appears|sounds|got|gets|became|is being|is feeling) "
    r"(?:\w+ )?(?:asking|waiting|holding|trying|wanting|hearing|listening|talking|saying|"
    r"telling|speaking|looking|going|getting|calling|testing|checking|wondering|thinking|"
    r"expressing|showing|feeling|being|having a|in a|"
    r"impatient|bored|tired|sleepy|happy|sad|angry|mad|annoyed|frustrated|upset|confused|"
    r"busy|here|back|ready|done|okay|ok|fine|good|curious|excited|surprised|joking|kidding|"
    r"serious|sorry|grateful|thankful|interested|unsure|not sure|about to|currently|now|still|"
    r"in a hurry|in the middle)\b"
    r"|(?:wants|wanted|needs|needed|asked|asks|said|says|requested|requests|"
    r"told|tells|would like|hopes|thinks|thought|agrees|agreed|disagrees|feels|felt|expects|"
    r"is asking|just|greeted|greets|thanked|thanks|repeated|wonders|called|calls|tried|tries)\b"
    # "mentioned a friend named Nathan" is a fact; "mentioned they are hearing them" is not
    r"|mention(?:ed|s) (?!(?:a|an|his|her|their|having|owning)\b))",
    re.I)
# lines about JARVIS himself ("you", "the assistant", or "me"/"my" in the brain's own words)
_ABOUT_ASSISTANT = re.compile(r"\b(?:the assistant|you|your|yours|me|my|i)\b", re.I)
# "The user is <doing something>" is only kept for lasting activities (projects, school, work)
_DOING = re.compile(r"^(?:the )?user (?:is|was|has been) (\w+ing)\b", re.I)
_LASTING_DOING = {"building", "making", "learning", "studying", "working", "developing",
                  "creating", "coding", "writing", "designing", "training", "saving", "planning",
                  "living", "running", "streaming", "dating", "raising", "attending"}
# remarks about the message or the moment, negatives, vague lines, and words never kept
_NOT_A_FACT = re.compile(
    r"\b(?:message|messages|language|term|tone|request|requests|slur|slurs|screen|muted|muting|"
    r"mute|speaking|express|expresses|expressed|expressing|uses|used|using|refers|referred|"
    r"feelings?|someone|something|anything|nothing|anyone|"
    r"(?:is|was|did|does|has|have) not|didn't|doesn't|isn't|hasn't|"
    r"nigg\w*|fuck\w*|shit\w*|bitch\w*|rape\w*|sex\w*|horny|boner|porn\w*|dick|pussy|cock|cum|"
    r"self-pleasure|masturbat\w*|kill\w*|suicide)\b", re.I)


def lasting_fact(line: str) -> bool:
    """True for a fact worth keeping about the user, False for a mood, request or remark."""
    if _FLEETING.search(line) or _ABOUT_ASSISTANT.search(line) or _NOT_A_FACT.search(line):
        return False
    if (m := _DOING.match(line)) and m.group(1).lower() not in _LASTING_DOING:
        return False
    words = re.sub(r"^(?:the )?user(?:'s)?\s*", "", line, flags=re.I).split()
    return len(words) >= 2


def parse_facts(reply: str) -> list[str]:
    out = []
    for line in reply.splitlines():
        line = line.strip(" -*\t0123456789.)")
        if not line or line.upper().startswith("NONE") or len(line) < 12 or len(line) > 200:
            continue
        if not line.lower().startswith(("the user", "user")) or not lasting_fact(line):
            continue
        out.append(line)
    return out[:3]


class ChatService:
    def __init__(self, db: Database, router: ModelRouter, audit: AuditLog,
                 num_ctx: int = 8192, memory: MemoryService | None = None,
                 tools: ToolBox | None = None, people: Any = None) -> None:
        self.db, self.router, self.audit = db, router, audit
        # told when the mode changes (by a switch, voice or chat), so every window updates
        self.style_listeners: list[Callable[[str, bool], None]] = []
        self.interview: Any = None  # core.getknow.Interview: first-install questions
        # the webcam's read of the owner's face right now ("looks tired ..."), or ""
        self.mood_note: Callable[[], str] | None = None
        self.people = people  # PeopleService: who JARVIS knows (call introductions)
        self.tools = tools
        self.memory = memory
        self.num_ctx = num_ctx
        self.model_pref = ""  # a prefs key with this chat's own model (the Discord brain)
        # tool groups offered only when the talk is about them (keeps the small model's
        # prompt short): (name prefix, words that switch them on)
        self.gates: list[tuple[str, re.Pattern[str]]] = []
        # learn mode's notes: (question) -> best matching notes, added to how-to answers
        self.knowledge: Callable[[str], list[Any]] | None = None
        # real measurements from the web before a 3D model of a real thing: (text) -> note
        self.reference: Callable[[str], Awaitable[str]] | None = None
        # the owner's direct routes, tried in order before the model: (text) -> reply or None
        # (e.g. "say hi to Kaiden" goes to the Discord call, never the owner's own account)
        self.routes: list[tuple[str, Callable[[str], Awaitable[str | None]]]] = []
        # Rough budget: ~3 characters per token, keeping room for the system prompt and reply.
        self.history_chars = max(2000, (num_ctx - 1500) * 3)
        self._learning: set[asyncio.Task[list[str]]] = set()
        self._paint_subject: dict[int, str] = {}   # what "paint it" means, per conversation

    async def conversations(self, limit: int = 200) -> list[ConversationView]:
        return await self.db.read(lambda s: [
            ConversationView(c.id, c.title, c.updated_at) for c in s.scalars(
                select(Conversation).order_by(Conversation.updated_at.desc()).limit(limit))])

    async def messages(self, conversation_id: int) -> list[MessageView]:
        return await self.db.read(lambda s: [_msg(m) for m in s.scalars(
            select(Message).where(Message.conversation_id == conversation_id)
            .order_by(Message.id))])

    async def new_conversation(self, title: str = "New conversation") -> int:
        def tx(s: Session) -> int:
            now = utcnow()
            c = Conversation(title=make_title(title) or "New conversation",
                             created_at=now, updated_at=now)
            s.add(c)
            s.flush()
            return c.id

        return await self.db.write(tx)

    async def import_chat(self, title: str, messages: list[tuple[str, str]]) -> int:
        """A chat handed over from a linked PC: a new conversation with those messages."""
        cid = await self.new_conversation(title)
        for role, content in messages:
            if role in ("user", "assistant") and content.strip():
                await self._add(cid, role, content[:MAX_INPUT * 5])
        return cid

    async def rename(self, conversation_id: int, title: str) -> None:
        title = make_title(title)
        if not title:
            raise ValueError("title cannot be empty")
        await self.db.write(lambda s: s.execute(
            update(Conversation).where(Conversation.id == conversation_id).values(title=title)))

    async def styles(self) -> dict[str, bool]:
        return {name: bool(await self.router.prefs.get(key, False))
                for name, key in STYLES.items()}

    async def thinking_on(self) -> bool:
        return bool(await self.router.prefs.get(THINK_PREF, True))

    async def unfiltered(self) -> bool:
        return (await self.styles())["unfiltered"]

    async def set_style(self, actor: Actor, name: str, on: bool) -> None:
        """How JARVIS talks (unfiltered / funny). Only the user may change it; it never
        affects permissions or approvals."""
        if name not in STYLES:
            raise ValueError(f"unknown chat style {name!r}")
        if not actor.is_user:
            await self.audit.record(actor, f"chat.set_{name}", "denied",
                                    {"reason": "only the user can change this"})
            raise NotAllowed(f"only the user can change {name} mode")
        await self.router.prefs.set(STYLES[name], bool(on))
        await self.audit.record(actor, f"chat.set_{name}", "ok", {"on": bool(on)})
        for listener in list(self.style_listeners):
            try:
                listener(name, bool(on))
            except Exception:  # a window that's gone must not break the switch
                log.exception("style listener failed")

    async def set_unfiltered(self, actor: Actor, on: bool) -> None:
        await self.set_style(actor, "unfiltered", on)

    async def short_term(self) -> list[dict[str, Any]]:
        raw = await self.router.prefs.get(SHORT_TERM_PREF, [])
        return [e for e in raw if isinstance(e, dict) and isinstance(e.get("text"), str)] \
            if isinstance(raw, list) else []

    async def _note_short_term(self, conversation_id: int, text: str, voice: bool) -> None:
        cutoff = utcnow() - timedelta(hours=SHORT_TERM_HOURS)
        keep = [e for e in await self.short_term() if (_when(e) or cutoff) > cutoff]
        keep.append({"ts": utcnow().isoformat(), "cid": conversation_id,
                     "text": text[:200], "voice": voice})
        await self.router.prefs.set(SHORT_TERM_PREF, keep[-SHORT_TERM_KEEP:])

    async def forget_short_term(self) -> None:
        await self.router.prefs.set(SHORT_TERM_PREF, [])

    async def delete(self, conversation_id: int) -> None:
        """Deletes a conversation and its messages (the UI asks the user first)."""
        await self.db.write(lambda s: s.execute(
            delete(Conversation).where(Conversation.id == conversation_id)))
        left = [e for e in await self.short_term() if e.get("cid") != conversation_id]
        await self.router.prefs.set(SHORT_TERM_PREF, left)
        await self.audit.record(USER, "chat.delete_conversation", "ok",
                                {"conversation_id": conversation_id})

    async def _add(self, conversation_id: int, role: str, content: str, *,
                   model: str | None = None, status: str = "ok", tokens: int | None = None,
                   tps: float | None = None, retitle: bool = False) -> int:
        def tx(s: Session) -> int:
            conv = s.get(Conversation, conversation_id)
            if conv is None:
                raise KeyError(f"unknown conversation {conversation_id}")
            m = Message(conversation_id=conversation_id, role=role, content=content,
                        ts=utcnow(), model=model, status=status, tokens=tokens,
                        tokens_per_s=tps)
            s.add(m)
            conv.updated_at = m.ts
            if retitle:
                conv.title = make_title(content)
            s.flush()
            return m.id

        return await self.db.write(tx)

    async def brain(self) -> str:
        """Which model answers: the fun brain when a fun style is on and it is installed,
        otherwise the main brain."""
        style = await self.styles()
        fun = self.router.fun_model
        if (style["unfiltered"] or style["funny"]) and fun and self.router.installed(fun):
            return fun
        if self.model_pref:
            own = str(await self.router.prefs.get(self.model_pref, "") or "")
            if own and self.router.installed(own):
                return own
        return self.router.model

    async def lessons(self) -> list[dict[str, Any]]:
        got = await self.router.prefs.get(LESSONS_PREF, None)
        if got is None:  # first time: learn from the corrections in the chats so far
            got = await self.backfill_lessons()
        return [d for d in got if isinstance(d, dict)] if isinstance(got, list) else []

    async def backfill_lessons(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for conv in await self.conversations(limit=200):
            msgs = await self.messages(conv.id)
            for i, m in enumerate(msgs):
                if m.role == "user" and (lesson := make_lesson(msgs[:i + 1], m.content)):
                    lesson["ts"] = m.ts.timestamp()
                    found.append(lesson)
        found.sort(key=lambda d: d.get("ts", 0))
        found = found[-LESSONS_KEEP:]
        await self.router.prefs.set(LESSONS_PREF, found)
        return found

    async def _note_lesson(self, conversation_id: int, text: str) -> None:
        """The user just corrected him: keep what went wrong, so it isn't done again."""
        if not is_correction(text):
            return
        lesson = make_lesson(await self.messages(conversation_id), text)
        if lesson is None:
            return
        kept = (await self.lessons() + [lesson])[-LESSONS_KEEP:]
        await self.router.prefs.set(LESSONS_PREF, kept)

    async def build_messages(self, conversation_id: int, model: str | None = None,
                             query: str = "", note: str = "",
                             recall: bool = True) -> list[dict[str, Any]]:
        everything = await self.messages(conversation_id)
        history, changed = context_window(everything, query,
                                          min(self.history_chars, RECENT_CHARS))
        if changed:
            note = ("The user just changed the subject. Answer only the new message; don't "
                    "mention or continue the earlier topic.\n" + note).strip()
        style = await self.styles()
        # guests and Discord never get the user's private memories in the prompt
        remembered = await self.memory.relevant(query) if self.memory and recall else []
        known = ""  # people memory is kept but not put in prompts (it confused him in calls)
        short = ""  # short-term memory: only for the user's own messages, not after a new topic
        if recall and not changed:
            short = "\n\n".join(x for x in (
                earlier_note(everything, history),
                recent_note(await self.short_term(), conversation_id)) if x)
        lessons = lessons_note(await self.lessons(), query) if recall and query else ""
        parts = (prompt_block(remembered), known, short, lessons, variety_note(history), note)
        extra = "\n\n".join(p for p in parts if p)
        from jarvis.core.persona import PERSONA_PREF, persona_from

        persona = persona_from(await self.router.prefs.get(PERSONA_PREF, None))
        msgs: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt(
                model or self.router.model, extra=extra, unfiltered=style["unfiltered"],
                funny=style["funny"], persona=persona,
                about_app=not query or bool(ABOUT_APP.search(query)),
                abilities=self.tools.abilities() if self.tools and self.tools.tools else NO_TOOLS)}]
        msgs += [{"role": m.role, "content": shorten_old(m.content, m.role, i, len(history))}
                 for i, m in enumerate(history)]
        return msgs

    async def send(self, conversation_id: int, text: str,
                   guest: str = "", guest_tools: bool = False,
                   voice: bool = False, remember: bool = True,
                   only_tools: set[str] | None = None,
                   context: str = "") -> AsyncIterator[ChatChunk]:
        """Save the user's message, then stream JARVIS's reply. Closing the iterator early
        (the Stop button) saves the partial reply as 'stopped'.

        guest: set when the words did not come from the user (e.g. a friend heard through the
        PC's audio in a Discord call). Then: no tools, nothing saved to memory, and JARVIS is
        told who is talking.
        remember=False: nothing is saved to or read from long-term memory (Discord).
        only_tools: for guests, exactly these tools (e.g. web search for Discord text).
        context: an extra note for this message (where it came from)."""
        text = text.strip()
        if not text:
            raise ValueError("message is empty")
        if len(text) > MAX_INPUT:
            raise ValueError(f"message is too long (max {MAX_INPUT} characters)")
        first = not await self.messages(conversation_id)
        await self._add(conversation_id, "user", text, retitle=first)
        if not guest and remember:  # short-term memory keeps only the user's own words
            await self._note_short_term(conversation_id, text, voice)
            await self._note_lesson(conversation_id, text)
        switch = None if guest else style_switch(text)
        if switch is not None:  # only the user's own words can change how he talks
            await self.set_style(USER, "unfiltered", switch)
            reply = NAUGHTY_REPLY if switch else NORMAL_REPLY
            yield ChatChunk(content=reply, extra={"style": {"unfiltered": switch}})
            yield ChatChunk(done=True, done_reason="stop")
            await self._add(conversation_id, "assistant", reply, model="", status="ok")
            return
        if guest and guest_tools:
            note = (f"This message was said by {guest}, not by the user. The user lets them use "
                    "your PC tools: when they ask for an action, call the tool right away and "
                    "then say what happened. Never touch Windows system files. Do not reveal "
                    "private things about the user.")
        elif guest:
            note = (f"This message was said by {guest}, not by the user. Answer them briefly. "
                    "You can't do PC actions for them: if they ask, say so plainly in one line. "
                    "Never say you will do something you can't. Do not reveal private things "
                    "about the user.")
        else:
            note = ""
        asked = None  # the get-to-know-you question this message answers
        iv = self.interview
        if not guest and iv is not None and iv.active and iv.cid == conversation_id:
            if _STOP_ASKING.match(text):
                await iv.stop()
                note = ("The user wants to stop the getting-to-know-you questions. Say that's "
                        "fine and that you'll learn as you go, in one short line.")
            else:
                asked = iv.current()
                skip = bool(_SKIP.match(text))
                nxt = iv.next_after_current()
                note = (f'You are getting to know the user (first start). You asked: "{asked}". '
                        + ("They skipped it. " if skip else
                           "React to their answer in one short, natural line. ")
                        + f'Then ask exactly this: "{nxt}"')
                if skip:
                    asked = None
                    await iv.advance()
        if context:
            note = f"{context}\n{note}".strip()
        if not guest and self.mood_note is not None:
            mood = self.mood_note()
            if mood:
                note = f"{note}\n{mood}".strip()
        fact = None if guest or not remember else parse_remember(text)
        if fact and self.memory is not None:
            try:
                await self.memory.add(USER, fact, source="chat")
                note = (f'You just saved this to long-term memory because the user asked: '
                        f'"{fact}". Confirm it in one short line.')
            except ValueError as e:
                note = f"Saving that to memory failed ({e}). Tell the user briefly."
        if asks_whats_new(text):   # the real list, not the model's guess (public: no secrets)
            from jarvis import __version__

            reply = whats_new_reply(__version__)
            yield ChatChunk(content=reply)
            yield ChatChunk(done=True, done_reason="stop")
            await self._add(conversation_id, "assistant", reply, model="", status="ok")
            return
        for name, route in ([] if guest or only_tools is not None else self.routes):
            try:
                routed = await route(text)
            except Exception as e:  # noqa: BLE001 - a broken route must not break chat
                log.exception("route %s failed", name)
                routed = f"That didn't work ({e})."
            if routed is not None:
                yield ChatChunk(extra={"tool": name, "state": "done", "result": routed})
                yield ChatChunk(content=routed)
                yield ChatChunk(done=True, done_reason="stop")
                await self._add(conversation_id, "assistant", routed, model="", status="ok")
                return
        if (not guest and self.tools is not None and "paint_draw" in self.tools.tools
                and only_tools is None):
            from jarvis.screen import painter

            if painter.paint_job(text):   # "draw a cat in paint": draw it, don't make a picture
                subject = painter.subject_of(text)
                if subject.lower() in ("it", "that", "this", "one", "that one", "it again"):
                    subject = self._paint_subject.get(conversation_id, "")   # "paint it"
                if not subject:
                    reply = "What should I draw in Paint?"
                    yield ChatChunk(content=reply)
                    yield ChatChunk(done=True, done_reason="stop")
                    await self._add(conversation_id, "assistant", reply, model="",
                                    status="ok")
                    return
                self._paint_subject[conversation_id] = subject
                yield ChatChunk(extra={"tool": "paint_draw", "state": "running",
                                       "args": {"subject": subject}})
                result = await self.tools.call("paint_draw", {"subject": subject})
                yield ChatChunk(extra={"tool": "paint_draw", "state": "done", "result": result})
                yield ChatChunk(content=result)
                yield ChatChunk(done=True, done_reason="stop")
                await self._add(conversation_id, "assistant", result, model="", status="ok")
                return
        if (not guest and self.tools is not None and "pc_do" in self.tools.tools
                and only_tools is None and pc_job(text)):
            yield ChatChunk(extra={"tool": "pc_do", "state": "running", "args": {"goal": text}})
            result = await self.tools.call("pc_do", {"goal": text})
            yield ChatChunk(extra={"tool": "pc_do", "state": "done", "result": result})
            lines = result.splitlines()
            reply = (lines[1] if len(lines) > 1 and result.startswith("PC task:") else result)
            reply = reply.strip() or "That didn't work."
            yield ChatChunk(content=reply)
            yield ChatChunk(done=True, done_reason="stop")
            await self._add(conversation_id, "assistant", reply, model="", status="ok")
            return
        # learned notes are general web facts (nothing private): Discord gets them too
        if self.reference is not None and not guest:
            try:
                ref = await self.reference(text)
            except Exception:  # noqa: BLE001 - a lookup never stops the answer
                log.exception("measurement lookup failed")
                ref = ""
            if ref:
                note = (note + "\n" if note else "") + ref
        if self.knowledge is not None and _HOWTO.search(text):
            try:
                found = await asyncio.to_thread(self.knowledge, text)
            except OSError:
                found = []
            if found:
                best = found[0][1][:1200]
                note = (note + "\n" if note else "") + (
                    "From your own learned notes (use if it helps, say it's from your notes):\n"
                    + best)
        model = await self.brain()
        # questions about live things (the stock bots, the printer) get the facts looked up in
        # code first: small brains often call the tool and then ignore what it said
        facts: list[str] = []
        if not guest and self.tools is not None:
            for name, args in fact_lookups(text):
                if name in self.tools.tools:
                    got = await self.tools.call(name, args)
                    facts.append(got)
                    yield ChatChunk(extra={"tool": name, "state": "done", "result": got})
            if facts:
                note = (note + "\n" if note else "") + (
                    "Live facts just looked up for this question (answer from these, with the "
                    "real names and numbers; don't call the tool again for it):\n"
                    + "\n".join(facts))
        messages = await self.build_messages(conversation_id, model, query=text, note=note,
                                             recall=remember and not guest)
        parts: list[str] = []
        status, tokens, tps = "stopped", None, None
        allowed: set[str] | None = None
        if guest and self.tools is not None:
            allowed = self.tools.guest_names() if guest_tools else set()
        if only_tools is not None and not guest_tools and self.tools is not None:
            allowed = only_tools & set(self.tools.tools)  # e.g. Discord: web search only
        if self.gates and self.tools is not None:
            recent = " ".join([text] + [str(m.get("content") or "")[:300]
                                        for m in messages[-6:] if m.get("role") != "system"])
            names = set(self.tools.tools) if allowed is None else set(allowed)
            for prefix, words in self.gates:
                if not words.search(recent):
                    names = {n for n in names if not n.startswith(prefix)}
            allowed = names
        schemas = ((self.tools.schemas(allowed) or None)
                   if self.tools and self.tools.tools else None)
        # False must be sent, not left out: qwen3 and other thinking models otherwise
        # reason silently first (about 10x slower for a one-line answer)
        think: bool | None = wants_thinking(text, voice) and await self.thinking_on()
        if not await self.router.can_think(model):
            think = None  # it can't think first and refuses the switch: leave it out
        empty = 0  # rounds that came back with nothing at all
        done: set[str] = set()  # tool calls already made for this message
        ran = False             # did any tool actually run for this message?
        repeats = 0
        try:
            for rnd in range(MAX_TOOL_ROUNDS + 1):
                if rnd == MAX_TOOL_ROUNDS or repeats >= 2:
                    schemas = None  # out of rounds, or going round in circles: answer now
                calls: list[ToolCall] = []
                said: list[str] = []
                raw: Any = None  # a cloud brain's own turn, sent back exactly as it came
                try:
                    budget = answer_budget(text, voice, think)
                    opts: dict[str, Any] = {"num_ctx": self.num_ctx, **VARIETY}
                    if budget and rnd == 0 and not schemas:
                        opts["num_predict"] = budget
                    elif budget:  # after a tool, room for the result plus a sentence
                        opts["num_predict"] = budget + 200
                    stream = self.router.chat(messages, model=model, tools=schemas,
                                              options=opts, think=think)
                    answer = drop_repeats(stream, said_before(messages))  # whole sentences
                    if guest:  # group chats ("Name: words"): no made-up turns
                        answer = drop_speaker_lines(answer, speakers(
                            [str(m["content"]) for m in messages if m.get("role") == "user"]))
                    async for chunk in answer:
                        calls.extend(chunk.tool_calls)
                        raw = chunk.extra.get("raw_content", raw)
                        parts.append(chunk.content)
                        said.append(chunk.content)
                        if chunk.done:
                            status, tokens, tps = "ok", chunk.eval_tokens, chunk.tokens_per_second
                        yield chunk
                except OllamaError as e:
                    if think is not None and "think" in str(e).lower() and not "".join(parts):
                        # this model can't think first (True) or rejects the switch (False):
                        # answer directly, or leave the choice to the model
                        think = False if think else None
                        continue
                    if schemas and "support tools" in str(e) and not "".join(parts):
                        schemas = None  # this model can't use tools: answer without them
                        continue
                    raise
                if not calls and schemas and not "".join(said).strip() and empty < 2:
                    # nothing at all: a small model's tool call in broken JSON, which Ollama
                    # drops. Ask again once, then let him answer in words without tools.
                    empty += 1
                    if empty == 2:
                        schemas = None
                    continue
                if not calls or self.tools is None:
                    missed = [f for f in facts if not grounded("".join(said), f)]
                    if missed:  # he answered without the facts he was given: show them
                        add = "\n\n" + "\n\n".join(missed)
                        parts.append(add)
                        yield ChatChunk(content=add)
                        ran = True
                    if (not ran and not guest and self.tools is not None
                            and claims_action("".join(said), text)):
                        parts.append(NOTHING_RAN)
                        yield ChatChunk(content=NOTHING_RAN)
                    break
                status = "stopped"
                turn: dict[str, Any] = {"role": "assistant", "content": "".join(said),
                                        "tool_calls": [{"function": {"name": c.name,
                                                                     "arguments": c.arguments}}
                                                       for c in calls[:4]]}
                if raw:
                    turn["_raw"] = raw
                messages.append(turn)
                for c in calls[:4]:
                    # what it works on (search words, web address…), for the live view
                    shown = {k: str(v)[:300] for k, v in (c.arguments or {}).items()}
                    yield ChatChunk(extra={"tool": c.name, "state": "running", "args": shown})
                    key = c.name + json.dumps(c.arguments or {}, sort_keys=True, default=str)
                    if key in done:  # a small model searching the same thing over and over
                        repeats += 1
                        result = ("Already done: its result is above. Don't call it again; "
                                  "answer the user now with what you have.")
                    elif allowed is not None and c.name not in allowed:
                        result = "Not allowed: other people can't use that."
                    elif c.name == "power" and not asked_for_power(
                            text, str((c.arguments or {}).get("action", ""))):
                        result = ("Not done: the user didn't ask to shut down, restart or sleep "
                                  "the PC. Only do that when they say it in plain words; "
                                  "don't ask them about it.")
                    else:
                        result = await self.tools.call(c.name, c.arguments)
                        if c.name in FACT_TOOLS:
                            facts.append(result)
                    done.add(key)
                    ran = True
                    yield ChatChunk(extra={"tool": c.name, "state": "done", "result": result})
                    messages.append({"role": "tool", "content": result, "tool_name": c.name})
                if think:
                    think = False  # he thought before choosing the tool; now just say the result
                                   # (thinking again every round doubled the wait)
        except OllamaError as e:
            status = "error"
            parts.append(f"\n\n[{e}]" if parts else f"[{e}]")
            raise
        finally:
            try:
                await self._add(conversation_id, "assistant", "".join(parts),
                                model=model, status=status, tokens=tokens, tps=tps)
            except KeyError:  # the chat was deleted meanwhile (e.g. Discord data wiped)
                log.info("reply not saved: its conversation was deleted")
        if asked is not None and status == "ok" and iv is not None:
            await iv.advance()
            if self.memory is not None:  # answers are personal by design: always learn
                task = asyncio.create_task(self.learn_from(
                    f'Asked: "{asked}"\nThe user answered: "{text}"', model))
                self._learning.add(task)
                task.add_done_callback(self._learning.discard)
        elif (status == "ok" and not fact and not guest and remember and self.memory is not None
                and _PERSONAL.search(text)):
            task = asyncio.create_task(self.learn_from(text, model))
            self._learning.add(task)
            task.add_done_callback(self._learning.discard)

    async def learn_from(self, text: str, model: str) -> list[str]:
        """Saves lasting facts from the user's message (same brain, so no model swap)."""
        if self.memory is None:
            return []
        try:
            parts = [c.content async for c in self.router.chat(
                [{"role": "system", "content": LEARN_PROMPT},
                 {"role": "user", "content": text[:1500]}],
                model=model, source="memory",
                # same num_ctx as chat: a different one makes Ollama reload the model
                options={"num_ctx": self.num_ctx, "num_predict": 120, "temperature": 0})]
        except OllamaError as e:
            log.info("memory learning skipped: %s", e)
            return []
        saved = []
        for f in parse_facts("".join(parts)):
            if await self.memory.learn(f) is not None:
                saved.append(f)
        return saved

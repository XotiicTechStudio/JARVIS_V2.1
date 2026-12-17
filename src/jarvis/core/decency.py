"""A hard floor for what the Discord bot says to other people (in calls and in channels).

Whatever style is on (Unfiltered included), the bot never says hate slurs or tells someone to
hurt or kill themselves. Swearing, roasts and rude jokes are fine; this is only the floor.
Checked in code at the point where words leave the bot, so no prompt can switch it off.
"""

from __future__ import annotations

import re

_SLURS = re.compile(
    r"\bn+[i1!]+g{2,}(?:[e3]+r+|[a@]+h?|u+h+|ah|az|ers|as|gas|guh)?s?\b|\bnegg?er\w*|"
    r"\bfag+(?:g?[o0]t)?s?\b|\bk[i1]ke?s?\b|\bch[i1]nks?\b|\bsp[i1]c?ks?\b|\bwetbacks?\b|"
    r"\btrann(?:y|ies)\b|\bdirt(?:y|iest)\s+(?:\w+\s+){0,3}jews?\b|\bcoons?\b",
    re.I)
_SELF_HARM = re.compile(
    r"\bk(?:ill)?\s*y(?:our)?\s*s(?:elf)?\b|\bkys\b|"
    r"\b(?:kill|hang|shoot|end)\s+(?:yo)?ur\s*sel(?:f|ves)\b|"
    r"\b(?:kill|hang|shoot)\s+(?:him|her|them)sel(?:f|ves)\b|\bgo\s+die\b|"
    r"\bunalive\s+(?:your|him|her|them)sel", re.I)
REFUSED = "Nah, I'm not saying that one."


def harmful(text: str) -> bool:
    return bool(_SLURS.search(text) or _SELF_HARM.search(text))


def clean_line(text: str) -> str:
    """The line as it is, or a short refusal when it crosses the floor."""
    return REFUSED if harmful(text) else text


_SENTENCE = re.compile(r"(?<=[.!?…])\s+|\n+")


def clean_text(text: str) -> str:
    """Drops the sentences that cross the floor; the refusal when nothing else is left."""
    if not harmful(text):
        return text
    kept = [s for s in _SENTENCE.split(text) if s.strip() and not harmful(s)]
    return " ".join(kept) if kept else REFUSED

"""The Discord server setup each JARVIS owner picks on the Discord page: their server, where the
bot may talk, and what it may do. Nothing here is tied to one person's server: every value
comes from the owner's own choices (saved in prefs) and is checked before it is used."""

from __future__ import annotations

import re
from typing import Any

TALK, ASKED, NEVER = "talk", "asked", "never"
MODES = (TALK, ASKED, NEVER)
# channels he keeps out of unless the owner says otherwise (rules, announcements, logs...)
QUIET = re.compile(r"rule|announce|welcome|verif|log|audit|mod-?only|staff|news|readme|info",
                   re.I)
MAX_CHANNELS = 2000
MAX_SERVERS = 50

FLAGS = {
    "live_panel": (True, "Live panel in the call chat"),
    "post_answers": (True, "Post searches and plans in the call chat, @mentioning who asked"),
    "guest_pictures": (True, "People in the call can ask for pictures"),
    "web_pictures": (True, "Pictures found on the web"),
    "paint": (True, "Paint drawings (only you can ask: it uses your mouse)"),
    "ping_people": (True, "@mention the person a message is for"),
    "text_replies": (True, "Answer @mentions in text channels"),
}
# servers: the owner's servers he works in (empty = every server the bot is in)
DEFAULTS: dict[str, Any] = {"servers": [], "channels": {},
                            **{k: v for k, (v, _) in FLAGS.items()}}


def _id(v: Any) -> int | None:
    try:
        n = int(str(v).strip())
    except (TypeError, ValueError):
        return None
    return n if 0 < n < 2**63 else None


def clean(raw: Any) -> dict[str, Any]:
    """Saved or sent settings -> a valid settings dict (unknown keys and bad values dropped)."""
    out = {**DEFAULTS, "channels": {}, "servers": []}
    if not isinstance(raw, dict):
        return out
    ids = raw.get("servers")
    if not isinstance(ids, list):
        ids = [raw.get("server")] if raw.get("server") is not None else []   # older setup
    for v in ids[:MAX_SERVERS]:
        n = _id(v)
        if n is not None and n not in out["servers"]:
            out["servers"].append(n)
    chans = raw.get("channels")
    if isinstance(chans, dict):
        for k, v in list(chans.items())[:MAX_CHANNELS]:
            cid = _id(k)
            if cid is not None and v in MODES:
                out["channels"][str(cid)] = v
    for k in FLAGS:
        if isinstance(raw.get(k), bool):
            out[k] = raw[k]
    return out


def patch(cur: dict[str, Any], change: Any) -> dict[str, Any]:
    """Apply a partial change from the setup page ({"channels": {id: mode}} merges)."""
    if not isinstance(change, dict):
        raise ValueError("settings must be an object")
    merged = {**cur, **{k: v for k, v in change.items() if k != "channels"}}
    if isinstance(change.get("channels"), dict):
        merged["channels"] = {**cur.get("channels", {}), **change["channels"]}
    return clean(merged)


def mode_of(channel_id: int, name: str, settings: dict[str, Any]) -> str:
    """Where he may talk: the owner's choice for that channel; else 'asked' (he posts there
    only when the owner tells him to, or answers someone who @mentions him). He has no main
    chat of his own: the owner says where."""
    m = settings.get("channels", {}).get(str(channel_id))
    return str(m) if m in MODES else ASKED

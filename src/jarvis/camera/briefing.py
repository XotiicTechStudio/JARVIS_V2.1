"""'Welcome back, boss': what happened while the owner was away, from real records only.

- NEXORA (weekdays only): today's paper results from the running app.
- The agents: Agent World's own job store, read-only (jobs started or finished, what each
  agent finished), even while Agent World is closed.
- JARVIS himself: his audit log and notifications since the owner left.
Nothing is made up: a part with no records says so or is left out.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

MAX_ITEMS = 3


def agent_world_db() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    return base / "XotiicTech" / "AgentWorldGlobe" / "jobs.sqlite"


def away_text(seconds: float) -> str:
    m = int(seconds // 60)
    if m < 60:
        return f"{m} minute{'s' if m != 1 else ''}"
    h, m = divmod(m, 60)
    return f"{h} hour{'s' if h != 1 else ''}" + (f" {m} minutes" if m else "")


def is_market_day(now: dt.datetime | None = None) -> bool:
    from jarvis.tools.worlds import NY

    d = (now or dt.datetime.now(dt.UTC)).astimezone(NY)
    return d.weekday() < 5


def nexora_text(wl: dict[str, Any] | None) -> str:
    if wl is None:
        return "NEXORA isn't running, so there are no trading results to read."
    rows = wl.get("symbols") or []
    if not rows:
        return "NEXORA has no bots on the watchlist today."
    net = float(wl.get("net") or 0)
    trades = sum(int(r.get("trades") or 0) for r in rows)
    ranked = sorted(rows, key=lambda r: float(r.get("net") or 0), reverse=True)
    best, worst = ranked[0], ranked[-1]
    word = "up" if net >= 0 else "down"
    parts = [f"NEXORA is {word} ${abs(net):.2f} on paper today over {trades} trades."]
    if float(best.get("net") or 0) > 0.005:
        parts.append(f"Best is {best.get('symbol')} at +${float(best['net']):.2f}.")
    if float(worst.get("net") or 0) < -0.005:
        parts.append(f"Weakest is {worst.get('symbol')} at -${abs(float(worst['net'])):.2f}.")
    holding = [str(r.get("symbol")) for r in rows if r.get("holding")]
    if holding:
        parts.append("Still holding " + ", ".join(holding[:4]) + ".")
    return " ".join(parts)


def agents_since(db: Path, since: float) -> dict[str, Any]:
    """Read-only look at Agent World's job store."""
    if not db.is_file():
        return {"found": False}
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=2)
    try:
        names = {}
        for aid, cfg in con.execute("select id, config from agents"):
            try:
                names[aid] = str(json.loads(cfg).get("name") or aid)
            except ValueError:
                names[aid] = aid
        runs = con.execute(
            "select goal, state, ok from agent_runs where created >= ? or "
            "coalesce(finished, 0) >= ? order by created desc limit 20", (since, since)).fetchall()
        done = con.execute(
            "select agent, text from agent_memory where ts >= ? and kind = 'task' "
            "order by ts desc limit 30", (since,)).fetchall()
    except sqlite3.Error:
        return {"found": False}
    finally:
        con.close()
    return {"found": True, "runs": [{"goal": g, "state": s, "ok": bool(o)} for g, s, o in runs],
            "finished": [(names.get(a, a), t) for a, t in done]}


def agents_text(info: dict[str, Any]) -> str:
    if not info.get("found"):
        return ""
    runs, fin = info.get("runs") or [], info.get("finished") or []
    if not runs and not fin:
        return "The agents had a quiet one: no jobs while you were gone."
    parts = []
    if runs:
        states = Counter(r["state"] for r in runs)
        said = ", ".join(f"{n} {s}" for s, n in states.most_common())
        parts.append(f"The agents had {len(runs)} job{'s' if len(runs) != 1 else ''} ({said}).")
        parts.append(f"Latest: {_short(runs[0]['goal'], 90)}.")
    if fin:
        who = Counter(n for n, _ in fin)
        top = ", ".join(f"{n} {c}" for n, c in who.most_common(MAX_ITEMS))
        parts.append(f"Tasks finished: {top}.")
    return " ".join(parts)


def own_text(actions: Iterable[tuple[str, str]], notes: Iterable[str]) -> str:
    """His own work: audit (action, outcome) pairs and notification titles since then."""
    acts = [a for a, o in actions if o in ("ok", "allowed", "done", "approved")]
    notes = list(notes)
    if not acts and not notes:
        return "On my side, nothing new."
    parts = []
    if acts:
        common = ", ".join(f"{_plain(a)}" + (f" {n} times" if n > 1 else "")
                           for a, n in Counter(acts).most_common(MAX_ITEMS))
        parts.append(f"I did {len(acts)} thing{'s' if len(acts) != 1 else ''}: {common}.")
    if notes:
        parts.append("Notices: " + "; ".join(_short(n, 60) for n in notes[:MAX_ITEMS]) + ".")
    return " ".join(parts)


def compose(address: str, away_s: float, nexora: str | None, agents: str, own: str,
            period_s: float | None = None) -> str:
    """away_s: how long you were gone; period_s: the time the news covers (default the same)."""
    lines = [f"Welcome back, {address}. You were gone {away_text(away_s)}." if away_s >= 600
             else f"Here, {address}. In the last {away_text(period_s or away_s)}:"]
    if nexora:
        lines.append(nexora)
    if agents:
        lines.append(agents)
    lines.append(own)
    return " ".join(lines)


def _short(text: str, n: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _plain(action: str) -> str:
    return action.removeprefix("tool:").replace("_", " ").replace(".", " ")

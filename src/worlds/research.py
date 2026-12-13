"""Strategy research: which bot settings hold up on days they never saw.

For every bot on the team and every bar length (1, 5 and 15 minutes), the bot lab's honest exam
(`botlab.prove`) picks settings on the older days only, then trades the newest days once, with
fees and slippage, and must beat both holding the stock and an average coin-flip bot. A change is
recommended only when it passes that exam; nothing is promoted on the training days' results.

Paper research only: it reads recorded real bars and never places an order.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

from worlds import bots as botcfg
from worlds.botlab import TEAM, prove
from worlds.trading.models import Bar

LENGTHS = (1, 5, 15)
# changes tried on top of each bot's own strategy (fields of StrategyConfig)
VARIANTS: dict[str, dict[str, Any]] = {
    "as is": {},
    "can short": {"allow_short": True},          # a falling market isn't only a wait
    "bigger target": {"target_r": 2.5},          # wins were no bigger than losses
}
LIVE_LENGTHS = {1: "1Min", 5: "5Min"}   # what a live bot can run on


def resample(bars: Sequence[Bar], minutes: int) -> list[Bar]:
    """Join 1-minute bars into `minutes`-long bars (never across a day: a session's first bar
    starts its own group)."""
    if minutes <= 1:
        return list(bars)
    out: list[Bar] = []
    cur: list[Bar] = []
    for b in bars:
        start = b.ts - timedelta(minutes=b.ts.minute % minutes, seconds=b.ts.second,
                                 microseconds=b.ts.microsecond)
        if cur and (start != _start(cur[0], minutes) or b.ts.date() != cur[0].ts.date()):
            out.append(_join(cur, minutes))
            cur = []
        cur.append(b)
    if cur:
        out.append(_join(cur, minutes))
    return out


def _start(b: Bar, minutes: int) -> Any:
    return b.ts - timedelta(minutes=b.ts.minute % minutes, seconds=b.ts.second,
                            microseconds=b.ts.microsecond)


def _join(group: list[Bar], minutes: int) -> Bar:
    return Bar(ts=_start(group[0], minutes), open=group[0].open,
               high=max(b.high for b in group), low=min(b.low for b in group),
               close=group[-1].close, volume=sum(b.volume for b in group))


def study(bars: dict[str, list[Bar]], team: dict[str, dict[str, Any]] | None = None,
          lengths: Sequence[int] = LENGTHS,
          progress: Callable[[str], None] = lambda _m: None,
          variants: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Every bot x bar length x variant through the exam. One row each."""
    variants = {"as is": {}} if variants is None else variants
    team = TEAM if team is None else team
    rows: list[dict[str, Any]] = []
    for key, t in team.items():
        src = bars.get(t["symbol"])
        if not src:
            continue
        base = botcfg.strategy_from_dict(t["strategy"])
        for m in lengths:
            bars_m = resample(src, m)
            for vname, change in variants.items():
                progress(f"{t['name']} on {m}-minute bars, {vname}")
                try:
                    r = prove(bars_m, replace(base, **change), t["symbol"], key)
                except Exception as e:  # noqa: BLE001 - one bot's failure doesn't stop the study
                    r = {"bot": key, "passed": False,
                         "verdict": f"couldn't test: {str(e)[:150]}", "exam": {}}
                rows.append({**r, "name": t["name"], "minutes": m, "variant": vname,
                             "change": change})
    return rows


def recommend(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per bot: the bar length (a live one) and settings that passed with the best exam profit,
    or "bench" when nothing passed. Chosen on the exam pass first, so luck on the training days
    can't win it."""
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = r["bot"]
        ok = r.get("passed") and r["minutes"] in LIVE_LENGTHS
        net = float((r.get("exam") or {}).get("net_pnl") or 0.0)
        cur = out.get(key)
        if ok and (cur is None or cur["action"] != "use" or net > cur["exam_net"]):
            out[key] = {"action": "use", "name": r["name"], "timeframe": LIVE_LENGTHS[r["minutes"]],
                        "variant": r.get("variant", "as is"), "change": r.get("change") or {},
                        "settings": r.get("settings") or {}, "exam_net": net,
                        "exam": r.get("exam"), "why": r.get("verdict")}
        elif cur is None:
            out[key] = {"action": "bench", "name": r["name"], "exam_net": net,
                        "why": "no bar length passed the exam: keep it off auto-trade"}
    return out


def save(path: Path, rows: list[dict[str, Any]], recs: dict[str, dict[str, Any]],
         at: float) -> None:
    path.write_text(json.dumps({"at": at, "rows": rows, "recommend": recs}, indent=1,
                               default=str), encoding="utf-8")

"""Performance numbers, computed only from recorded trades and the equity curve."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from worlds.trading.clock import session_date
from worlds.trading.models import Trade


def max_drawdown(equity: Sequence[float]) -> tuple[float, float]:
    """(largest peak-to-trough drop in money, the same as % of the peak)."""
    peak = -math.inf
    worst = worst_pct = 0.0
    for v in equity:
        peak = max(peak, v)
        dd = peak - v
        if dd > worst:
            worst, worst_pct = dd, 100.0 * dd / peak if peak > 0 else 0.0
    return worst, worst_pct


def summarize(
    trades: Sequence[Trade],
    curve: Sequence[tuple[datetime, float]] = (),
    start_cash: float = 0.0,
    bars_in_market: int = 0,
    bars_total: int = 0,
) -> dict[str, Any]:
    pnls = [t.pnl for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    gross_win, gross_loss = sum(wins), -sum(losses)
    out: dict[str, Any] = {
        "trades": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": 100.0 * len(wins) / len(trades) if trades else None,
        "net_pnl": round(sum(pnls), 2),
        "fees": round(sum(t.fees for t in trades), 2),
        "avg_trade": round(sum(pnls) / len(pnls), 2) if pnls else None,
        "avg_win": round(gross_win / len(wins), 2) if wins else None,
        "avg_loss": round(-gross_loss / len(losses), 2) if losses else None,
        "largest_win": round(max(wins), 2) if wins else None,
        "largest_loss": round(min(losses), 2) if losses else None,
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else None,
        "avg_hold_minutes": round(sum(t.hold_minutes for t in trades) / len(trades), 1)
        if trades
        else None,
        "exposure_pct": round(100.0 * bars_in_market / bars_total, 1) if bars_total else None,
    }
    if start_cash > 0:
        out["return_pct"] = round(100.0 * sum(pnls) / start_cash, 2)
    if curve:
        dd, dd_pct = max_drawdown([v for _, v in curve])
        out["max_drawdown"] = round(dd, 2)
        out["max_drawdown_pct"] = round(dd_pct, 2)
        out["sharpe"] = sharpe([v for _, v in curve], [t for t, _ in curve])
    return out


def sharpe(equity: Sequence[float], times: Sequence[datetime]) -> float | None:
    """Annualised Sharpe of daily returns (end-of-day equity), risk-free rate 0. Needs 5+ days."""
    closes: dict[Any, float] = {}
    for t, v in zip(times, equity, strict=True):
        closes[session_date(t)] = v
    vals = list(closes.values())
    if len(vals) < 6:
        return None
    rets = [b / a - 1 for a, b in zip(vals, vals[1:], strict=False) if a > 0]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    if var <= 0:
        return None
    return round(mean / math.sqrt(var) * math.sqrt(252), 2)

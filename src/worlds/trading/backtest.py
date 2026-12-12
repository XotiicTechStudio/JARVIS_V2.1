"""Backtester and walk-forward testing.

No look-ahead: a signal is decided at a bar's close and filled at the NEXT bar's open (plus
slippage). Stops and targets are checked against each later bar's high/low; when one bar touches
both, the stop is assumed to have hit first (the conservative choice). Positions are closed 5
minutes before the close (no overnight risk). Every entry, skip and exit records its reason.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from worlds.trading.broker import Costs, PaperBroker
from worlds.trading.clock import session_date
from worlds.trading.engine import Book, BotEngine, Event
from worlds.trading.metrics import summarize
from worlds.trading.models import Bar, Trade
from worlds.trading.risk import PROFILES, RiskManager, RiskProfile
from worlds.trading.strategies import Context, StrategyConfig


@dataclass
class Result:
    trades: list[Trade]
    curve: list[tuple[datetime, float]]
    events: list[Event]
    metrics: dict[str, Any]
    config: StrategyConfig
    profile: RiskProfile
    start_cash: float
    notes: list[str] = field(default_factory=list)


def bar_length(bars: Sequence[Bar]) -> timedelta:
    gaps = sorted(b.ts - a.ts for a, b in zip(bars, bars[1:], strict=False))
    return gaps[len(gaps) // 2] if gaps else timedelta(minutes=1)


def run(
    bars: Sequence[Bar],
    cfg: StrategyConfig,
    *,
    symbol: str = "QQQ",
    bot: str = "backtest",
    profile: RiskProfile | None = None,
    start_cash: float = 10_000.0,
    costs: Costs | None = None,
    trade_from: datetime | None = None,
    trade_until: datetime | None = None,
    allow_short: bool = False,
) -> Result:
    """Simulate one bot on one symbol. Bars before `trade_from` only warm up the indicators."""
    profile = profile or PROFILES["medium"]
    if len(bars) < 60:
        raise ValueError("need at least 60 bars (EMA50 has to warm up)")
    ctx = Context(bars)
    risk = RiskManager(profile, max_data_age=timedelta(days=3650), allow_short=allow_short)
    broker = PaperBroker(costs)
    book = Book(start_cash)
    events: list[Event] = []
    step = bar_length(bars)
    eng = BotEngine(bot, symbol, cfg, risk, broker, book, step, "backtest", on_event=events.append)
    curve: list[tuple[datetime, float]] = []
    in_market = counted = 0
    for i, bar in enumerate(bars):
        active = (trade_from is None or bar.ts >= trade_from) and (
            trade_until is None or bar.ts < trade_until
        )
        eng.on_bar(ctx, i, can_signal=active)
        if active:
            counted += 1
            in_market += eng.position is not None
            curve.append((bar.ts + step, round(book.equity(), 2)))
    if eng.position is not None:  # data ended with a position open: close at the last close
        eng._close(bars[-1].close, bars[-1].ts + step, "end of data")
        if curve:
            curve[-1] = (curve[-1][0], round(book.equity(), 2))
    trades = eng.trades
    metrics = summarize(trades, curve, start_cash, in_market, counted)
    notes = [
        f"Fills at next bar open with {broker.costs.slippage_bps:g} bps slippage; "
        f"fee {broker.costs.fee_per_share:g}/share (min {broker.costs.fee_min:g}).",
        "Stop assumed hit first when a bar touches both stop and target.",
        "Market holidays/early closes are not modelled; positions close 5 min before 16:00 ET.",
    ]
    return Result(trades, curve, events, metrics, cfg, profile, start_cash, notes)


def walk_forward(
    bars: Sequence[Bar],
    cfg: StrategyConfig,
    grid: dict[str, Sequence[Any]],
    folds: int = 4,
    min_trades: int = 3,
    **kw: Any,
) -> dict[str, Any]:
    """Pick parameters on one block of days, then test them on the NEXT block, which the choice
    never saw. Only the out-of-sample (test) results count as evidence."""
    days = sorted({session_date(b.ts) for b in bars})
    if len(days) < folds + 1:
        raise ValueError(f"need at least {folds + 1} trading days for {folds} folds")
    size = len(days) // (folds + 1)
    blocks = [days[k * size : (k + 1) * size] for k in range(folds + 1)]
    starts = {d: next(b.ts for b in bars if session_date(b.ts) == d) for d in days}
    keys = list(grid)
    combos = [
        dict(zip(keys, vals, strict=True)) for vals in itertools.product(*(grid[k] for k in keys))
    ]
    out_trades: list[Trade] = []
    report: list[dict[str, Any]] = []
    for k in range(folds):
        train, test = blocks[k], blocks[k + 1]
        t0, t1 = starts[train[0]], starts[test[0]]
        t2 = starts[blocks[k + 2][0]] if k + 2 < len(blocks) else None
        best, best_pnl = None, float("-inf")
        for c in combos:
            res = run(bars, _apply(cfg, c), trade_from=t0, trade_until=t1, **kw)
            if res.metrics["trades"] >= min_trades and res.metrics["net_pnl"] > best_pnl:
                best, best_pnl = c, res.metrics["net_pnl"]
        if best is None:
            report.append({"fold": k + 1, "params": None, "note": "no setting had enough trades"})
            continue
        test_res = run(bars, _apply(cfg, best), trade_from=t1, trade_until=t2, **kw)
        out_trades += test_res.trades
        report.append(
            {
                "fold": k + 1,
                "params": best,
                "train_pnl": round(best_pnl, 2),
                "test": test_res.metrics,
                "train_days": [str(train[0]), str(train[-1])],
                "test_days": [str(test[0]), str(test[-1])],
            }
        )
    return {"folds": report, "out_of_sample": summarize(out_trades)}


def _apply(cfg: StrategyConfig, params: dict[str, Any]) -> StrategyConfig:
    from dataclasses import fields, replace

    names = {f.name for f in fields(StrategyConfig)}
    top = {k: v for k, v in params.items() if k in names}
    rest = {k: v for k, v in params.items() if k not in names}
    return replace(cfg, **top).with_params(**rest) if rest else replace(cfg, **top)

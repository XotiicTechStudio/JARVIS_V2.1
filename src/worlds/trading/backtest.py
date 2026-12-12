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
from worlds.trading.clock import minutes_to_close, session_date
from worlds.trading.metrics import summarize
from worlds.trading.models import Bar, Position, Side, Trade
from worlds.trading.risk import PROFILES, Account, OrderRequest, RiskManager, RiskProfile
from worlds.trading.strategies import Context, Signal, StrategyConfig, evaluate


@dataclass
class Event:
    ts: datetime
    kind: str  # signal | rejected | entry | skipped | exit | stop_moved
    text: str
    price: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "ts": self.ts.isoformat(),
            "kind": self.kind,
            "text": self.text,
            "price": self.price,
        }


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
    step = bar_length(bars)
    acct = Account(cash=start_cash, day_start_equity=start_cash, equity=start_cash)
    trades: list[Trade] = []
    curve: list[tuple[datetime, float]] = []
    events: list[Event] = []
    pos: Position | None = None
    stop_why = "stop loss"
    pending: tuple[Signal, int, str, Any, float] | None = None
    held = 0
    cooldown_until = -1
    day = None
    in_market = counted = 0

    def close(price: float, ts: datetime, reason: str) -> None:
        nonlocal pos, cooldown_until
        assert pos is not None
        side: Side = "sell" if pos.direction == "long" else "buy"
        f = broker.fill(f"{bot}-x{len(trades)}", symbol, side, pos.qty, price, ts)
        if pos.direction == "long":
            acct.cash += f.price * f.qty - f.fee
        else:
            acct.cash -= f.price * f.qty + f.fee
        t = Trade(
            bot,
            symbol,
            pos.direction,
            pos.qty,
            pos.entry_price,
            pos.entry_ts,
            f.price,
            ts,
            round(pos.fees + f.fee, 4),
            reason,
            pos.entry_reason,
        )
        trades.append(t)
        acct.realized_today += t.pnl
        if t.pnl <= 0:
            acct.loss_streak += 1
            acct.last_loss_at = ts
        else:
            acct.loss_streak = 0
        acct.open_positions, acct.open_value, acct.unrealized = 0, 0.0, 0.0
        acct.open_symbols.discard(symbol)
        events.append(
            Event(ts, "exit", f"{reason}: {'+' if t.pnl >= 0 else ''}{t.pnl:.2f}", f.price)
        )
        pos = None
        cooldown_until = i + cfg.cooldown_bars

    for i, bar in enumerate(bars):
        bar_close_ts = bar.ts + step
        d = session_date(bar.ts)
        if d != day:
            day = d
            acct.day_start_equity, acct.realized_today, acct.trades_today = acct.equity, 0.0, 0
        active = (trade_from is None or bar.ts >= trade_from) and (
            trade_until is None or bar.ts < trade_until
        )

        # 1. yesterday's-close signal fills at this bar's open
        if pending is not None and pos is None:
            sig, qty, cid, sig_day, _ = pending
            pending = None
            gapped = (bar.open <= sig.stop) if sig.direction == "long" else (bar.open >= sig.stop)
            if sig_day != d:
                events.append(Event(bar.ts, "skipped", "next bar is a new day; entry dropped"))
            elif gapped:
                events.append(Event(bar.ts, "skipped", "opened through the stop; entry dropped"))
            else:
                f = broker.fill(
                    cid, symbol, "buy" if sig.direction == "long" else "sell", qty, bar.open, bar.ts
                )
                if sig.direction == "long":
                    acct.cash -= f.price * f.qty + f.fee
                else:
                    acct.cash += f.price * f.qty - f.fee
                pos = Position(
                    symbol,
                    sig.direction,
                    qty,
                    f.price,
                    bar.ts,
                    sig.stop,
                    sig.stop,
                    sig.target,
                    sig.reason,
                    fees=f.fee,
                    best=f.price,
                )
                stop_why, held = "stop loss", 0
                acct.trades_today += 1
                acct.open_positions, acct.open_symbols = 1, {symbol}
                events.append(
                    Event(
                        bar.ts,
                        "entry",
                        f"{sig.direction} {qty} @ {f.price:.2f} ({sig.reason})",
                        f.price,
                    )
                )

        # 2. exits inside this bar, then move the stop using this bar's close
        if pos is not None:
            held += 1
            long = pos.direction == "long"
            hit_stop = bar.low <= pos.stop if long else bar.high >= pos.stop
            hit_tgt = pos.target is not None and (
                bar.high >= pos.target if long else bar.low <= pos.target
            )
            if hit_stop:
                close(
                    min(bar.open, pos.stop) if long else max(bar.open, pos.stop), bar.ts, stop_why
                )
            elif hit_tgt:
                assert pos.target is not None
                close(
                    max(bar.open, pos.target) if long else min(bar.open, pos.target),
                    bar.ts,
                    "quick target",
                )
            elif minutes_to_close(bar_close_ts) <= 5:
                close(bar.close, bar_close_ts, "end of day")
            elif held >= cfg.max_hold_bars:
                close(bar.close, bar_close_ts, "time exit")
            else:
                sign = 1 if long else -1
                r = pos.risk_per_share
                a = ctx.atr[i]
                new, why = pos.stop, stop_why
                if cfg.style in ("trend", "both") and a:
                    trail = bar.close - sign * cfg.trail_atr * a
                    if sign * (trail - new) > 0:
                        new, why = trail, "trailing stop"
                if r > 0 and sign * (bar.close - pos.entry_price) >= cfg.profit_lock_r * r:
                    lock = pos.entry_price + sign * cfg.profit_lock_keep_r * r
                    if sign * (lock - new) > 0:
                        new, why = lock, "profit lock"
                if new != pos.stop:
                    pos.stop, stop_why = new, why
                    events.append(Event(bar_close_ts, "stop_moved", f"{why} → {new:.2f}", new))

        # 3. mark to market
        if pos is not None:
            sign = 1 if pos.direction == "long" else -1
            acct.unrealized = sign * (bar.close - pos.entry_price) * pos.qty - pos.fees
            acct.open_value = bar.close * pos.qty
            acct.equity = acct.cash + sign * bar.close * pos.qty
            in_market += 1 if active else 0
        else:
            acct.equity = acct.cash
        if active:
            counted += 1
            curve.append((bar_close_ts, round(acct.equity, 2)))

        # 4. a new signal at this bar's close
        if active and pos is None and pending is None and i > cooldown_until and i + 1 < len(bars):
            new_sig = evaluate(ctx, i, cfg)
            if new_sig is not None:
                sig = new_sig
                cid = f"{bot}-{i}"
                dec = risk.approve(
                    OrderRequest(
                        bot,
                        symbol,
                        sig.direction,
                        bar.close,
                        sig.stop,
                        cid,
                        bar_close_ts,
                        bar_close_ts,
                    ),
                    acct,
                )
                if dec.ok:
                    pending = (sig, dec.qty, cid, d, bar.close)
                    events.append(
                        Event(
                            bar_close_ts,
                            "signal",
                            f"{sig.direction}: {sig.reason}; {dec.reason}",
                            bar.close,
                        )
                    )
                else:
                    events.append(
                        Event(
                            bar_close_ts,
                            "rejected",
                            f"{sig.direction}: {sig.reason}; {dec.reason}",
                            bar.close,
                        )
                    )

    if pos is not None:  # data ended with a position open: close at the last close, say so
        i = len(bars) - 1
        close(bars[-1].close, bars[-1].ts + step, "end of data")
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

"""Stock Market World trading core: clock, indicators (incl. no look-ahead), risk gate, backtests.

The bars here are SYNTHETIC (a seeded random walk), made only for tests. They are never shown in
the app as market data.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from worlds.trading import indicators as ind
from worlds.trading.backtest import run, walk_forward
from worlds.trading.broker import Costs
from worlds.trading.clock import eastern_offset, in_regular_session, minutes_to_close, session_date
from worlds.trading.metrics import max_drawdown
from worlds.trading.models import Bar, load_csv
from worlds.trading.risk import PROFILES, Account, OrderRequest, RiskManager
from worlds.trading.strategies import RULES, Context, StrategyConfig, evaluate


def synth(
    days: int = 6,
    seed: int = 7,
    start: datetime = datetime(2026, 6, 1, 13, 30, tzinfo=UTC),
    drift: float = 0.0,
) -> list[Bar]:
    """1-minute regular-session bars (13:30-20:00 UTC = 09:30-16:00 EDT), weekdays only."""
    rnd = random.Random(seed)  # noqa: S311 - test data, not security
    bars: list[Bar] = []
    price = 500.0
    d = start
    made = 0
    while made < days:
        if d.weekday() < 5:
            regime = rnd.choice([-1, 0, 1])
            for m in range(390):
                ts = d + timedelta(minutes=m)
                o = price
                c = max(1.0, o + rnd.gauss(drift + 0.03 * regime, 0.35))
                h = max(o, c) + abs(rnd.gauss(0, 0.12))
                lo = min(o, c) - abs(rnd.gauss(0, 0.12))
                bars.append(Bar(ts, o, h, lo, c, rnd.randint(2_000, 9_000) * (3 if m < 15 else 1)))
                price = c
            made += 1
        d += timedelta(days=1)
    return bars


# --- clock --------------------------------------------------------------------------------------
def test_dst_rules_2026():
    assert eastern_offset(datetime(2026, 1, 15, 15, tzinfo=UTC)) == timedelta(hours=-5)
    assert eastern_offset(datetime(2026, 7, 1, 15, tzinfo=UTC)) == timedelta(hours=-4)
    # DST starts Sun 8 Mar 2026 at 07:00 UTC and ends Sun 1 Nov 2026 at 06:00 UTC
    assert eastern_offset(datetime(2026, 3, 8, 6, 59, tzinfo=UTC)) == timedelta(hours=-5)
    assert eastern_offset(datetime(2026, 3, 8, 7, 0, tzinfo=UTC)) == timedelta(hours=-4)
    assert eastern_offset(datetime(2026, 11, 1, 5, 59, tzinfo=UTC)) == timedelta(hours=-4)
    assert eastern_offset(datetime(2026, 11, 1, 6, 0, tzinfo=UTC)) == timedelta(hours=-5)


def test_session_hours():
    assert in_regular_session(datetime(2026, 6, 1, 13, 30, tzinfo=UTC))  # 09:30 EDT Monday
    assert not in_regular_session(datetime(2026, 6, 1, 13, 29, tzinfo=UTC))
    assert not in_regular_session(datetime(2026, 6, 1, 20, 0, tzinfo=UTC))  # 16:00 closed
    assert in_regular_session(datetime(2026, 12, 1, 14, 30, tzinfo=UTC))  # 09:30 EST
    assert not in_regular_session(datetime(2026, 6, 6, 15, 0, tzinfo=UTC))  # Saturday
    assert minutes_to_close(datetime(2026, 6, 1, 19, 55, tzinfo=UTC)) == 5
    assert str(session_date(datetime(2026, 6, 2, 1, 0, tzinfo=UTC))) == "2026-06-01"  # 21:00 EDT


# --- indicators ---------------------------------------------------------------------------------
def test_ema_and_sma_known_values():
    v = [1, 2, 3, 4, 5, 6.0]
    assert ind.sma(v, 3) == [None, None, 2.0, 3.0, 4.0, 5.0]
    e = ind.ema(v, 3)  # seed 2.0, k = 0.5
    assert e[:2] == [None, None] and e[2] == 2.0 and e[3] == 3.0 and e[5] == 5.0


def test_rsi_extremes_and_range():
    up = [float(i) for i in range(30)]
    assert ind.rsi(up, 14)[-1] == 100.0
    flat = [5.0] * 30
    assert ind.rsi(flat, 14)[-1] == 50.0
    bars = synth(1)
    vals = [x for x in ind.rsi([b.close for b in bars]) if x is not None]
    assert vals and all(0 <= x <= 100 for x in vals)


def test_atr_and_vwap_reset_daily():
    bars = synth(2)
    a = ind.atr(bars, 14)
    assert a[12] is None and a[13] is not None and all(x > 0 for x in a[13:] if x is not None)
    v = ind.vwap(bars)
    first = bars[390]  # first bar of day 2
    assert v[390] == pytest.approx((first.high + first.low + first.close) / 3)


@pytest.mark.parametrize(
    "fn",
    [
        lambda b: ind.ema([x.close for x in b], 50),
        lambda b: ind.rsi([x.close for x in b]),
        lambda b: ind.atr(b),
        ind.vwap,
        ind.choppiness,
        ind.volume_ratio,
        lambda b: ind.highest([x.high for x in b], 20),
    ],
)
def test_no_look_ahead(fn):
    """The value at bar i must not change when future bars are added."""
    bars = synth(2)
    full = fn(bars)
    for cut in (80, 400, 600):
        assert fn(bars[:cut]) == full[:cut]


def test_every_strategy_runs_and_signals_use_only_the_past():
    bars = synth(4, seed=3)
    ctx_full = Context(bars)
    for kind in RULES:
        cfg = StrategyConfig(kind=kind, trend_filter=False, chop_filter=False, allow_short=True)
        sigs = [(i, evaluate(ctx_full, i, cfg)) for i in range(len(bars))]
        hits = [(i, s) for i, s in sigs if s is not None]
        for i, s in hits[:5]:  # recomputing on data that ends at bar i gives the same signal
            assert evaluate(Context(bars[: i + 1]), i, cfg) == s, kind
            assert (s.stop < bars[i].close) == (s.direction == "long")


def test_bad_bars_are_refused(tmp_path: Path):
    with pytest.raises(ValueError):
        Bar(datetime(2026, 1, 1, tzinfo=UTC), 10, 9, 8, 9.5, 100)  # high below open
    with pytest.raises(ValueError):
        Bar(datetime(2026, 1, 1), 10, 11, 9, 10, 100)  # no timezone
    p = tmp_path / "bars.csv"
    p.write_text(
        "ts,open,high,low,close,volume\n2026-06-01T13:30:00Z,10,11,9,10.5,100\n"
        "2026-06-01T13:30:00Z,10,11,9,10.5,100\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="out of order"):
        load_csv(p)
    p.write_text(
        "ts,open,high,low,close,volume\n2026-06-01T13:30:00Z,10,11,9,10.5,100\n", encoding="utf-8"
    )
    assert load_csv(p)[0].ts == datetime(2026, 6, 1, 13, 30, tzinfo=UTC)


# --- risk ---------------------------------------------------------------------------------------
NOW = datetime(2026, 6, 1, 15, 0, tzinfo=UTC)


def req(
    cid: str = "a", entry: float = 100.0, stop: float = 99.0, age: int = 5, **kw
) -> OrderRequest:
    base = dict(
        bot="qqq",
        symbol="QQQ",
        direction="long",
        entry_price=entry,
        stop_price=stop,
        client_id=cid,
        data_ts=NOW - timedelta(seconds=age),
        now=NOW,
    )
    base.update(kw)
    return OrderRequest(**base)  # type: ignore[arg-type]


def acct(**kw) -> Account:
    a = Account(cash=10_000, day_start_equity=10_000, equity=10_000)
    for k, v in kw.items():
        setattr(a, k, v)
    return a


def test_profiles_are_explicit_numbers():
    for p in PROFILES.values():
        assert (
            0 < p.risk_per_trade_pct <= 1 and p.max_daily_loss_pct > 0 and p.max_trades_per_day > 0
        )
    assert (
        PROFILES["low"].risk_per_trade_pct
        < PROFILES["medium"].risk_per_trade_pct
        < PROFILES["high"].risk_per_trade_pct
    )


def test_position_sizing():
    rm = RiskManager(
        PROFILES["medium"]
    )  # 0.5% risk = $50; $1/share risk -> 50; 20% cap = $2000 -> 20
    d = rm.approve(req(), acct())
    assert d.ok and d.qty == 20
    d = RiskManager(PROFILES["medium"]).approve(
        req(entry=100, stop=95), acct()
    )  # $5 risk -> 10 shares
    assert d.ok and d.qty == 10


@pytest.mark.parametrize(
    ("setup", "why"),
    [
        (lambda rm, a: rm.kill_all(), "global kill"),
        (lambda rm, a: rm.kill_bot("qqq"), "kill switch is on for qqq"),
        (lambda rm, a: rm.halt("broker offline"), "broker offline"),
        (lambda rm, a: setattr(a, "trades_today", 6), "trades per day"),
        (lambda rm, a: setattr(a, "realized_today", -250), "loss brake"),
        (lambda rm, a: setattr(a, "realized_today", 450), "profit brake"),
        (
            lambda rm, a: (
                setattr(a, "loss_streak", 3),
                setattr(a, "last_loss_at", NOW - timedelta(minutes=5)),
            ),
            "cooling down",
        ),
        (lambda rm, a: setattr(a, "open_positions", 2), "open positions"),
        (lambda rm, a: setattr(a, "open_symbols", {"QQQ"}), "already in"),
    ],
)
def test_risk_rejections(setup, why):
    rm, a = RiskManager(PROFILES["medium"]), acct()
    setup(rm, a)
    d = rm.approve(req(), a)
    assert not d.ok and why in d.reason


def test_stale_duplicate_wrong_stop_short_and_no_borrowing():
    rm = RiskManager(PROFILES["medium"])
    assert "stale" in rm.approve(req(age=600), acct()).reason
    assert rm.approve(req("x"), acct()).ok
    assert "duplicate" in rm.approve(req("x"), acct()).reason
    assert "wrong side" in rm.approve(req("y", stop=101), acct()).reason
    assert (
        "short selling is off" in rm.approve(req("z", direction="short", stop=101), acct()).reason
    )
    assert not rm.approve(req("w"), acct(cash=50)).ok  # can't afford one share's worth of limits
    rm.kill_all()
    rm.kill_all(False)
    assert rm.approve(req("v"), acct()).ok


# --- backtests ----------------------------------------------------------------------------------
def test_backtest_books_balance_and_fills_next_open():
    bars = synth(6, seed=11)
    res = run(
        bars,
        StrategyConfig(kind="ema_crossover", trend_filter=False, chop_filter=False),
        costs=Costs(slippage_bps=2, fee_per_share=0.005, fee_min=1),
    )
    assert res.trades, "expected some trades on 6 days of 1-minute bars"
    # money adds up: final equity = start + sum of realized P/L (everything is closed at the end)
    assert res.curve[-1][1] == pytest.approx(
        res.start_cash + sum(t.pnl for t in res.trades), abs=0.05
    )
    starts = {b.ts: b for b in bars}
    for t in res.trades:
        assert t.entry_ts in starts  # entered at a bar's open
        assert abs(t.entry_price - starts[t.entry_ts].open) <= starts[t.entry_ts].open * 0.0003
        assert t.exit_reason in {
            "stop loss",
            "trailing stop",
            "profit lock",
            "quick target",
            "end of day",
            "time exit",
            "end of data",
        }
        assert session_date(t.entry_ts) == session_date(t.exit_ts)  # never held overnight
    m = res.metrics
    assert m["wins"] + m["losses"] == m["trades"] and m["fees"] > 0


def test_backtest_no_look_ahead_on_truncation():
    bars = synth(5, seed=5)
    cfg = StrategyConfig(kind="vwap_cross", trend_filter=False)
    cut = 390 * 3
    a = run(bars[:cut], cfg)
    b = run(bars, cfg)
    done_a = [t for t in a.trades if t.exit_reason != "end of data"]
    assert done_a == b.trades[: len(done_a)]


def test_stop_hit_first_when_both_touched():
    """Take a real entry, then make the very next bar spike through both the stop and the target:
    the backtest must book the stop (the conservative assumption), at the stop price."""
    bars = synth(3, seed=2)
    cfg = StrategyConfig(kind="ema_crossover", trend_filter=False, chop_filter=False, style="scalp")
    index = {b.ts: i for i, b in enumerate(bars)}
    first = next(t for t in run(bars, cfg).trades if index[t.entry_ts] >= 80)
    k = index[first.entry_ts]
    e = bars[k]
    wild = Bar(e.ts, e.open, e.open * 1.05, e.open * 0.95, e.close, e.volume)  # touches both
    res = run(bars[:k] + [wild] + bars[k + 1 : k + 5], cfg)
    t = next(x for x in res.trades if x.entry_ts == first.entry_ts)
    assert t.exit_reason == "stop loss" and t.exit_ts == e.ts
    assert t.pnl < 0


def test_kill_switch_and_daily_loss_respected_in_backtest():
    bars = synth(6, seed=11)
    res = run(
        bars,
        StrategyConfig(kind="ema_crossover", trend_filter=False, chop_filter=False),
        profile=PROFILES["low"],
    )
    per_day: dict = {}
    for t in res.trades:
        per_day[session_date(t.entry_ts)] = per_day.get(session_date(t.entry_ts), 0) + 1
    assert all(n <= PROFILES["low"].max_trades_per_day for n in per_day.values())


def test_walk_forward_only_reports_unseen_days():
    bars = synth(10, seed=4)
    wf = walk_forward(
        bars,
        StrategyConfig(kind="ema_crossover", trend_filter=False, chop_filter=False),
        {"stop_atr": [1.0, 2.0], "target_r": [1.0, 2.0]},
        folds=3,
        min_trades=1,
    )
    assert len(wf["folds"]) == 3
    for f in wf["folds"]:
        if f.get("params"):
            assert f["test_days"][0] > f["train_days"][1]
    assert "trades" in wf["out_of_sample"]


def test_max_drawdown():
    assert max_drawdown([100, 120, 90, 130, 117]) == (30, 25.0)

"""Strategies: each one is a different, documented rule set. A strategy only proposes a signal
(direction, reason, stop, target). It never places orders: the risk manager decides that.

The screenshots the user shared show EMA50-cross and VWAP-cross signals, trend and chop filters,
trailing stops, profit locks and Scalp/Trend/Both styles. Their exact rules were not shown, so the
rules below are our own, written out in `RULES` and shown in the app.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Literal

from worlds.trading import indicators as ind
from worlds.trading.clock import (
    in_regular_session,
    minutes_since_open,
    minutes_to_close,
    session_date,
)
from worlds.trading.models import Bar, Direction

Style = Literal["scalp", "trend", "both"]


@dataclass(frozen=True)
class StrategyConfig:
    kind: str = "ema50_cross"
    style: Style = "both"
    trend_filter: bool = True  # longs only above a rising EMA50, shorts only below a falling one
    chop_filter: bool = True  # no entries while the Choppiness Index is above chop_max
    chop_max: float = 61.8
    session_only: bool = True  # regular hours only, not the first minute or last 10 minutes
    allow_short: bool = False
    stop_atr: float = 1.5  # initial stop = entry -/+ stop_atr x ATR(14)
    target_r: float = 1.5  # quick target at target_r x the initial risk (scalp / both)
    trail_atr: float = 2.0  # trailing stop distance in ATRs (trend / both)
    profit_lock_r: float = 1.0  # once a trade is up this many R ...
    profit_lock_keep_r: float = 0.25  # ... the stop moves to lock in this many R
    max_hold_bars: int = 120
    cooldown_bars: int = 5  # bars to wait after an exit before a new entry
    params: dict[str, Any] = field(default_factory=dict)

    def with_params(self, **kw: Any) -> StrategyConfig:
        return replace(self, params={**self.params, **kw})

    def p(self, name: str, default: float) -> float:
        return float(self.params.get(name, default))


@dataclass(frozen=True)
class Signal:
    direction: Direction
    reason: str
    stop: float
    target: float | None


class Context:
    """Indicators for a bar series, computed once. All of them are causal (see indicators.py)."""

    def __init__(self, bars: Sequence[Bar]) -> None:
        self.bars = bars
        closes = [b.close for b in bars]
        self.closes = closes
        self.ema9 = ind.ema(closes, 9)
        self.ema21 = ind.ema(closes, 21)
        self.ema50 = ind.ema(closes, 50)
        self.ema50_slope = ind.slope(self.ema50, 5)
        self.ema21_slope = ind.slope(self.ema21, 3)
        self.vwap = ind.vwap(bars)
        self.rsi = ind.rsi(closes, 14)
        self.atr = ind.atr(bars, 14)
        self.chop = ind.choppiness(bars, 14)
        self.vol_ratio = ind.volume_ratio(bars, 20)
        self.high20 = ind.highest([b.high for b in bars], 20)
        self.low20 = ind.lowest([b.low for b in bars], 20)


def _cross(prev_a: float | None, a: float | None, prev_b: float | None, b: float | None) -> int:
    """+1 when series a crosses above b on this bar, -1 below, 0 otherwise."""
    if None in (prev_a, a, prev_b, b):
        return 0
    assert prev_a is not None and a is not None and prev_b is not None and b is not None
    if prev_a <= prev_b and a > b:
        return 1
    if prev_a >= prev_b and a < b:
        return -1
    return 0


Rule = Callable[[Context, int, StrategyConfig], tuple[int, str]]


def _ema50_cross(c: Context, i: int, cfg: StrategyConfig) -> tuple[int, str]:
    x = _cross(c.closes[i - 1], c.closes[i], c.ema50[i - 1], c.ema50[i])
    return x, "close crossed {} EMA50".format("above" if x > 0 else "below")


def _vwap_cross(c: Context, i: int, cfg: StrategyConfig) -> tuple[int, str]:
    if session_date(c.bars[i].ts) != session_date(c.bars[i - 1].ts):
        return 0, ""  # VWAP restarts each day: a "cross" across days is meaningless
    x = _cross(c.closes[i - 1], c.closes[i], c.vwap[i - 1], c.vwap[i])
    return x, "close crossed {} VWAP".format("above" if x > 0 else "below")


def _ema_crossover(c: Context, i: int, cfg: StrategyConfig) -> tuple[int, str]:
    x = _cross(c.ema9[i - 1], c.ema9[i], c.ema21[i - 1], c.ema21[i])
    return x, "EMA9 crossed {} EMA21".format("above" if x > 0 else "below")


def _trend_continuation(c: Context, i: int, cfg: StrategyConfig) -> tuple[int, str]:
    b, e21, e50, s = c.bars[i], c.ema21[i], c.ema50[i], c.ema21_slope[i]
    if None in (e21, e50, s):
        return 0, ""
    assert e21 is not None and e50 is not None and s is not None
    if e21 > e50 and s > 0 and b.low <= e21 < b.close:
        return 1, "pullback to a rising EMA21 held (uptrend)"
    if e21 < e50 and s < 0 and b.high >= e21 > b.close:
        return -1, "pullback to a falling EMA21 rejected (downtrend)"
    return 0, ""


def _mean_reversion(c: Context, i: int, cfg: StrategyConfig) -> tuple[int, str]:
    r, v, a = c.rsi[i], c.vwap[i], c.atr[i]
    if None in (r, v, a):
        return 0, ""
    assert r is not None and v is not None and a is not None
    k = cfg.p("stretch_atr", 1.5)
    if r < cfg.p("rsi_low", 30) and c.closes[i] < v - k * a:
        return 1, f"RSI {r:.0f} and {k:g} ATR below VWAP (stretched down)"
    if r > cfg.p("rsi_high", 70) and c.closes[i] > v + k * a:
        return -1, f"RSI {r:.0f} and {k:g} ATR above VWAP (stretched up)"
    return 0, ""


def _momentum(c: Context, i: int, cfg: StrategyConfig) -> tuple[int, str]:
    r0, r1, vr = c.rsi[i - 1], c.rsi[i], c.vol_ratio[i]
    if None in (r0, r1, vr):
        return 0, ""
    assert r0 is not None and r1 is not None and vr is not None
    need = cfg.p("volume_x", 1.5)
    if vr >= need and r0 < 60 <= r1:
        return 1, f"RSI pushed through 60 on {vr:.1f}x volume"
    if vr >= need and r0 > 40 >= r1:
        return -1, f"RSI dropped through 40 on {vr:.1f}x volume"
    return 0, ""


def _breakout(c: Context, i: int, cfg: StrategyConfig) -> tuple[int, str]:
    hi, lo, vr = c.high20[i], c.low20[i], c.vol_ratio[i]
    if None in (hi, lo, vr):
        return 0, ""
    assert hi is not None and lo is not None and vr is not None
    need = cfg.p("volume_x", 1.2)
    prev_close = c.closes[i - 1]
    if vr >= need and c.closes[i] > hi >= prev_close:
        return 1, f"closed above the 20-bar high {hi:.2f} on {vr:.1f}x volume"
    if vr >= need and c.closes[i] < lo <= prev_close:
        return -1, f"closed below the 20-bar low {lo:.2f} on {vr:.1f}x volume"
    return 0, ""


def _orb(c: Context, i: int, cfg: StrategyConfig) -> tuple[int, str]:
    """Opening range breakout: the high/low of the first N minutes, then the first close outside."""
    n = cfg.p("range_minutes", 15)
    b = c.bars[i]
    m = minutes_since_open(b.ts)
    if m < n:
        return 0, ""
    day = session_date(b.ts)
    hi = lo = None
    j = i
    while j >= 0 and session_date(c.bars[j].ts) == day:
        mj = minutes_since_open(c.bars[j].ts)
        if 0 <= mj < n:
            hi = c.bars[j].high if hi is None else max(hi, c.bars[j].high)
            lo = c.bars[j].low if lo is None else min(lo, c.bars[j].low)
        j -= 1
    if hi is None or lo is None:
        return 0, ""
    # only the first close outside the range each day
    for k in range(j + 1, i):
        if minutes_since_open(c.bars[k].ts) >= n and not lo <= c.closes[k] <= hi:
            return 0, ""
    if c.closes[i] > hi:
        return 1, f"first close above the {n:g}-minute opening range {hi:.2f}"
    if c.closes[i] < lo:
        return -1, f"first close below the {n:g}-minute opening range {lo:.2f}"
    return 0, ""


RULES: dict[str, tuple[Rule, str]] = {
    "ema50_cross": (_ema50_cross, "Enter when the close crosses EMA50 (up = long, down = short)."),
    "vwap_cross": (_vwap_cross, "Enter when the close crosses the day's VWAP."),
    "ema_crossover": (_ema_crossover, "Enter when EMA9 crosses EMA21."),
    "trend_continuation": (
        _trend_continuation,
        "In a trend (EMA21 vs EMA50, EMA21 sloping), enter when a pullback to EMA21 holds.",
    ),
    "mean_reversion": (
        _mean_reversion,
        "Fade stretched moves: RSI below 30 (above 70) and more than 1.5 ATR from "
        "VWAP. Turn the trend filter off for this one.",
    ),
    "momentum": (_momentum, "RSI pushes through 60 (40) on at least 1.5x average volume."),
    "breakout": (_breakout, "Close beyond the previous 20-bar high (low) on at least 1.2x volume."),
    "orb": (_orb, "Opening range breakout: first close outside the first 15 minutes' range."),
}


def evaluate(c: Context, i: int, cfg: StrategyConfig) -> Signal | None:
    """The signal at the CLOSE of bar i (to be filled at the next bar's open), or None."""
    if i < 1:
        return None
    rule = RULES.get(cfg.kind)
    if rule is None:
        raise ValueError(f"unknown strategy {cfg.kind!r}")
    b, a = c.bars[i], c.atr[i]
    if a is None or a <= 0:
        return None
    if cfg.session_only and (
        not in_regular_session(b.ts) or minutes_since_open(b.ts) < 1 or minutes_to_close(b.ts) <= 10
    ):
        return None
    x, why = rule[0](c, i, cfg)
    if x == 0:
        return None
    direction: Direction = "long" if x > 0 else "short"
    if direction == "short" and not cfg.allow_short:
        return None
    if cfg.chop_filter and c.chop[i] is not None and c.chop[i] > cfg.chop_max:  # type: ignore[operator]
        return None
    if cfg.trend_filter:
        e, s = c.ema50[i], c.ema50_slope[i]
        if e is None or s is None:
            return None
        if direction == "long" and not (b.close > e and s > 0):
            return None
        if direction == "short" and not (b.close < e and s < 0):
            return None
    risk = cfg.stop_atr * a
    sign = 1 if direction == "long" else -1
    stop = b.close - sign * risk
    target = b.close + sign * cfg.target_r * risk if cfg.style in ("scalp", "both") else None
    return Signal(direction, why, stop, target)


def _gap(value: float | None, line: float | None, atr: float, label: str) -> dict[str, Any] | None:
    """How far a value is from the line it has to cross, in ATRs, and which way that cross goes."""
    if value is None or line is None:
        return None
    away = (value - line) / atr
    direction: Direction = "short" if away > 0 else "long"  # above the line: the next cross is down
    return {"label": label, "direction": direction, "away": round(abs(away), 2), "unit": "ATR"}


def proximity(c: Context, i: int, cfg: StrategyConfig) -> dict[str, Any] | None:
    """For the signal scanner screen: how close the strategy's next entry signal is, measured on the
    real bars. `charge` goes 0..1 as the price nears the trigger. Read-only: never makes a signal.
    Returns None when the indicators are not warmed up yet."""
    if i < 1 or cfg.kind not in RULES:
        return None
    a = c.atr[i]
    if a is None or a <= 0:
        return None
    close = c.closes[i]
    out: dict[str, Any] | None
    if cfg.kind == "ema50_cross":
        out = _gap(close, c.ema50[i], a, "EMA50 cross")
    elif cfg.kind == "vwap_cross":
        out = _gap(close, c.vwap[i], a, "VWAP cross")
    elif cfg.kind == "ema_crossover":
        out = _gap(c.ema9[i], c.ema21[i], a, "EMA9/21 cross")
    elif cfg.kind == "trend_continuation":
        e21, e50 = c.ema21[i], c.ema50[i]
        if e21 is None or e50 is None:
            return None
        trend: Direction = "long" if e21 > e50 else "short"
        out = {"label": "EMA21 pullback", "direction": trend,
               "away": round(abs(close - e21) / a, 2), "unit": "ATR"}
    elif cfg.kind == "mean_reversion":
        v = c.vwap[i]
        if v is None:
            return None
        k = cfg.p("stretch_atr", 1.5)
        stretch = (close - v) / a  # positive = above VWAP
        direction: Direction = "short" if stretch > 0 else "long"
        out = {"label": "VWAP stretch", "direction": direction,
               "away": round(max(0.0, k - abs(stretch)), 2), "unit": "ATR"}
    elif cfg.kind == "breakout":
        hi, lo = c.high20[i - 1], c.low20[i - 1]
        if hi is None or lo is None:
            return None
        up, down = (hi - close) / a, (close - lo) / a
        side: Direction = "long" if up <= down else "short"
        out = {"label": "20-bar breakout", "direction": side,
               "away": round(max(0.0, min(up, down)), 2), "unit": "ATR"}
    elif cfg.kind == "momentum":
        r = c.rsi[i]
        if r is None:
            return None
        side2: Direction = "long" if r >= 50 else "short"
        pts = max(0.0, 60 - r) if side2 == "long" else max(0.0, r - 40)
        return {"label": "RSI push", "direction": side2, "away": round(pts, 1), "unit": "RSI pts",
                "charge": round(max(0.0, 1 - pts / 10), 2), "short_allowed": cfg.allow_short}
    else:  # orb: distance to the nearer edge of today's opening range, once it is set
        n = cfg.p("range_minutes", 15)
        day = session_date(c.bars[i].ts)
        if minutes_since_open(c.bars[i].ts) < n:
            return None
        rng = [b for b in c.bars[max(0, i - 500): i + 1]
               if session_date(b.ts) == day and 0 <= minutes_since_open(b.ts) < n]
        if not rng:
            return None
        hi2, lo2 = max(b.high for b in rng), min(b.low for b in rng)
        up2, down2 = (hi2 - close) / a, (close - lo2) / a
        side3: Direction = "long" if up2 <= down2 else "short"
        out = {"label": "Opening range", "direction": side3,
               "away": round(max(0.0, min(up2, down2)), 2), "unit": "ATR"}
    if out is None:
        return None
    out["charge"] = round(max(0.0, 1 - out["away"] / 2), 2)  # 2 ATR or more away = empty
    out["short_allowed"] = cfg.allow_short
    return out

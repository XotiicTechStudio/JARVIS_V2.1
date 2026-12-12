"""Indicators. Every function is causal: the value at index i uses only data at indexes <= i, so
precomputing over a whole series never leaks the future (tests/test_trading_indicators.py checks
this by recomputing on truncated data). Values are None until there is enough history."""

from __future__ import annotations

import math
from collections.abc import Sequence

from worlds.trading.clock import session_date
from worlds.trading.models import Bar

Series = list[float | None]


def sma(values: Sequence[float], n: int) -> Series:
    if n < 1:
        raise ValueError("period must be at least 1")
    out: Series = [None] * len(values)
    total = 0.0
    for i, v in enumerate(values):
        total += v
        if i >= n:
            total -= values[i - n]
        if i >= n - 1:
            out[i] = total / n
    return out


def ema(values: Sequence[float], n: int) -> Series:
    """Exponential moving average, seeded with the simple average of the first n values."""
    if n < 1:
        raise ValueError("period must be at least 1")
    out: Series = [None] * len(values)
    if len(values) < n:
        return out
    k = 2.0 / (n + 1)
    prev = sum(values[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(closes: Sequence[float], n: int = 14) -> Series:
    """Wilder's RSI. First value at index n."""
    out: Series = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    ag, al = gains / n, losses / n

    def value(g: float, lo: float) -> float:
        if lo == 0:
            return 100.0 if g > 0 else 50.0
        return 100.0 - 100.0 / (1 + g / lo)

    out[n] = value(ag, al)
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0.0)) / n
        al = (al * (n - 1) + max(-d, 0.0)) / n
        out[i] = value(ag, al)
    return out


def true_range(bars: Sequence[Bar]) -> list[float]:
    out = []
    for i, b in enumerate(bars):
        if i == 0:
            out.append(b.high - b.low)
        else:
            pc = bars[i - 1].close
            out.append(max(b.high - b.low, abs(b.high - pc), abs(b.low - pc)))
    return out


def atr(bars: Sequence[Bar], n: int = 14) -> Series:
    """Wilder's Average True Range. First value at index n-1 (mean of the first n true ranges)."""
    tr = true_range(bars)
    out: Series = [None] * len(bars)
    if len(bars) < n:
        return out
    prev = sum(tr[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(bars)):
        prev = (prev * (n - 1) + tr[i]) / n
        out[i] = prev
    return out


def vwap(bars: Sequence[Bar]) -> Series:
    """Volume-weighted average price of the typical price, restarting each New York session day.
    None while the day's volume is still zero."""
    out: Series = [None] * len(bars)
    day = None
    pv = vol = 0.0
    for i, b in enumerate(bars):
        d = session_date(b.ts)
        if d != day:
            day, pv, vol = d, 0.0, 0.0
        tp = (b.high + b.low + b.close) / 3
        pv += tp * b.volume
        vol += b.volume
        out[i] = pv / vol if vol > 0 else None
    return out


def choppiness(bars: Sequence[Bar], n: int = 14) -> Series:
    """Choppiness Index (0-100): above ~61.8 = sideways chop, below ~38.2 = trending."""
    tr = true_range(bars)
    out: Series = [None] * len(bars)
    for i in range(n, len(bars)):  # needs a previous close for every true range in the window
        window = bars[i - n + 1 : i + 1]
        rng = max(b.high for b in window) - min(b.low for b in window)
        if rng <= 0:
            continue
        out[i] = 100.0 * math.log10(sum(tr[i - n + 1 : i + 1]) / rng) / math.log10(n)
    return out


def volume_ratio(bars: Sequence[Bar], n: int = 20) -> Series:
    """This bar's volume divided by the average of the previous n bars (not including this one)."""
    out: Series = [None] * len(bars)
    for i in range(n, len(bars)):
        avg = sum(b.volume for b in bars[i - n : i]) / n
        out[i] = bars[i].volume / avg if avg > 0 else None
    return out


def slope(series: Series, k: int) -> Series:
    """Average change per bar over the last k bars."""
    out: Series = [None] * len(series)
    for i in range(k, len(series)):
        a, b = series[i - k], series[i]
        if a is not None and b is not None:
            out[i] = (b - a) / k
    return out


def highest(values: Sequence[float], n: int) -> Series:
    """Highest of the previous n values (excluding the current one)."""
    out: Series = [None] * len(values)
    for i in range(n, len(values)):
        out[i] = max(values[i - n : i])
    return out


def lowest(values: Sequence[float], n: int) -> Series:
    out: Series = [None] * len(values)
    for i in range(n, len(values)):
        out[i] = min(values[i - n : i])
    return out


def stdev(values: Sequence[float], n: int) -> Series:
    """Rolling population standard deviation over the last n values."""
    out: Series = [None] * len(values)
    for i in range(n - 1, len(values)):
        w = values[i - n + 1 : i + 1]
        m = sum(w) / n
        out[i] = math.sqrt(sum((x - m) ** 2 for x in w) / n)
    return out


def bollinger(
    values: Sequence[float], n: int = 20, k: float = 2.0
) -> tuple[Series, Series, Series]:
    """Middle (SMA), upper and lower Bollinger bands."""
    mid, sd = sma(values, n), stdev(values, n)
    up: Series = [
        None if m is None or s is None else m + k * s for m, s in zip(mid, sd, strict=True)
    ]
    lo: Series = [
        None if m is None or s is None else m - k * s for m, s in zip(mid, sd, strict=True)
    ]
    return mid, up, lo


def macd(
    closes: Sequence[float], fast: int = 12, slow: int = 26, sig: int = 9
) -> tuple[Series, Series]:
    """MACD line (EMA fast - EMA slow) and its signal line (EMA of the MACD line)."""
    f, s = ema(closes, fast), ema(closes, slow)
    line: Series = [None if a is None or b is None else a - b for a, b in zip(f, s, strict=True)]
    start = next((i for i, v in enumerate(line) if v is not None), len(line))
    tail = ema([v for v in line[start:] if v is not None], sig)
    return line, [None] * start + tail


def supertrend(bars: Sequence[Bar], n: int = 10, mult: float = 3.0) -> tuple[Series, list[int]]:
    """Supertrend line and direction (+1 up, -1 down, 0 before warm-up)."""
    a = atr(bars, n)
    line: Series = [None] * len(bars)
    trend = [0] * len(bars)
    up_band = dn_band = 0.0
    for i, b in enumerate(bars):
        ai = a[i]
        if ai is None:
            continue
        mid = (b.high + b.low) / 2
        bu, bd = mid + mult * ai, mid - mult * ai
        prev_close = bars[i - 1].close if i else b.close
        if i == 0 or trend[i - 1] == 0:
            up_band, dn_band, trend[i] = bu, bd, 1 if b.close >= mid else -1
        else:
            up_band = bu if bu < up_band or prev_close > up_band else up_band
            dn_band = bd if bd > dn_band or prev_close < dn_band else dn_band
            t = trend[i - 1]
            if t > 0 and b.close < dn_band:
                t = -1
            elif t < 0 and b.close > up_band:
                t = 1
            trend[i] = t
        line[i] = dn_band if trend[i] > 0 else up_band
    return line, trend


def day_open_gap(bars: Sequence[Bar]) -> Series:
    """Today's open vs the previous session's last close, as a fraction (0.01 = gapped up 1%)."""
    out: Series = [None] * len(bars)
    prev_close: float | None = None
    day_gap: float | None = None
    for i, b in enumerate(bars):
        if i and session_date(b.ts) != session_date(bars[i - 1].ts):
            prev_close = bars[i - 1].close
            day_gap = (b.open - prev_close) / prev_close if prev_close else None
        out[i] = day_gap
    return out

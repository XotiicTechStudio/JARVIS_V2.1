"""Market data feeds. A feed hands out COMPLETED bars, oldest first, and never invents prices.

- `ReplayFeed`: plays back recorded bars from CSV files (one per symbol) at a speed factor. It is
  labelled "paper-replay" everywhere: it is not live data and the app must say so.
- Live feeds (Alpaca market data) are BLOCKED until the user adds paper API keys; they will plug in
  here with the same interface.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from worlds.trading.backtest import bar_length
from worlds.trading.clock import in_regular_session, minutes_since_open, session_date
from worlds.trading.models import Bar, load_csv


@dataclass(frozen=True)
class FeedInfo:
    provider: str
    mode: str  # "paper-replay" | "paper-live"
    realtime: bool
    source: str
    timezone: str = "America/New_York (bars stored in UTC)"


class Feed(Protocol):
    info: FeedInfo

    def symbols(self) -> list[str]: ...

    def bars(self, symbol: str) -> AsyncIterator[Bar]: ...

    def step(self, symbol: str) -> timedelta: ...


def resample(bars: Sequence[Bar], minutes: int) -> list[Bar]:
    """Combine bars into `minutes`-long bars aligned to the 09:30 ET open (same session only)."""
    if minutes <= 1:
        return list(bars)
    out: list[Bar] = []
    group: list[Bar] = []
    key = None
    for b in bars:
        k = (session_date(b.ts), int(minutes_since_open(b.ts) // minutes))
        if k != key and group:
            out.append(_merge(group))
            group = []
        key = k
        group.append(b)
    if group:
        out.append(_merge(group))
    return out


def _merge(g: list[Bar]) -> Bar:
    return Bar(
        g[0].ts,
        g[0].open,
        max(b.high for b in g),
        min(b.low for b in g),
        g[-1].close,
        sum(b.volume for b in g),
    )


class ReplayFeed:
    """Replays recorded bars. speed = how many seconds of market time pass per real second
    (60 = one 1-minute bar per second); 0 = as fast as possible (tests, quick demos)."""

    def __init__(self, files: dict[str, Path], speed: float = 60.0) -> None:
        if not files:
            raise ValueError("give at least one CSV file")
        if speed < 0:
            raise ValueError("speed can't be negative")
        self.speed = speed
        self._bars: dict[str, list[Bar]] = {}
        for sym, path in files.items():
            bars = load_csv(path)
            if len(bars) < 2:
                raise ValueError(f"{path.name} has fewer than 2 bars")
            self._bars[sym.upper()] = bars
        names = ", ".join(p.name for p in files.values())
        self.info = FeedInfo("CSV replay", "paper-replay", False, names)

    @classmethod
    def from_bars(cls, bars: dict[str, list[Bar]], speed: float, source: str) -> ReplayFeed:
        """A replay of bars already in memory (e.g. the last few real trading days)."""
        f = cls.__new__(cls)
        if speed < 0:
            raise ValueError("speed can't be negative")
        f.speed = speed
        f._bars = {k.upper(): v for k, v in bars.items() if len(v) >= 2}
        if not f._bars:
            raise ValueError("not enough recorded bars to replay")
        f.info = FeedInfo("recent real bars (Yahoo Finance)", "paper-replay", False, source)
        return f

    def symbols(self) -> list[str]:
        return sorted(self._bars)

    def step(self, symbol: str) -> timedelta:
        return bar_length(self._bars[symbol.upper()])

    def first_last(self, symbol: str) -> tuple[datetime, datetime]:
        b = self._bars[symbol.upper()]
        return b[0].ts, b[-1].ts

    async def bars(self, symbol: str) -> AsyncIterator[Bar]:
        sym = symbol.upper()
        if sym not in self._bars:
            raise KeyError(f"no recorded data for {sym}; load a CSV for it first")
        delay = self.step(sym).total_seconds() / self.speed if self.speed else 0.0
        seq = self._bars[sym]
        for k, b in enumerate(seq):
            await asyncio.sleep(delay)
            self._pos = getattr(self, "_pos", {})
            self._pos[sym] = (k + 1) / len(seq)
            yield b

    @property
    def progress(self) -> float:
        """How far the replay has got, 0..1 (the furthest symbol)."""
        return round(max(getattr(self, "_pos", {}).values(), default=0.0), 4)


class LiveYahooFeed:
    """Real 1-minute bars from Yahoo Finance's free chart data (no key; unofficial, delayed up to
    about a minute). Only COMPLETED regular-session bars are handed out; bars with missing prices
    are skipped, never filled in. `warmup()` gives recent history for the indicators: the
    supervisor never trades on it."""

    URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}"
    stale_after = 300.0

    def __init__(self, poll: float = 15.0, fetch: Any = None) -> None:
        self.info = FeedInfo(
            "Yahoo Finance (free, unofficial)",
            "paper-live",
            True,
            "real 1-minute bars, delayed up to about a minute",
        )
        self.poll = poll
        self._fetch = fetch or self._http
        self._syms: set[str] = set()
        self._last: dict[str, datetime] = {}
        self._regular: tuple[datetime, datetime] | None = None

    def symbols(self) -> list[str]:
        return sorted(self._syms)

    def step(self, symbol: str) -> timedelta:
        return timedelta(minutes=1)

    async def _http(self, symbol: str, rng: str) -> dict[str, Any]:
        import aiohttp

        params = {"interval": "1m", "range": rng, "includePrePost": "false"}
        async with aiohttp.ClientSession(
            headers={"User-Agent": "Mozilla/5.0"}, timeout=aiohttp.ClientTimeout(total=20)
        ) as s:
            r = await s.get(self.URL.format(symbol.replace(".", "-")), params=params)
            if r.status == 404:
                raise KeyError(f"no market data for {symbol}")
            r.raise_for_status()
            data: dict[str, Any] = await r.json()
            return data

    def _parse(self, j: dict[str, Any], now: datetime) -> list[Bar]:
        res = (j.get("chart") or {}).get("result") or []
        if not res:
            raise KeyError("no market data for that symbol")
        res = res[0]
        reg = (res.get("meta", {}).get("currentTradingPeriod") or {}).get("regular")
        if reg:
            self._regular = (
                datetime.fromtimestamp(reg["start"], UTC),
                datetime.fromtimestamp(reg["end"], UTC),
            )
        q = res.get("indicators", {}).get("quote", [{}])[0]
        out = []
        for i, t in enumerate(res.get("timestamp") or []):
            vals = [q.get(k, [None])[i] for k in ("open", "high", "low", "close", "volume")]
            if any(v is None for v in vals[:4]):
                continue  # a gap in the data stays a gap
            ts = datetime.fromtimestamp(t, UTC)
            if not in_regular_session(ts) or ts + timedelta(minutes=1) > now - timedelta(seconds=5):
                continue  # outside regular hours, or the minute is still forming
            o, h, low, c, v = (float(x or 0) for x in vals)
            out.append(Bar(ts, o, h, low, c, v))
        return out

    async def warmup(self, symbol: str) -> list[Bar]:
        sym = symbol.upper()
        self._syms.add(sym)
        bars = self._parse(await self._fetch(sym, "5d"), datetime.now(UTC))
        if bars:
            self._last[sym] = bars[-1].ts
        return bars

    async def history(self, symbol: str, days: int = 29) -> list[Bar]:
        """Up to ~30 calendar days of real 1-minute bars (Yahoo allows 7 days per request), for
        tests and tuning. Never mixed into a live feed."""
        import aiohttp

        sym = symbol.upper().replace(".", "-")
        end = int(datetime.now(UTC).timestamp())
        start = end - min(29, max(1, days)) * 86400
        seen: dict[datetime, Bar] = {}
        async with aiohttp.ClientSession(
            headers={"User-Agent": "Mozilla/5.0"}, timeout=aiohttp.ClientTimeout(total=20)
        ) as s:
            p1 = start
            while p1 < end:
                p2 = min(end, p1 + 7 * 86400)
                params = {
                    "interval": "1m",
                    "period1": str(p1),
                    "period2": str(p2),
                    "includePrePost": "false",
                }
                r = await s.get(self.URL.format(sym), params=params)
                if r.status == 200:
                    for b in self._parse(await r.json(), datetime.now(UTC)):
                        seen[b.ts] = b
                p1 = p2
        return [seen[k] for k in sorted(seen)]

    async def bars(self, symbol: str) -> AsyncIterator[Bar]:
        sym = symbol.upper()
        self._syms.add(sym)
        while True:
            try:
                fresh = self._parse(await self._fetch(sym, "1d"), datetime.now(UTC))
            except KeyError:
                raise
            except Exception:  # noqa: BLE001 - network hiccup: try again; the watchdog halts if it lasts
                fresh = []
            last = self._last.get(sym)
            for b in fresh:
                if last is None or b.ts > last:
                    self._last[sym] = last = b.ts
                    yield b
            await asyncio.sleep(self.poll)

    def expect_bar_now(self) -> bool:
        """True while the market is open (from the data's own trading period when known)."""
        now = datetime.now(UTC)
        if self._regular and self._regular[0].date() == now.date():
            start, end = self._regular
            return start + timedelta(minutes=3) <= now <= end
        return in_regular_session(now) and minutes_since_open(now) >= 3

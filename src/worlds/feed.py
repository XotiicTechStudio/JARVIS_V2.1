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
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

from worlds.trading.backtest import bar_length
from worlds.trading.clock import minutes_since_open, session_date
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
        for b in self._bars[sym]:
            await asyncio.sleep(delay)
            yield b

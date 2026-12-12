"""Plain data types shared by the trading engine."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

Side = Literal["buy", "sell"]
Direction = Literal["long", "short"]


@dataclass(frozen=True, slots=True)
class Bar:
    """One candle. `ts` is the bar's OPEN time in UTC (timezone-aware)."""

    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

    def __post_init__(self) -> None:
        if self.ts.tzinfo is None:
            raise ValueError("bar time must be timezone-aware (UTC)")
        vals = (self.open, self.high, self.low, self.close)
        if not all(math.isfinite(v) and v > 0 for v in vals):
            raise ValueError(f"bad prices in bar at {self.ts.isoformat()}")
        if self.high < max(self.open, self.close) or self.low > min(self.open, self.close):
            raise ValueError(f"high/low don't contain open/close at {self.ts.isoformat()}")
        if not math.isfinite(self.volume) or self.volume < 0:
            raise ValueError(f"bad volume at {self.ts.isoformat()}")


@dataclass(slots=True)
class Fill:
    client_id: str
    symbol: str
    side: Side
    qty: int
    price: float
    fee: float
    ts: datetime


@dataclass(slots=True)
class Trade:
    """A closed round trip. P/L is realized (after fees) only once the exit fill exists."""

    bot: str
    symbol: str
    direction: Direction
    qty: int
    entry_price: float
    entry_ts: datetime
    exit_price: float
    exit_ts: datetime
    fees: float
    exit_reason: str
    entry_reason: str = ""
    mode: Literal["backtest", "paper"] = "backtest"

    @property
    def gross(self) -> float:
        sign = 1 if self.direction == "long" else -1
        return sign * (self.exit_price - self.entry_price) * self.qty

    @property
    def pnl(self) -> float:
        return self.gross - self.fees

    @property
    def return_pct(self) -> float:
        cost = self.entry_price * self.qty
        return 100.0 * self.pnl / cost if cost else 0.0

    @property
    def hold_minutes(self) -> float:
        return (self.exit_ts - self.entry_ts).total_seconds() / 60.0


@dataclass(slots=True)
class Position:
    symbol: str
    direction: Direction
    qty: int
    entry_price: float
    entry_ts: datetime
    stop: float
    initial_stop: float
    target: float | None
    entry_reason: str
    fees: float = 0.0
    best: float = field(default=0.0)  # best close seen since entry (for trailing/profit lock)

    @property
    def risk_per_share(self) -> float:
        return abs(self.entry_price - self.initial_stop)


def load_csv(path: Path) -> list[Bar]:
    """Bars from a CSV with columns ts,open,high,low,close,volume (ts ISO 8601 with offset or Z,
    or unix seconds). Rows must be in time order with no duplicates; bad rows raise ValueError."""
    bars: list[Bar] = []
    with path.open(newline="", encoding="utf-8") as f:
        for n, row in enumerate(csv.DictReader(f), start=2):
            try:
                raw = row["ts"].strip()
                if raw.replace(".", "", 1).isdigit():
                    ts = datetime.fromtimestamp(float(raw), tz=UTC)
                else:
                    ts = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                    if ts.tzinfo is None:
                        raise ValueError("time has no timezone")
                    ts = ts.astimezone(UTC)
                bar = Bar(
                    ts,
                    float(row["open"]),
                    float(row["high"]),
                    float(row["low"]),
                    float(row["close"]),
                    float(row["volume"]),
                )
            except (KeyError, ValueError) as e:
                raise ValueError(f"{path.name} line {n}: {e}") from None
            if bars and bar.ts <= bars[-1].ts:
                raise ValueError(f"{path.name} line {n}: bars out of order or duplicated")
            bars.append(bar)
    return bars

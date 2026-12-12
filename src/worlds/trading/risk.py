"""Risk manager: the single gate every order passes through. A signal is never an order.

Low / Medium / High are explicit numbers (shown in the app), never vague labels. Raising a limit is
a user action; nothing in the engine or an AI agent can call `set_profile` on its own behalf (the
API requires the user's token for it).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

from worlds.trading.models import Direction


@dataclass(frozen=True)
class RiskProfile:
    name: str
    risk_per_trade_pct: float  # % of equity lost if the stop is hit
    max_position_pct: float  # one position's value, % of equity
    max_daily_loss_pct: float  # loss brake: no new entries after losing this % today
    max_exposure_pct: float  # all open positions together, % of equity
    max_open_positions: int
    max_trades_per_day: int
    loss_streak: int  # after this many losses in a row ...
    cooldown_minutes: int  # ... wait this long before the next entry
    profit_brake_pct: float  # profit brake: no new entries after making this % today (0 = off)

    def describe(self) -> dict[str, object]:
        return asdict(self)


PROFILES: dict[str, RiskProfile] = {
    "low": RiskProfile("low", 0.25, 10, 1.0, 25, 1, 3, 2, 60, 2.0),
    "medium": RiskProfile("medium", 0.5, 20, 2.0, 50, 2, 6, 3, 30, 4.0),
    "high": RiskProfile("high", 1.0, 30, 3.0, 80, 3, 10, 3, 15, 6.0),
}


@dataclass
class Account:
    """What the risk manager needs to know. Kept up to date by the runner/backtester."""

    cash: float
    day_start_equity: float
    equity: float
    open_value: float = 0.0  # absolute market value of all open positions
    open_positions: int = 0
    open_symbols: set[str] = field(default_factory=set)
    realized_today: float = 0.0
    unrealized: float = 0.0
    trades_today: int = 0
    loss_streak: int = 0
    last_loss_at: datetime | None = None


@dataclass(frozen=True)
class OrderRequest:
    bot: str
    symbol: str
    direction: Direction
    entry_price: float
    stop_price: float
    client_id: str
    data_ts: datetime  # time of the newest market data the signal used
    now: datetime


@dataclass(frozen=True)
class Decision:
    ok: bool
    qty: int
    reason: str


class RiskManager:
    def __init__(
        self,
        profile: RiskProfile,
        max_data_age: timedelta = timedelta(minutes=2),
        allow_short: bool = False,
    ) -> None:
        self.profile = profile
        self.allow_short = allow_short  # shorting borrows shares: off unless the user turns it on
        self.max_data_age = max_data_age
        self.global_kill = False
        self.killed_bots: set[str] = set()
        self.halt_reason = ""  # broker down, unreconciled order, ...: no new entries
        self._seen: set[str] = set()

    # --- controls ---------------------------------------------------------------------------
    def set_profile(self, profile: RiskProfile) -> None:
        self.profile = profile

    def kill_all(self, on: bool = True) -> None:
        self.global_kill = on

    def kill_bot(self, bot: str, on: bool = True) -> None:
        (self.killed_bots.add if on else self.killed_bots.discard)(bot)

    def halt(self, reason: str) -> None:
        self.halt_reason = reason

    def resume(self) -> None:
        self.halt_reason = ""

    # --- the gate ---------------------------------------------------------------------------
    def approve(self, r: OrderRequest, a: Account) -> Decision:
        p = self.profile

        def no(why: str) -> Decision:
            return Decision(False, 0, why)

        if self.global_kill:
            return no("global kill switch is on")
        if r.bot in self.killed_bots:
            return no(f"kill switch is on for {r.bot}")
        if self.halt_reason:
            return no(f"trading halted: {self.halt_reason}")
        if r.now - r.data_ts > self.max_data_age:
            return no(f"market data is stale ({int((r.now - r.data_ts).total_seconds())} s old)")
        if r.direction == "short" and not self.allow_short:
            return no("short selling is off (it borrows shares)")
        if r.client_id in self._seen:
            return no("duplicate order (same client id)")
        if r.symbol in a.open_symbols:
            return no(f"already in a {r.symbol} position")
        if not (math.isfinite(r.entry_price) and math.isfinite(r.stop_price)) or r.entry_price <= 0:
            return no("bad prices")
        per_share = (
            r.entry_price - r.stop_price if r.direction == "long" else r.stop_price - r.entry_price
        )
        if per_share <= 0:
            return no("stop is on the wrong side of the entry")
        if a.trades_today >= p.max_trades_per_day:
            return no(f"max {p.max_trades_per_day} trades per day reached")
        day_pnl = a.realized_today + a.unrealized
        if day_pnl <= -a.day_start_equity * p.max_daily_loss_pct / 100:
            return no(f"loss brake: down {-day_pnl:.2f} today (limit {p.max_daily_loss_pct}%)")
        if p.profit_brake_pct > 0 and day_pnl >= a.day_start_equity * p.profit_brake_pct / 100:
            return no(f"profit brake: up {day_pnl:.2f} today (target {p.profit_brake_pct}%)")
        if (
            a.loss_streak >= p.loss_streak
            and a.last_loss_at is not None
            and r.now - a.last_loss_at < timedelta(minutes=p.cooldown_minutes)
        ):
            return no(f"cooling down after {a.loss_streak} losses in a row")
        if a.open_positions >= p.max_open_positions:
            return no(f"max {p.max_open_positions} open positions")

        qty = math.floor(a.equity * p.risk_per_trade_pct / 100 / per_share)
        qty = min(qty, math.floor(a.equity * p.max_position_pct / 100 / r.entry_price))
        room = a.equity * p.max_exposure_pct / 100 - a.open_value
        qty = min(qty, math.floor(max(room, 0) / r.entry_price))
        if r.direction == "long":
            qty = min(qty, math.floor(a.cash / r.entry_price))  # no borrowed money
        if qty < 1:
            return no("position size rounds to zero within the limits")
        self._seen.add(r.client_id)
        return Decision(True, qty, f"approved {qty} (risk {qty * per_share:.2f})")

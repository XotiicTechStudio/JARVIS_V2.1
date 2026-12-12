"""The bar-by-bar trading engine shared by backtests and the live paper runner, so a bot behaves
exactly the same in both.

- `Book`: one paper account shared by all bots (cash, open positions, today's P/L). Account-wide
  limits (daily loss, exposure, open positions) therefore cover every bot together.
- `BotEngine`: one bot. `on_bar(ctx, i)` handles a COMPLETED bar i:
  1. a signal from the previous bar's close fills at this bar's open;
  2. stops / targets / end-of-day exits inside this bar (stop first if both touched), then the
     trailing stop and profit lock move using this bar's close;
  3. a new signal at this bar's close goes to the risk manager; if approved it fills next bar.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Literal

from worlds.trading.broker import PaperBroker
from worlds.trading.clock import minutes_to_close, session_date
from worlds.trading.models import Position, Side, Trade
from worlds.trading.risk import Account, OrderRequest, RiskManager
from worlds.trading.strategies import Context, Signal, StrategyConfig, evaluate, proximity

Mode = Literal["backtest", "paper"]


@dataclass
class Event:
    ts: datetime
    bot: str
    kind: str  # signal | rejected | entry | skipped | exit | stop_moved | info | error
    text: str
    price: float | None = None
    data: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ts": self.ts.isoformat(),
            "bot": self.bot,
            "kind": self.kind,
            "text": self.text,
            "price": self.price,
            **({"data": self.data} if self.data else {}),
        }


@dataclass
class _BotDay:
    trades: int = 0
    loss_streak: int = 0
    last_loss_at: datetime | None = None


class Book:
    """One paper account shared by every bot."""

    def __init__(self, cash: float) -> None:
        self.cash = cash
        self.day: date | None = None
        self.day_start_equity = cash
        self.realized_today = 0.0
        self.positions: dict[str, Position] = {}  # bot -> open position
        self.marks: dict[str, float] = {}  # symbol -> last close
        self.per_bot: dict[str, _BotDay] = {}

    def new_day_if_needed(self, d: date) -> None:
        if d != self.day:
            self.day = d
            self.day_start_equity = self.equity()
            self.realized_today = 0.0
            for b in self.per_bot.values():
                b.trades = 0

    def _sign(self, p: Position) -> int:
        return 1 if p.direction == "long" else -1

    def equity(self) -> float:
        total = self.cash
        for p in self.positions.values():
            total += self._sign(p) * self.marks.get(p.symbol, p.entry_price) * p.qty
        return total

    def unrealized(self) -> float:
        return sum(
            self._sign(p) * (self.marks.get(p.symbol, p.entry_price) - p.entry_price) * p.qty
            - p.fees
            for p in self.positions.values()
        )

    def account_for(self, bot: str) -> Account:
        b = self.per_bot.setdefault(bot, _BotDay())
        return Account(
            cash=self.cash,
            day_start_equity=self.day_start_equity,
            equity=self.equity(),
            open_value=sum(
                self.marks.get(p.symbol, p.entry_price) * p.qty for p in self.positions.values()
            ),
            open_positions=len(self.positions),
            open_symbols={p.symbol for p in self.positions.values()},
            realized_today=self.realized_today,
            unrealized=self.unrealized(),
            trades_today=b.trades,
            loss_streak=b.loss_streak,
            last_loss_at=b.last_loss_at,
        )


class BotEngine:
    def __init__(
        self,
        bot: str,
        symbol: str,
        cfg: StrategyConfig,
        risk: RiskManager,
        broker: PaperBroker,
        book: Book,
        step: timedelta,
        mode: Mode = "backtest",
        on_event: Callable[[Event], None] | None = None,
        on_trade: Callable[[Trade], None] | None = None,
        auto_trade: bool = True,
    ) -> None:
        self.bot, self.symbol, self.cfg = bot, symbol, cfg
        self.risk, self.broker, self.book = risk, broker, book
        self.step, self.mode = step, mode
        self.auto_trade = auto_trade  # False = watch only: signals are logged, never traded
        self.paused = False  # True = no new entries; open positions still managed
        self.flatten_requested = ""  # reason; closes the position at the next bar's open
        self._on_event, self._on_trade = on_event, on_trade
        self.pending: tuple[Signal, int, str, date] | None = None
        self.stop_why = "stop loss"
        self.held = 0
        self.cooldown_until = -(10**9)
        self.n = 0  # bars seen (cooldown counts bars)
        self.last_signal: Event | None = None
        self.scanner: dict[str, Any] | None = None  # how close the next signal is (screen only)
        self.trades: list[Trade] = []

    @property
    def position(self) -> Position | None:
        return self.book.positions.get(self.bot)

    def _emit(self, ts: datetime, kind: str, text: str, price: float | None = None) -> Event:
        e = Event(ts, self.bot, kind, text, price)
        if self._on_event:
            self._on_event(e)
        return e

    # --- fills -----------------------------------------------------------------------------
    def _close(self, price: float, ts: datetime, reason: str) -> None:
        pos = self.position
        assert pos is not None
        side: Side = "sell" if pos.direction == "long" else "buy"
        f = self.broker.fill(f"{self.bot}-x{self.n}", self.symbol, side, pos.qty, price, ts)
        if pos.direction == "long":
            self.book.cash += f.price * f.qty - f.fee
        else:
            self.book.cash -= f.price * f.qty + f.fee
        t = Trade(
            self.bot,
            self.symbol,
            pos.direction,
            pos.qty,
            pos.entry_price,
            pos.entry_ts,
            f.price,
            ts,
            round(pos.fees + f.fee, 4),
            reason,
            pos.entry_reason,
            self.mode,
        )
        del self.book.positions[self.bot]
        self.book.realized_today += t.pnl
        b = self.book.per_bot.setdefault(self.bot, _BotDay())
        if t.pnl <= 0:
            b.loss_streak += 1
            b.last_loss_at = ts
        else:
            b.loss_streak = 0
        self.trades.append(t)
        if self._on_trade:
            self._on_trade(t)
        self._emit(ts, "exit", f"{reason}: {'+' if t.pnl >= 0 else ''}{t.pnl:.2f}", f.price)
        self.cooldown_until = self.n + self.cfg.cooldown_bars

    # --- one completed bar -------------------------------------------------------------------
    def on_bar(self, ctx: Context, i: int, can_signal: bool = True) -> None:
        bar = ctx.bars[i]
        self.n += 1
        close_ts = bar.ts + self.step
        d = session_date(bar.ts)
        self.book.new_day_if_needed(d)
        self.book.marks[self.symbol] = bar.open
        if self.mode != "backtest":
            try:
                self.scanner = proximity(ctx, i, self.cfg)
            except Exception:  # noqa: BLE001 - a display helper must never stop trading
                self.scanner = None

        # 0. a stop / kill asked us to get flat: at this bar's open
        if self.flatten_requested and self.position is not None:
            self._close(bar.open, bar.ts, self.flatten_requested)
        if self.flatten_requested:
            self.pending = None
            self.flatten_requested = ""

        # 1. the previous close's approved signal fills at this open
        if self.pending is not None and self.position is None:
            sig, qty, cid, sig_day = self.pending
            self.pending = None
            gapped = bar.open <= sig.stop if sig.direction == "long" else bar.open >= sig.stop
            if sig_day != d:
                self._emit(bar.ts, "skipped", "next bar is a new day; entry dropped")
            elif gapped:
                self._emit(bar.ts, "skipped", "opened through the stop; entry dropped")
            elif (
                self.risk.global_kill or self.bot in self.risk.killed_bots or self.risk.halt_reason
            ):
                self._emit(bar.ts, "skipped", "kill switch / halt came on before the fill")
            else:
                side: Side = "buy" if sig.direction == "long" else "sell"
                f = self.broker.fill(cid, self.symbol, side, qty, bar.open, bar.ts)
                if sig.direction == "long":
                    self.book.cash -= f.price * f.qty + f.fee
                else:
                    self.book.cash += f.price * f.qty - f.fee
                self.book.positions[self.bot] = Position(
                    self.symbol,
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
                self.stop_why, self.held = "stop loss", 0
                self.book.per_bot.setdefault(self.bot, _BotDay()).trades += 1
                self._emit(
                    bar.ts,
                    "entry",
                    f"{sig.direction} {qty} @ {f.price:.2f} ({sig.reason})",
                    f.price,
                )

        # 2. exits inside this bar, then move the stop with this bar's close
        pos = self.position
        if pos is not None:
            self.held += 1
            long = pos.direction == "long"
            hit_stop = bar.low <= pos.stop if long else bar.high >= pos.stop
            hit_tgt = pos.target is not None and (
                bar.high >= pos.target if long else bar.low <= pos.target
            )
            if hit_stop:
                self._close(
                    min(bar.open, pos.stop) if long else max(bar.open, pos.stop),
                    bar.ts,
                    self.stop_why,
                )
            elif hit_tgt:
                assert pos.target is not None
                self._close(
                    max(bar.open, pos.target) if long else min(bar.open, pos.target),
                    bar.ts,
                    "quick target",
                )
            elif minutes_to_close(close_ts) <= 5:
                self._close(bar.close, close_ts, "end of day")
            elif self.held >= self.cfg.max_hold_bars:
                self._close(bar.close, close_ts, "time exit")
            else:
                self._move_stop(pos, ctx, i, close_ts)
        self.book.marks[self.symbol] = bar.close

        # 3. a new signal at this bar's close
        if (
            not can_signal
            or self.position is not None
            or self.pending is not None
            or self.n <= self.cooldown_until
            or i + 1 >= len(ctx.bars)
            and self.mode == "backtest"
        ):
            return
        new_sig = evaluate(ctx, i, self.cfg)
        if new_sig is None:
            return
        cid = f"{self.bot}-{bar.ts.strftime('%Y%m%d%H%M')}"
        what = f"{new_sig.direction}: {new_sig.reason}"
        if not self.auto_trade or self.paused:
            self.last_signal = self._emit(
                close_ts,
                "signal",
                f"{what}; not traded ({'paused' if self.paused else 'watch only'})",
                bar.close,
            )
            return
        dec = self.risk.approve(
            OrderRequest(
                self.bot,
                self.symbol,
                new_sig.direction,
                bar.close,
                new_sig.stop,
                cid,
                close_ts,
                close_ts,
            ),
            self.book.account_for(self.bot),
        )
        if dec.ok:
            self.pending = (new_sig, dec.qty, cid, d)
            self.last_signal = self._emit(close_ts, "signal", f"{what}; {dec.reason}", bar.close)
        else:
            self.last_signal = self._emit(close_ts, "rejected", f"{what}; {dec.reason}", bar.close)

    def _move_stop(self, pos: Position, ctx: Context, i: int, ts: datetime) -> None:
        bar = ctx.bars[i]
        sign = 1 if pos.direction == "long" else -1
        r = pos.risk_per_share
        a = ctx.atr[i]
        new, why = pos.stop, self.stop_why
        if self.cfg.style in ("trend", "both") and a:
            trail = bar.close - sign * self.cfg.trail_atr * a
            if sign * (trail - new) > 0:
                new, why = trail, "trailing stop"
        if r > 0 and sign * (bar.close - pos.entry_price) >= self.cfg.profit_lock_r * r:
            lock = pos.entry_price + sign * self.cfg.profit_lock_keep_r * r
            if sign * (lock - new) > 0:
                new, why = lock, "profit lock"
        if new != pos.stop:
            pos.stop, self.stop_why = new, why
            self._emit(ts, "stop_moved", f"{why} → {new:.2f}", new)

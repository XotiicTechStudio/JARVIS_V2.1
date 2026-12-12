"""Trading Supervisor: runs every bot as its own asyncio task on one shared paper account.

- One bot crashing never stops the others: its task catches the error, the bot shows "error" and
  an event explains why.
- Every order goes through that bot's RiskManager (its Low/Medium/High numbers) against the shared
  Book, so account-wide limits (daily loss, exposure, open positions) cover all bots together.
- Kill switches. Policy (shown in the app): turning a kill switch on blocks every new order at once
  and closes the affected open positions at the NEXT bar's open (market). Bots keep watching and
  logging signals; nothing new is traded until the switch is turned off.
- Stale data: if a running bot's feed sends nothing for 3x the expected bar gap (at least 10 s),
  trading halts for every bot until the user presses Resume.
- Stop = close the position at the next bar's open, then stop. Pause = no new entries, the open
  position keeps its stops.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from worlds import bots as botcfg
from worlds.feed import Feed, resample
from worlds.store import Store
from worlds.trading.broker import PaperBroker
from worlds.trading.clock import session_date
from worlds.trading.engine import Book, BotEngine, Event
from worlds.trading.models import Bar, Trade
from worlds.trading.risk import PROFILES, RiskManager
from worlds.trading.strategies import Context

log = logging.getLogger("worlds.supervisor")

HISTORY = 600  # bars kept per bot for the indicators (EMA50 needs ~150 to settle)
DEFAULT_CASH = 10_000.0
STATUSES = ("stopped", "watching", "signal", "in_position", "paused", "stopping", "error")


@dataclass
class Runner:
    cfg: botcfg.BotConfig
    risk: RiskManager
    engine: BotEngine | None = None
    task: asyncio.Task[None] | None = None
    error: str = ""
    stop_requested: bool = False
    finished: str = ""
    history: list[Bar] = field(default_factory=list)
    last_bar: Bar | None = None
    last_bar_wall: float = 0.0

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    def status(self) -> str:
        if self.error:
            return "error"
        if not self.running or self.engine is None:
            return "stopped"
        if self.stop_requested:
            return "stopping"
        if self.engine.position is not None:
            return "in_position"
        if self.engine.paused:
            return "paused"
        if self.engine.pending is not None:
            return "signal"
        return "watching"


class Supervisor:
    def __init__(self, store: Store, feed: Feed | None = None) -> None:
        self.store = store
        self.feed = feed
        self.broker = PaperBroker()
        self.global_kill = bool(store.get("global_kill", False))
        self.halt_reason = ""
        self.runners: dict[str, Runner] = {}
        self.subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self.book = Book(self.start_cash() + self.realized_total())
        self._watchdog: asyncio.Task[None] | None = None
        self.desk: Any = None  # worlds.live.BrokerDesk once attached (real broker orders)
        for d in store.bots():
            try:
                cfg = botcfg.from_dict(d)
            except ValueError as e:
                log.warning("skipping a saved bot that no longer validates: %s", e)
                continue
            self.runners[cfg.id] = Runner(cfg, self._risk_for(cfg))

    # --- money ------------------------------------------------------------------------------
    def start_cash(self) -> float:
        return float(self.store.get("paper_start_cash", DEFAULT_CASH))

    def realized_total(self) -> float:
        return sum(t["pnl"] for t in self.store.trades(limit=10_000) if t["mode"] == "paper")

    def set_start_cash(self, amount: float) -> None:
        if any(r.running for r in self.runners.values()):
            raise ValueError("stop every bot before changing the paper account")
        if not 100 <= amount <= 10_000_000:
            raise ValueError("paper cash must be between 100 and 10,000,000")
        self.store.set("paper_start_cash", float(amount))
        self.book = Book(float(amount) + self.realized_total())

    def _risk_for(self, cfg: botcfg.BotConfig) -> RiskManager:
        rm = RiskManager(PROFILES[cfg.profile], allow_short=cfg.strategy.allow_short)
        rm.kill_all(self.global_kill)
        if cfg.id in set(self.store.get("killed_bots", [])):
            rm.kill_bot(cfg.id)
        if self.halt_reason:
            rm.halt(self.halt_reason)
        return rm

    # --- events -----------------------------------------------------------------------------
    def _publish(self, e: dict[str, Any]) -> None:
        e = {**e, "id": self.store.add_event(e)}
        for q in list(self.subscribers):
            if q.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    q.get_nowait()  # a slow page loses the oldest event, never blocks trading
            q.put_nowait(e)

    def note(self, bot: str, kind: str, text: str) -> None:
        self._publish(Event(datetime.now(UTC), bot, kind, text).as_dict())

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=500)
        self.subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        self.subscribers.discard(q)

    # --- bot config -------------------------------------------------------------------------
    def create_bot(self, data: dict[str, Any]) -> dict[str, Any]:
        cfg = botcfg.from_dict(data)
        if cfg.id in self.runners:
            raise ValueError(f"a bot called {cfg.id} already exists")
        self.store.save_bot(cfg.to_dict())
        self.runners[cfg.id] = Runner(cfg, self._risk_for(cfg))
        self.note(
            cfg.id,
            "info",
            f"bot created ({cfg.strategy.kind}, {cfg.profile} risk, "
            f"{'auto trade' if cfg.auto_trade else 'watch only'})",
        )
        return self.bot_state(cfg.id)

    def update_bot(self, bot_id: str, data: dict[str, Any]) -> dict[str, Any]:
        r = self._get(bot_id)
        if r.running:
            raise ValueError("stop the bot before changing its settings")
        cfg = botcfg.from_dict({**r.cfg.to_dict(), **data, "id": bot_id})
        self.store.save_bot(cfg.to_dict())
        r.cfg, r.risk, r.error = cfg, self._risk_for(cfg), ""
        self.note(bot_id, "info", "settings changed by the user")
        return self.bot_state(bot_id)

    def delete_bot(self, bot_id: str) -> None:
        r = self._get(bot_id)
        if r.running:
            raise ValueError("stop the bot before deleting it")
        self.store.delete_bot(bot_id)
        del self.runners[bot_id]
        self.note(bot_id, "info", "bot deleted (its trade history is kept)")

    def _get(self, bot_id: str) -> Runner:
        r = self.runners.get(bot_id)
        if r is None:
            raise KeyError(f"no bot called {bot_id}")
        return r

    # --- controls ---------------------------------------------------------------------------
    def start(self, bot_id: str) -> dict[str, Any]:
        r = self._get(bot_id)
        if r.running:
            return self.bot_state(bot_id)
        if self.feed is None:
            raise ValueError(
                "no market data feed: load a CSV replay first (live data needs Alpaca keys)"
            )
        if not self.feed.info.realtime and r.cfg.symbol not in self.feed.symbols():
            raise ValueError(f"the feed has no data for {r.cfg.symbol}")
        r.error, r.finished, r.stop_requested = "", "", False
        r.history = []
        r.risk = self._risk_for(r.cfg)
        r.task = asyncio.create_task(self._run(r), name=f"bot:{bot_id}")
        self._ensure_watchdog()
        return self.bot_state(bot_id)

    def stop(self, bot_id: str) -> dict[str, Any]:
        r = self._get(bot_id)
        if not r.running:
            return self.bot_state(bot_id)
        assert r.engine is not None
        if r.engine.position is None:
            r.engine.pending = None
            assert r.task is not None
            r.task.cancel()
            self.note(bot_id, "info", "stopped by the user")
        else:
            r.stop_requested = True
            r.engine.flatten_requested = "bot stopped"
            self.note(bot_id, "info", "stopping: the position closes at the next bar's open")
        return self.bot_state(bot_id)

    def pause(self, bot_id: str, on: bool = True) -> dict[str, Any]:
        r = self._get(bot_id)
        if r.engine is None or not r.running:
            raise ValueError("the bot isn't running")
        r.engine.paused = on
        if on:
            r.engine.pending = None
        self.note(bot_id, "info", "paused: no new entries" if on else "resumed")
        return self.bot_state(bot_id)

    def attach_desk(self, desk: Any) -> None:
        """Real broker orders (Alpaca paper or live) for bots that have broker_orders on."""
        self.desk = desk
        desk.stop_reason = self._stop_reason

    def _stop_reason(self, bot: str) -> str:
        if self.global_kill:
            return "global kill switch is on"
        if self.halt_reason:
            return "trading halted: " + self.halt_reason
        r = self.runners.get(bot)
        if r is not None and bot in r.risk.killed_bots:
            return "this bot is killed"
        return ""

    def kill_all(self, on: bool = True) -> None:
        if on and self.desk is not None:
            self.desk.disarm("kill switch")
        self.global_kill = on
        self.store.set("global_kill", on)
        for r in self.runners.values():
            r.risk.kill_all(on)
            if on and r.engine is not None and r.running:
                r.engine.pending = None
                if r.engine.position is not None:
                    r.engine.flatten_requested = "global kill switch"
        self.note(
            "*",
            "kill",
            "GLOBAL KILL SWITCH ON: no new orders; open positions close at the next bar's open"
            if on
            else "global kill switch off",
        )

    def kill_bot(self, bot_id: str, on: bool = True) -> dict[str, Any]:
        r = self._get(bot_id)
        r.risk.kill_bot(bot_id, on)
        killed = set(self.store.get("killed_bots", []))
        (killed.add if on else killed.discard)(bot_id)
        self.store.set("killed_bots", sorted(killed))
        if on and r.engine is not None and r.running:
            r.engine.pending = None
            if r.engine.position is not None:
                r.engine.flatten_requested = "bot kill switch"
        self.note(bot_id, "kill", "kill switch on" if on else "kill switch off")
        return self.bot_state(bot_id)

    def halt(self, reason: str) -> None:
        if self.halt_reason == reason:
            return
        self.halt_reason = reason
        for r in self.runners.values():
            r.risk.halt(reason)
            if r.engine is not None:
                r.engine.pending = None
        self.note(
            "*", "halt", f"trading halted: {reason}. New entries stay off until you press Resume."
        )

    def resume(self) -> None:
        self.halt_reason = ""
        for r in self.runners.values():
            r.risk.resume()
        self.note("*", "info", "trading resumed by the user")

    # --- the bot task -----------------------------------------------------------------------
    async def _run(self, r: Runner) -> None:
        cfg = r.cfg
        assert self.feed is not None
        minutes = botcfg.TIMEFRAMES[cfg.timeframe]
        base = self.feed.step(cfg.symbol)
        step = base * max(1, round(minutes / max(base.total_seconds() / 60, 1e-9)))
        source = f"{self.feed.info.mode}:{self.feed.info.source}"

        def on_trade(t: Trade) -> None:
            self.store.add_trade(t, source)

        broker = self.broker
        if self.desk is not None and cfg.broker_orders:
            from worlds.live import MirrorBroker

            broker = MirrorBroker(self.broker, self.desk, cfg.id, self.book)
        eng = BotEngine(
            cfg.id,
            cfg.symbol,
            cfg.strategy,
            r.risk,
            broker,
            self.book,
            step,
            "paper",
            on_event=lambda e: self._publish(e.as_dict()),
            on_trade=on_trade,
            auto_trade=cfg.auto_trade,
        )
        r.engine = eng
        r.last_bar_wall = time.monotonic()
        self.note(
            cfg.id,
            "info",
            f"started on {self.feed.info.provider} ({self.feed.info.mode}), {cfg.timeframe} bars",
        )
        pending: list[Bar] = []
        try:
            warm = getattr(self.feed, "warmup", None)
            if warm is not None:  # recent real bars for the indicators; never traded on
                hist = await warm(cfg.symbol)
                r.history.extend(resample(hist, minutes)[-HISTORY:])
                self.note(cfg.id, "info", f"warmed up on {len(hist)} recent bars (not traded)")
            async for bar in self.feed.bars(cfg.symbol):
                r.last_bar_wall = time.monotonic()
                if minutes > 1 and step > base:
                    pending.append(bar)
                    groups = resample(pending, minutes)
                    if len(groups) < 2:
                        continue
                    done, pending = groups[:-1], [b for b in pending if b.ts >= groups[-1].ts]
                else:
                    done = [bar]
                for b in done:
                    r.history.append(b)
                    if len(r.history) > HISTORY:
                        del r.history[: len(r.history) - HISTORY]
                    r.last_bar = b
                    eng.on_bar(Context(r.history), len(r.history) - 1)
                if r.stop_requested and eng.position is None:
                    self.note(cfg.id, "info", "stopped (position closed)")
                    return
            if eng.position is not None and r.last_bar is not None:
                eng._close(r.last_bar.close, r.last_bar.ts + step, "end of data")
            r.finished = "replay finished"
            self.note(cfg.id, "info", "the recorded data ran out; bot stopped")
        except asyncio.CancelledError:
            raise
        except Exception as e:  # one bot's failure must never take the others down
            log.exception("bot %s crashed", cfg.id)
            r.error = f"{type(e).__name__}: {e}"[:300]
            self.note(cfg.id, "error", f"bot crashed and stopped: {r.error}")

    # --- stale data watchdog ----------------------------------------------------------------
    def _expected_gap(self, r: Runner) -> float:
        if self.feed is None:
            return 60.0
        speed = getattr(self.feed, "speed", 1.0) or 0.0
        secs = self.feed.step(r.cfg.symbol).total_seconds()
        return secs / speed if speed else 0.5

    def check_stale(self) -> None:
        now = time.monotonic()
        for r in self.runners.values():
            if not r.running or r.engine is None:
                continue
            expect = getattr(self.feed, "expect_bar_now", None)
            if expect is not None and not expect():
                r.last_bar_wall = now  # market closed: no bars is normal
                continue
            limit = max(3 * self._expected_gap(r), 10.0, getattr(self.feed, "stale_after", 0.0))
            if now - r.last_bar_wall > limit:
                self.halt(f"no market data for {r.cfg.symbol} for {int(now - r.last_bar_wall)} s")

    def _ensure_watchdog(self) -> None:
        if self._watchdog is None or self._watchdog.done():
            self._watchdog = asyncio.create_task(self._watch(), name="stale-watchdog")

    async def _watch(self) -> None:
        while any(r.running for r in self.runners.values()):
            await asyncio.sleep(2)
            self.check_stale()

    async def shutdown(self) -> None:
        tasks = [r.task for r in self.runners.values() if r.task and not r.task.done()]
        if self._watchdog:
            tasks.append(self._watchdog)
        for t in tasks:
            t.cancel()
        for t in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await t

    # --- state for the dashboard ------------------------------------------------------------
    def bot_state(self, bot_id: str) -> dict[str, Any]:
        r = self._get(bot_id)
        eng = r.engine
        pos = eng.position if eng is not None else None
        today = self.book.day.isoformat() if self.book.day else datetime.now(UTC).date().isoformat()
        day_trades = self.store.trades(bot=bot_id, since=today, limit=500)
        wins = sum(1 for t in day_trades if t["pnl"] > 0)
        return {
            "id": bot_id,
            "config": r.cfg.to_dict(),
            "status": r.status(),
            "error": r.error,
            "finished": r.finished,
            "killed": bot_id in r.risk.killed_bots,
            "profile": PROFILES[r.cfg.profile].describe(),
            "position": None
            if pos is None
            else {
                "direction": pos.direction,
                "qty": pos.qty,
                "entry": pos.entry_price,
                "stop": round(pos.stop, 4),
                "target": pos.target,
                "since": pos.entry_ts.isoformat(),
                "mark": self.book.marks.get(pos.symbol),
                "reason": pos.entry_reason,
            },
            "last_signal": eng.last_signal.as_dict()
            if eng is not None and eng.last_signal
            else None,
            "scanner": eng.scanner if eng is not None else None,
            "last_bar": None
            if r.last_bar is None
            else {"ts": r.last_bar.ts.isoformat(), "close": r.last_bar.close},
            "today": {
                "trades": len(day_trades),
                "wins": wins,
                "pnl": round(sum(t["pnl"] for t in day_trades), 2),
            },
        }

    def quotes(self) -> dict[str, dict[str, float]]:
        """Last price and change vs the previous session's close, per symbol, from real bars."""
        out: dict[str, dict[str, float]] = {}
        for r in self.runners.values():
            h, sym = r.history, r.cfg.symbol
            if sym in out or not h:
                continue
            last, day = h[-1], session_date(h[-1].ts)
            prev = next((b.close for b in reversed(h) if session_date(b.ts) < day), None)
            q = {"last": round(last.close, 2), "ts": last.ts.timestamp()}
            if prev:
                q["change_pct"] = round((last.close / prev - 1) * 100, 2)
            out[sym] = q
        return out

    def state(self) -> dict[str, Any]:
        info = None
        if self.feed is not None:
            i = self.feed.info
            info = {
                "provider": i.provider,
                "mode": i.mode,
                "realtime": i.realtime,
                "source": i.source,
                "timezone": i.timezone,
                "symbols": self.feed.symbols(),
                "speed": getattr(self.feed, "speed", None),
                "progress": getattr(self.feed, "progress", None),
            }
        return {
            "quotes": self.quotes(),
            "mode": "paper",
            "live_trading": bool(self.desk is not None and self.desk.armed()),
            "broker": self.desk.status() if self.desk is not None else None,
            "feed": info,
            "global_kill": self.global_kill,
            "halt": self.halt_reason,
            "kill_policy": "New orders stop at once; open positions close at the next bar's open.",
            "account": {
                "start_cash": self.start_cash(),
                "cash": round(self.book.cash, 2),
                "equity": round(self.book.equity(), 2),
                "realized_today": round(self.book.realized_today, 2),
                "unrealized": round(self.book.unrealized(), 2),
            },
            "bots": [self.bot_state(b) for b in self.runners],
            "now": datetime.now(UTC).isoformat(),
        }

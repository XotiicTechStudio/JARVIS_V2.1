"""Real broker orders through Alpaca: its paper account (fake money at a real broker) or LIVE (real
money). The bots' decisions don't change: each simulated fill of a bot that has `broker_orders` on
is mirrored as a real order here, and only if every rule below allows it.

Rules, enforced in this code (never in a prompt):
- Mode "off" (default): simulated only, nothing reaches a broker.
- Mode "alpaca-paper": orders go to Alpaca's paper account. Mode "live": REAL MONEY.
- Live entries need the switch ARMED today: live keys saved, the user types the exact phrase and
  sets three dollar limits (per order, total capital, daily loss). Arming ends with the trading
  day; it must be armed again each day. The kill switch disarms it.
- Long stock only: entries are BUY orders paid from settled cash (Alpaca's "cash", not "buying
  power"): no shorts, no options, no margin, no leverage. Entry size is cut to fit the limits and
  the cash, or skipped when under one share.
- The pattern-day-trader rule is respected (no 4th day trade in 5 days under $25,000).
- Reaching the daily loss limit disarms live trading.
- Kill switch, halt, a killed bot or disarming stop NEW entries. EXITS are always sent, so a real
  position can always be closed; if that fails the page says so and tells you to close it at Alpaca.
- Every price shown comes from the broker's own fills. Keys stay in this PC's server: never logged,
  never sent to the page (only "saved, ends in ABCD").
"""

from __future__ import annotations

import asyncio
import math
import os
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from worlds.store import Store
from worlds.trading.broker import PaperBroker
from worlds.trading.clock import eastern_offset, session_date
from worlds.trading.engine import Book
from worlds.trading.models import Fill, Side

MODES = ("off", "alpaca-paper", "live")
LIVE_SWITCH = "WORLDS_ALLOW_LIVE"
LIVE_LOCKED = (f"Real-money trading is locked in this build. To unlock it on this PC only, set the "
               f"environment variable {LIVE_SWITCH}=1 and restart the Worlds. Paper and "
               "simulated trading work without it.")


def live_allowed() -> bool:
    """Real money is off unless the owner unlocked it on this PC (never by default)."""
    return os.environ.get(LIVE_SWITCH) == "1"
LABEL = {"off": "simulated", "alpaca-paper": "Alpaca paper", "live": "LIVE (real money)"}
PHRASE = "REAL MONEY"
KEY_ID = re.compile(r"[A-Z0-9]{16,40}")
SECRET = re.compile(r"[A-Za-z0-9/+=]{20,100}")
ENV_NAMES = {
    "alpaca-paper": ("ALPACA_PAPER_KEY_ID", "ALPACA_PAPER_SECRET_KEY"),
    "live": ("ALPACA_LIVE_KEY_ID", "ALPACA_LIVE_SECRET_KEY"),
}
PDT_EQUITY = 25_000.0


class AlpacaError(Exception):
    pass


# --- keys -------------------------------------------------------------------------------------
class KeyStore:
    """Alpaca keys from the environment, else from `.env` in the Worlds data folder (outside the
    code folder, never committed). Values never leave this object except to the HTTP client."""

    def __init__(self, folder: Path) -> None:
        self.path = folder / ".env"

    def _file(self) -> dict[str, str]:
        out: dict[str, str] = {}
        if self.path.is_file():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                k, sep, v = line.partition("=")
                if sep and not k.strip().startswith("#"):
                    out[k.strip()] = v.strip()
        return out

    def get(self, mode: str) -> tuple[str, str] | None:
        names = ENV_NAMES.get(mode)
        if names is None:
            return None
        f = self._file()
        kid, sec = (os.environ.get(n) or f.get(n, "") for n in names)
        return (kid, sec) if kid and sec else None

    def save(self, mode: str, key_id: str, secret: str) -> None:
        if mode not in ENV_NAMES:
            raise ValueError("keys are for alpaca-paper or live")
        key_id, secret = key_id.strip(), secret.strip()
        if not KEY_ID.fullmatch(key_id):
            raise ValueError("that doesn't look like an Alpaca key ID (capital letters and digits)")
        if not SECRET.fullmatch(secret):
            raise ValueError("that doesn't look like an Alpaca secret key")
        f = self._file()
        a, b = ENV_NAMES[mode]
        f[a], f[b] = key_id, secret
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        body = "# Alpaca keys for the Worlds server. Keep this file private.\n"
        tmp.write_text(body + "".join(f"{k}={v}\n" for k, v in f.items()), encoding="utf-8")
        tmp.replace(self.path)

    def forget(self, mode: str) -> None:
        f = self._file()
        for n in ENV_NAMES.get(mode, ()):
            f.pop(n, None)
        if self.path.is_file():
            self.path.write_text("".join(f"{k}={v}\n" for k, v in f.items()), encoding="utf-8")

    def describe(self, mode: str) -> str | None:
        k = self.get(mode)
        return f"saved, key ID ends in {k[0][-4:]}" if k else None


# --- Alpaca REST --------------------------------------------------------------------------------
Http = Callable[[str, str, dict[str, Any] | None], Awaitable[tuple[int, Any]]]


class AlpacaClient:
    BASES = {
        "alpaca-paper": "https://paper-api.alpaca.markets",
        "live": "https://api.alpaca.markets",
    }

    def __init__(self, mode: str, key_id: str, secret: str, http: Http | None = None) -> None:
        self.base = self.BASES[mode]
        self._headers = {"APCA-API-KEY-ID": key_id, "APCA-API-SECRET-KEY": secret}
        self._http = http

    async def _req(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        if self._http is not None:
            status, data = await self._http(method, path, body)
        else:
            import aiohttp

            async with aiohttp.ClientSession(
                headers=self._headers, timeout=aiohttp.ClientTimeout(total=15)
            ) as s:
                async with s.request(method, self.base + path, json=body) as r:
                    status = r.status
                    data = await r.json(content_type=None) if r.content_length != 0 else None
        if status >= 400:
            msg = data.get("message") if isinstance(data, dict) else None
            raise AlpacaError(msg or f"Alpaca answered {status}")
        return data

    async def account(self) -> dict[str, Any]:
        return dict(await self._req("GET", "/v2/account"))

    async def clock(self) -> dict[str, Any]:
        return dict(await self._req("GET", "/v2/clock"))

    async def asset(self, symbol: str) -> dict[str, Any]:
        return dict(await self._req("GET", f"/v2/assets/{symbol}"))

    async def positions(self) -> list[dict[str, Any]]:
        return list(await self._req("GET", "/v2/positions"))

    async def submit(self, symbol: str, qty: int, side: Side, client_id: str) -> dict[str, Any]:
        body = {
            "symbol": symbol,
            "qty": str(qty),
            "side": side,
            "type": "market",
            "time_in_force": "day",
            "client_order_id": client_id,
        }
        return dict(await self._req("POST", "/v2/orders", body))

    async def order(self, order_id: str) -> dict[str, Any]:
        return dict(await self._req("GET", f"/v2/orders/{order_id}"))

    async def cancel(self, order_id: str) -> None:
        await self._req("DELETE", f"/v2/orders/{order_id}")

    async def wait_fill(
        self, order_id: str, timeout: float = 30, poll: float = 1.0
    ) -> dict[str, Any]:
        """The order once filled (or partly filled when time runs out: the rest is cancelled)."""
        end = time.monotonic() + timeout
        while True:
            o = await self.order(order_id)
            if o.get("status") == "filled":
                return o
            if o.get("status") in ("canceled", "expired", "rejected", "suspended"):
                if float(o.get("filled_qty") or 0) > 0:
                    return o
                raise AlpacaError(f"order {o.get('status')}")
            if time.monotonic() > end:
                try:
                    await self.cancel(order_id)
                except AlpacaError:
                    pass
                o = await self.order(order_id)
                if float(o.get("filled_qty") or 0) > 0:
                    return o
                raise AlpacaError("order not filled in time (cancelled)")
            await asyncio.sleep(poll)


# --- the desk -------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Intent:
    bot: str
    symbol: str
    side: Side
    qty: int
    ref_price: float
    entry: bool
    reason: str = ""


def _day_start_utc(now: datetime) -> str:
    """Midnight New York time today, as a UTC ISO string (for "today's" broker trades)."""
    d = session_date(now)
    local_midnight = datetime(d.year, d.month, d.day, tzinfo=UTC)
    return (local_midnight - eastern_offset(now)).isoformat()


class BrokerDesk:
    def __init__(
        self,
        store: Store,
        folder: Path,
        note: Callable[[str, str, str], None],
        client_factory: Callable[[str, str, str], AlpacaClient] | None = None,
        fill_timeout: float = 30,
    ) -> None:
        self.store = store
        self.keys = KeyStore(folder)
        self.note = note
        self.mode: str = store.get("broker_mode", "off")
        if self.mode == "live" and not live_allowed():
            self.mode = "off"  # locked build: a saved live mode falls back to simulated
        if self.mode not in MODES:
            self.mode = "off"
        self.arm_state: dict[str, Any] | None = store.get("live_arm")
        self.ledger: dict[str, dict[str, Any]] = store.get("broker_positions", {})
        self.alert = ""
        self.stop_reason: Callable[[str], str] = lambda bot: ""
        self._factory = client_factory or (lambda mode, k, s: AlpacaClient(mode, k, s))
        self._fill_timeout = fill_timeout
        self._queue: asyncio.Queue[Intent] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None

    # --- state --------------------------------------------------------------------------------
    def client(self, mode: str) -> AlpacaClient:
        k = self.keys.get(mode)
        if k is None:
            raise ValueError(f"no {LABEL.get(mode, mode)} keys saved yet")
        return self._factory(mode, *k)

    def armed(self, now: datetime | None = None) -> bool:
        a = self.arm_state
        now = now or datetime.now(UTC)
        return self.mode == "live" and bool(a) and a["day"] == session_date(now).isoformat()  # type: ignore[index]

    def realized_today(self, mode: str) -> float:
        rows = self.store.broker_trades(mode=mode, since=_day_start_utc(datetime.now(UTC)))
        return round(sum(r["pnl"] for r in rows), 2)

    def exposure(self, mode: str) -> float:
        return round(
            sum(p["qty"] * p["entry_price"] for p in self.ledger.values() if p["mode"] == mode), 2
        )

    def status(self) -> dict[str, Any]:
        a = self.arm_state if self.armed() else None
        return {
            "mode": self.mode,
            "label": LABEL[self.mode],
            "keys": {m: self.keys.describe(m) for m in ENV_NAMES},
            "armed": bool(a),
            "limits": None
            if a is None
            else {k: a[k] for k in ("max_order", "max_capital", "max_daily_loss")},
            "armed_at": None if a is None else a["armed_at"],
            "phrase": PHRASE,
            "realized_today": {m: self.realized_today(m) for m in ENV_NAMES},
            "exposure": {m: self.exposure(m) for m in ENV_NAMES},
            "positions": [{"bot": b, **p} for b, p in self.ledger.items()],
            "alert": self.alert,
            "rules": [
                "Long stock only: no shorts, options, margin or leverage.",
                "Entries are paid from settled cash and cut to fit your limits.",
                "Live must be armed every trading day; the kill switch disarms it.",
                "Exits are always sent, so a real position can always be closed.",
            ],
        }

    def _save(self) -> None:
        self.store.set("broker_positions", self.ledger)

    # --- controls -------------------------------------------------------------------------------
    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            raise ValueError("mode must be off, alpaca-paper or live")
        if mode == self.mode:
            return
        if self.ledger:
            raise ValueError(
                "close the open broker positions first (they belong to the current mode)"
            )
        if mode != "off" and self.keys.get(mode) is None:
            raise ValueError(f"save your {LABEL[mode]} keys first")
        if mode == "live" and not live_allowed():
            raise ValueError(LIVE_LOCKED)
        self.mode = mode
        self.store.set("broker_mode", mode)
        if mode != "live":
            self.disarm("mode changed", quiet=True)
        self.note("*", "broker", f"broker mode: {LABEL[mode]}")

    async def arm(self, phrase: Any, max_order: Any, max_capital: Any, max_daily_loss: Any) -> None:
        if not live_allowed():
            raise ValueError(LIVE_LOCKED)
        if self.mode != "live":
            raise ValueError("switch the mode to live first")
        if phrase != PHRASE:
            raise ValueError(f"type {PHRASE} exactly to arm live trading")
        nums = {}
        for name, v in (
            ("max_order", max_order),
            ("max_capital", max_capital),
            ("max_daily_loss", max_daily_loss),
        ):
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 1 <= v <= 1_000_000:
                raise ValueError(
                    f"{name.replace('_', ' ')} must be a dollar amount from 1 to 1,000,000"
                )
            nums[name] = float(v)
        if nums["max_order"] > nums["max_capital"]:
            raise ValueError("the per-order limit can't be bigger than the capital limit")
        if nums["max_daily_loss"] > nums["max_capital"]:
            raise ValueError("the daily loss limit can't be bigger than the capital limit")
        acct = await self.client("live").account()
        if (
            acct.get("status") != "ACTIVE"
            or acct.get("trading_blocked")
            or acct.get("account_blocked")
        ):
            raise ValueError(
                f"your Alpaca account can't trade right now (status {acct.get('status')})"
            )
        cash = float(acct.get("cash") or 0)
        if nums["max_capital"] > cash:
            raise ValueError(
                f"your account has ${cash:,.2f} cash; set the capital limit at or below that"
            )
        now = datetime.now(UTC)
        self.arm_state = {"day": session_date(now).isoformat(), "armed_at": now.isoformat(), **nums}
        self.store.set("live_arm", self.arm_state)
        self.note(
            "*",
            "kill",
            f"LIVE TRADING ARMED for today: up to ${nums['max_capital']:,.0f} of real "
            f"money, ${nums['max_order']:,.0f} per order, "
            f"stops after a ${nums['max_daily_loss']:,.0f} loss",
        )

    def disarm(self, why: str, quiet: bool = False) -> None:
        was = self.armed()
        self.arm_state = None
        self.store.set("live_arm", None)
        if was and not quiet:
            self.note("*", "kill", f"live trading disarmed: {why}")

    async def close_all(self) -> None:
        for bot in list(self.ledger):
            await self._exit(
                Intent(
                    bot,
                    self.ledger[bot]["symbol"],
                    "sell",
                    self.ledger[bot]["qty"],
                    0,
                    False,
                    "closed by you",
                )
            )

    async def account_view(self, mode: str) -> dict[str, Any]:
        c = self.client(mode)
        acct, clock, pos = await asyncio.gather(c.account(), c.clock(), c.positions())
        f = lambda k: float(acct.get(k) or 0)  # noqa: E731
        return {
            "mode": mode,
            "status": acct.get("status"),
            "cash": f("cash"),
            "equity": f("equity"),
            "buying_power": f("buying_power"),
            "daytrade_count": int(acct.get("daytrade_count") or 0),
            "pattern_day_trader": bool(acct.get("pattern_day_trader")),
            "trading_blocked": bool(acct.get("trading_blocked")),
            "market_open": bool(clock.get("is_open")),
            "positions": [
                {
                    k: p.get(k)
                    for k in ("symbol", "qty", "avg_entry_price", "market_value", "unrealized_pl")
                }
                for p in pos
            ],
        }

    # --- orders ---------------------------------------------------------------------------------
    def on_fill(self, it: Intent) -> None:
        """Called (sync, inside the event loop) for every simulated fill of a broker-enabled bot."""
        if it.entry and self.mode == "off":
            return
        if not it.entry and it.bot not in self.ledger:
            return
        self._queue.put_nowait(it)
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._worker(), name="broker-desk")

    async def drain(self) -> None:
        """Wait until every queued order has been handled (tests, shutdown)."""
        await self._queue.join()

    async def _worker(self) -> None:
        while True:
            it = await self._queue.get()
            try:
                await (self._entry(it) if it.entry else self._exit(it))
            except Exception as e:  # noqa: BLE001 - one bad order must not stop the desk
                self.note(it.bot, "broker", f"broker order failed: {e}")
            finally:
                self._queue.task_done()

    def _entry_block(self, it: Intent, mode: str) -> str:
        if it.side != "buy":
            return "shorts are never sent to a broker"
        if it.bot in self.ledger:
            return "already holds a broker position"
        stop = self.stop_reason(it.bot)
        if stop:
            return stop
        if mode == "live":
            if not self.armed():
                return "live trading is not armed today"
            assert self.arm_state is not None
            if self.realized_today("live") <= -self.arm_state["max_daily_loss"]:
                self.disarm("daily loss limit reached")
                return "daily loss limit reached"
        return ""

    async def _entry(self, it: Intent) -> None:
        mode = self.mode
        why = self._entry_block(it, mode)
        if why:
            self.note(it.bot, "broker", f"{LABEL[mode]}: no order ({why})")
            return
        c = self.client(mode)
        clock = await c.clock()
        if not clock.get("is_open"):
            self.note(it.bot, "broker", f"{LABEL[mode]}: no order (market closed)")
            return
        acct = await c.account()
        if (
            acct.get("status") != "ACTIVE"
            or acct.get("trading_blocked")
            or acct.get("account_blocked")
        ):
            self.note(it.bot, "broker", f"{LABEL[mode]}: no order (account can't trade)")
            return
        cash, equity = float(acct.get("cash") or 0), float(acct.get("equity") or 0)
        if equity < PDT_EQUITY and int(acct.get("daytrade_count") or 0) >= 3:
            self.note(
                it.bot,
                "broker",
                f"{LABEL[mode]}: no order (pattern-day-trader rule: 3 day trades "
                "in 5 days under $25,000)",
            )
            return
        asset = await c.asset(it.symbol)
        if not asset.get("tradable"):
            self.note(it.bot, "broker", f"{LABEL[mode]}: no order ({it.symbol} isn't tradable)")
            return
        price, qty = it.ref_price, it.qty
        if mode == "live":
            assert self.arm_state is not None
            a = self.arm_state
            qty = min(
                qty,
                math.floor(a["max_order"] / price),
                math.floor((a["max_capital"] - self.exposure("live")) / price),
            )
        qty = min(
            qty, math.floor(cash * 0.98 / price)
        )  # settled cash only, a little room for slippage
        if qty < 1:
            self.note(
                it.bot,
                "broker",
                f"{LABEL[mode]}: no order (limits or cash allow less than 1 share)",
            )
            return
        cid = f"w-{it.bot[:24]}-{int(time.time() * 1000)}"
        o = await c.submit(it.symbol, qty, "buy", cid)
        f = await c.wait_fill(o["id"], self._fill_timeout)
        fq, fp = int(float(f.get("filled_qty") or 0)), float(f.get("filled_avg_price") or 0)
        if fq < 1 or fp <= 0:
            self.note(it.bot, "broker", f"{LABEL[mode]}: order not filled")
            return
        self.ledger[it.bot] = {
            "symbol": it.symbol,
            "qty": fq,
            "entry_price": fp,
            "entry_ts": datetime.now(UTC).isoformat(),
            "entry_order": o["id"],
            "mode": mode,
        }
        self._save()
        self.note(it.bot, "broker", f"{LABEL[mode]}: bought {fq} {it.symbol} @ {fp:.2f}")

    async def _exit(self, it: Intent) -> None:
        p = self.ledger.get(it.bot)
        if p is None:
            return
        mode = p["mode"]
        c = self.client(mode)
        last: Exception | None = None
        f: dict[str, Any] | None = None
        oid = ""
        for attempt in range(3):
            try:
                o = await c.submit(
                    p["symbol"], p["qty"], "sell", f"w-{it.bot[:24]}-x{int(time.time() * 1000)}"
                )
                oid = o["id"]
                f = await c.wait_fill(oid, self._fill_timeout)
                break
            except AlpacaError as e:
                last = e
                await asyncio.sleep(0 if self._fill_timeout < 1 else 2 * (attempt + 1))
        if f is None:
            self.alert = (
                f"Could not close {p['qty']} {p['symbol']} at {LABEL[mode]}: {last}. "
                "Close it in your Alpaca account."
            )
            self.note(it.bot, "kill", self.alert)
            return
        fq, fp = int(float(f.get("filled_qty") or 0)), float(f.get("filled_avg_price") or 0)
        pnl = round((fp - p["entry_price"]) * fq, 2)
        self.store.add_broker_trade(
            {
                "bot": it.bot,
                "symbol": p["symbol"],
                "mode": mode,
                "qty": fq,
                "entry_price": p["entry_price"],
                "entry_ts": p["entry_ts"],
                "exit_price": fp,
                "exit_ts": datetime.now(UTC).isoformat(),
                "pnl": pnl,
                "entry_order": p["entry_order"],
                "exit_order": oid,
                "exit_reason": it.reason or "exit",
            }
        )
        if fq < p["qty"]:
            p["qty"] -= fq
            self.alert = (
                f"Only {fq} of {p['qty'] + fq} {p['symbol']} sold; "
                f"{p['qty']} still open at {LABEL[mode]}."
            )
            self.note(it.bot, "kill", self.alert)
        else:
            self.ledger.pop(it.bot)
        self._save()
        self.note(
            it.bot, "broker", f"{LABEL[mode]}: sold {fq} {p['symbol']} @ {fp:.2f} ({pnl:+.2f})"
        )
        if (
            mode == "live"
            and self.arm_state
            and self.realized_today("live") <= -self.arm_state["max_daily_loss"]
        ):
            self.disarm("daily loss limit reached")


class MirrorBroker(PaperBroker):
    """The simulated broker for one bot, which also hands each fill to the desk."""

    def __init__(self, inner: PaperBroker, desk: BrokerDesk, bot: str, book: Book) -> None:
        super().__init__(inner.costs)
        self.inner, self.desk, self.bot, self.book = inner, desk, bot, book
        self.fills = inner.fills

    def fill(
        self, client_id: str, symbol: str, side: Side, qty: int, ref_price: float, ts: datetime
    ) -> Fill:
        entry = self.book.positions.get(self.bot) is None  # an exit fills while the position exists
        f = self.inner.fill(client_id, symbol, side, qty, ref_price, ts)
        self.desk.on_fill(
            Intent(self.bot, symbol, side, qty, f.price, entry, "" if entry else "bot exit")
        )
        return f

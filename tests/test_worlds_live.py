"""Real broker orders (worlds.live): the safety rules, against a fake Alpaca (no network)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from worlds.live import PHRASE, AlpacaClient, BrokerDesk, Intent, KeyStore
from worlds.store import Store

KID, SEC = "PKTESTKEY1234567890", "s" * 40


@pytest.fixture(autouse=True)
def _live_unlocked(monkeypatch):
    """These tests check the live rules themselves, so live is unlocked for them only."""
    monkeypatch.setenv("WORLDS_ALLOW_LIVE", "1")


class FakeAlpaca:
    def __init__(self) -> None:
        self.cash = 5000.0
        self.equity = 5000.0
        self.is_open = True
        self.daytrades = 0
        self.orders: list[dict[str, Any]] = []
        self.fill_price = 100.0
        self.reject = False

    async def __call__(
        self, method: str, path: str, body: dict[str, Any] | None
    ) -> tuple[int, Any]:
        if path == "/v2/account":
            return 200, {
                "status": "ACTIVE",
                "cash": str(self.cash),
                "equity": str(self.equity),
                "buying_power": str(self.cash * 4),
                "daytrade_count": self.daytrades,
            }
        if path == "/v2/clock":
            return 200, {"is_open": self.is_open}
        if path.startswith("/v2/assets/"):
            return 200, {"tradable": True}
        if path == "/v2/positions":
            return 200, []
        if path == "/v2/orders" and method == "POST":
            if self.reject:
                return 403, {"message": "insufficient buying power"}
            assert body is not None
            o = {"id": f"o{len(self.orders)}", **body}
            self.orders.append(o)
            return 200, o
        if path.startswith("/v2/orders/"):
            o = next(x for x in self.orders if x["id"] == path.rsplit("/", 1)[1])
            return 200, {
                "id": o["id"],
                "status": "filled",
                "filled_qty": o["qty"],
                "filled_avg_price": str(self.fill_price),
            }
        return 404, {"message": "not found"}


def make(tmp_path: Path, fake: FakeAlpaca, mode: str = "live") -> tuple[BrokerDesk, list[str]]:
    notes: list[str] = []
    desk = BrokerDesk(
        Store(tmp_path / "w.db"),
        tmp_path,
        lambda b, k, t: notes.append(t),
        client_factory=lambda m, k, s: AlpacaClient(m, k, s, http=fake),
        fill_timeout=0.1,
    )
    desk.keys.save("alpaca-paper", KID, SEC)
    desk.keys.save("live", KID, SEC)
    desk.set_mode(mode)
    return desk, notes


def test_keys_are_validated_saved_privately_and_never_shown(tmp_path: Path):
    ks = KeyStore(tmp_path)
    with pytest.raises(ValueError):
        ks.save("live", "short", SEC)
    with pytest.raises(ValueError):
        ks.save("bank", KID, SEC)
    ks.save("live", KID, SEC)
    assert ks.get("live") == (KID, SEC)
    assert ks.describe("live") == "saved, key ID ends in 7890" and SEC not in ks.describe("live")
    ks.forget("live")
    assert ks.get("live") is None


async def test_live_needs_arming_with_the_phrase_and_sane_limits(tmp_path: Path):
    fake = FakeAlpaca()
    desk, _ = make(tmp_path, fake)
    assert not desk.armed()
    desk.on_fill(Intent("qqq", "QQQ", "buy", 5, 100.0, True))
    await desk.drain()
    assert fake.orders == []  # not armed: nothing sent
    with pytest.raises(ValueError, match="REAL MONEY"):
        await desk.arm("yes", 500, 2000, 100)
    with pytest.raises(ValueError, match="per-order"):
        await desk.arm(PHRASE, 3000, 2000, 100)
    with pytest.raises(ValueError, match="cash"):
        await desk.arm(PHRASE, 500, 9000, 100)  # more than the account's cash
    await desk.arm(PHRASE, 500, 2000, 100)
    assert desk.armed() and desk.status()["limits"]["max_order"] == 500


async def test_entries_are_cut_to_limits_exits_always_go_and_shorts_never(tmp_path: Path):
    fake = FakeAlpaca()
    desk, notes = make(tmp_path, fake)
    await desk.arm(PHRASE, 500, 2000, 100)
    desk.on_fill(Intent("qqq", "QQQ", "sell", 5, 100.0, True))  # a short entry
    await desk.drain()
    assert fake.orders == [] and any("shorts" in n for n in notes)
    desk.on_fill(Intent("qqq", "QQQ", "buy", 20, 100.0, True))  # $2,000 wanted, $500 per order
    await desk.drain()
    assert fake.orders[-1]["qty"] == "5" and fake.orders[-1]["side"] == "buy"
    assert desk.ledger["qqq"]["qty"] == 5
    desk.disarm("test")  # disarmed: the exit must still be sent
    fake.fill_price = 98.0
    desk.on_fill(Intent("qqq", "QQQ", "sell", 20, 98.0, False))
    await desk.drain()
    assert fake.orders[-1]["side"] == "sell" and fake.orders[-1]["qty"] == "5"
    assert "qqq" not in desk.ledger
    t = desk.store.broker_trades(mode="live")[0]
    assert t["pnl"] == -10.0 and t["qty"] == 5


async def test_daily_loss_limit_disarms_and_kill_blocks_entries(tmp_path: Path):
    fake = FakeAlpaca()
    desk, _ = make(tmp_path, fake)
    await desk.arm(PHRASE, 1000, 2000, 30)
    desk.on_fill(Intent("a", "QQQ", "buy", 10, 100.0, True))
    await desk.drain()
    fake.fill_price = 96.0  # -$40 on 10 shares: over the $30 daily limit
    desk.on_fill(Intent("a", "QQQ", "sell", 10, 96.0, False))
    await desk.drain()
    assert not desk.armed()
    await desk.arm(PHRASE, 1000, 2000, 300)
    desk.stop_reason = lambda bot: "global kill switch is on"
    n = len(fake.orders)
    desk.on_fill(Intent("b", "QQQ", "buy", 1, 100.0, True))
    await desk.drain()
    assert len(fake.orders) == n


async def test_cash_only_market_hours_and_pattern_day_trader(tmp_path: Path):
    fake = FakeAlpaca()
    desk, notes = make(tmp_path, fake, mode="alpaca-paper")  # paper at Alpaca: no arming needed
    fake.is_open = False
    desk.on_fill(Intent("a", "QQQ", "buy", 1, 100.0, True))
    await desk.drain()
    assert fake.orders == [] and "market closed" in notes[-1]
    fake.is_open, fake.daytrades = True, 3
    desk.on_fill(Intent("a", "QQQ", "buy", 1, 100.0, True))
    await desk.drain()
    assert fake.orders == [] and "pattern-day-trader" in notes[-1]
    fake.daytrades, fake.cash = 0, 250.0
    desk.on_fill(Intent("a", "QQQ", "buy", 10, 100.0, True))
    await desk.drain()
    assert fake.orders[-1]["qty"] == "2"  # settled cash only ($250 -> 2 shares), never margin


async def test_failed_exit_raises_an_alert(tmp_path: Path):
    fake = FakeAlpaca()
    desk, _ = make(tmp_path, fake, mode="alpaca-paper")
    desk.on_fill(Intent("a", "QQQ", "buy", 1, 100.0, True))
    await desk.drain()
    fake.reject = True
    desk.on_fill(Intent("a", "QQQ", "sell", 1, 100.0, False))
    await desk.drain()
    assert "Close it in your Alpaca account" in desk.alert and "a" in desk.ledger


def test_mode_rules(tmp_path: Path):
    desk = BrokerDesk(Store(tmp_path / "w.db"), tmp_path, lambda *a: None)
    with pytest.raises(ValueError, match="keys"):
        desk.set_mode("live")
    with pytest.raises(ValueError):
        desk.set_mode("yolo")
    desk.ledger["x"] = {
        "symbol": "QQQ",
        "qty": 1,
        "entry_price": 1.0,
        "mode": "alpaca-paper",
        "entry_ts": datetime.now(UTC).isoformat(),
        "entry_order": "o",
    }
    desk.keys.save("live", KID, SEC)
    with pytest.raises(ValueError, match="close the open"):
        desk.set_mode("live")


def test_real_money_is_locked_unless_unlocked_on_this_pc(tmp_path: Path, monkeypatch):
    from worlds import live

    monkeypatch.delenv(live.LIVE_SWITCH, raising=False)
    st = Store(tmp_path / "w.db")
    desk = BrokerDesk(st, tmp_path, lambda *a: None)
    desk.keys.save("live", KID, SEC)
    with pytest.raises(ValueError, match="locked"):
        desk.set_mode("live")
    st.set("broker_mode", "live")                      # an old saved live mode
    assert BrokerDesk(st, tmp_path, lambda *a: None).mode == "off"
    monkeypatch.setenv(live.LIVE_SWITCH, "1")
    desk.set_mode("live")
    assert desk.mode == "live"

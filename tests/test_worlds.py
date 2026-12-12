"""Worlds service: bot config validation, the store, the replay feed and the Trading Supervisor
(crash isolation, kill switches, stop = flatten, stale-data halt). Synthetic bars only."""

from __future__ import annotations

import asyncio
import csv
from collections.abc import AsyncIterator, Callable
from datetime import timedelta
from pathlib import Path

import pytest

from test_trading import synth
from worlds import bots
from worlds.feed import FeedInfo, ReplayFeed, resample
from worlds.store import Store
from worlds.supervisor import Supervisor
from worlds.trading.models import Bar


def write_csv(path: Path, bars: list[Bar]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ts", "open", "high", "low", "close", "volume"])
        for b in bars:
            w.writerow([b.ts.isoformat(), b.open, b.high, b.low, b.close, b.volume])
    return path


class ScriptedFeed:
    """Replays bars and calls hook(i) before handing out bar i (to flip switches mid-run)."""

    def __init__(self, bars: list[Bar], hook: Callable[[int], None] | None = None) -> None:
        self._bars, self.hook = bars, hook
        self.info = FeedInfo("test", "paper-replay", False, "synthetic")
        self.speed = 0.0

    def symbols(self) -> list[str]:
        return ["QQQ"]

    def step(self, symbol: str) -> timedelta:
        return timedelta(minutes=1)

    async def bars(self, symbol: str) -> AsyncIterator[Bar]:
        for i, b in enumerate(self._bars):
            if self.hook:
                self.hook(i)
            await asyncio.sleep(0)
            yield b


def bot(name: str = "QQQ", kind: str = "ema_crossover", **kw) -> dict:
    d = {
        "name": name,
        "symbol": "QQQ",
        "auto_trade": True,
        "profile": "medium",
        "strategy": {"kind": kind, "trend_filter": False, "chop_filter": False},
    }
    d.update(kw)
    return d


async def finish(sup: Supervisor) -> None:
    for r in sup.runners.values():
        if r.task:
            await asyncio.wait_for(r.task, 60)


# --- bot config ---------------------------------------------------------------------------------
def test_templates_validate_and_default_to_watch_only():
    for t in bots.TEMPLATES.values():
        cfg = bots.from_dict(t)
        assert cfg.auto_trade is False and cfg.profile == "low"
    assert bots.from_dict(bots.TEMPLATES["qqq-og"]).id == "qqq-og"


@pytest.mark.parametrize(
    ("change", "msg"),
    [
        ({"symbol": "qq q"}, "ticker"),
        ({"profile": "yolo"}, "risk profile"),
        ({"timeframe": "1H"}, "timeframe"),
        ({"auto_trade": "yes"}, "true or false"),
        ({"surprise": 1}, "unknown bot settings"),
        ({"strategy": {"kind": "magic"}}, "unknown strategy"),
        ({"strategy": {"stop_atr": 0}}, "between"),
        ({"strategy": {"stop_atr": True}}, "number"),
        ({"strategy": {"params": {"rsi_low": 2}}}, "between"),
        ({"strategy": {"params": {"nope": 1}}}, "unknown strategy parameter"),
        ({"name": ""}, "name"),
    ],
)
def test_bad_bot_configs_are_refused(change, msg):
    d = bot()
    d.update(change)
    with pytest.raises(ValueError, match=msg):
        bots.from_dict(d)


def test_bot_round_trip():
    cfg = bots.from_dict(bot(strategy={"kind": "mean_reversion", "params": {"rsi_low": 25}}))
    assert bots.from_dict(cfg.to_dict()) == cfg


# --- store + feed -------------------------------------------------------------------------------
def test_store_round_trip(tmp_path: Path):
    s = Store(tmp_path / "w.db")
    s.set("x", {"a": 1})
    assert s.get("x") == {"a": 1} and s.get("missing", 5) == 5
    s.save_bot({"id": "b1", "name": "B"})
    assert s.bots() == [{"id": "b1", "name": "B"}]
    i1 = s.add_event({"ts": "2026-06-01T14:00:00+00:00", "bot": "b1", "kind": "info", "text": "hi"})
    s.add_event({"ts": "2026-06-01T14:01:00+00:00", "bot": "b2", "kind": "info", "text": "yo"})
    assert [e["text"] for e in s.events(after=i1)] == ["yo"]
    assert [e["bot"] for e in s.events(bot="b1")] == ["b1"]
    s.close()
    assert Store(tmp_path / "w.db").get("x") == {"a": 1}  # survives a restart


def test_resample_five_minutes():
    bars = synth(1)
    five = resample(bars, 5)
    assert len(five) == 78
    assert five[0].open == bars[0].open and five[0].close == bars[4].close
    assert five[0].high == max(b.high for b in bars[:5]) and five[0].volume == sum(
        b.volume for b in bars[:5]
    )


# --- supervisor ---------------------------------------------------------------------------------
async def test_paper_run_records_every_trade(tmp_path: Path):
    feed = ReplayFeed({"QQQ": write_csv(tmp_path / "qqq.csv", synth(3, seed=11))}, speed=0)
    store = Store(tmp_path / "w.db")
    sup = Supervisor(store, feed)
    sup.create_bot(bot())
    sup.start("qqq")
    await finish(sup)
    eng = sup.runners["qqq"].engine
    assert eng is not None and eng.trades
    rows = store.trades(bot="qqq")
    assert len(rows) == len(eng.trades) and all(r["mode"] == "paper" for r in rows)
    assert all(r["source"].startswith("paper-replay:") for r in rows)
    assert sup.book.cash == pytest.approx(
        sup.start_cash() + sum(t.pnl for t in eng.trades), abs=0.01
    )
    st = sup.state()
    assert st["live_trading"] is False and st["feed"]["mode"] == "paper-replay"
    assert st["bots"][0]["status"] == "stopped" and sup.runners["qqq"].finished
    # a restart rebuilds the account from the recorded trades
    assert Supervisor(store, feed).book.cash == pytest.approx(sup.book.cash, abs=0.01)


async def test_watch_only_never_trades(tmp_path: Path):
    sup = Supervisor(Store(tmp_path / "w.db"), ScriptedFeed(synth(2, seed=11)))
    sup.create_bot(bot(auto_trade=False))
    sup.start("qqq")
    await finish(sup)
    assert sup.runners["qqq"].engine.trades == []  # type: ignore[union-attr]
    assert any("watch only" in e["text"] for e in sup.store.events(bot="qqq", limit=2000))


async def test_one_bot_crashing_does_not_stop_the_others(tmp_path: Path, monkeypatch):
    sup = Supervisor(Store(tmp_path / "w.db"), ScriptedFeed(synth(2, seed=11)))
    sup.create_bot(bot("Good"))
    sup.create_bot(bot("Bad"))
    sup.start("good")
    sup.start("bad")
    await asyncio.sleep(0)
    bad = sup.runners["bad"].engine
    assert bad is not None

    def boom(*a, **k):
        raise RuntimeError("strategy blew up")

    monkeypatch.setattr(bad, "on_bar", boom)
    await finish(sup)
    assert sup.bot_state("bad")["status"] == "error" and "blew up" in sup.bot_state("bad")["error"]
    assert sup.runners["good"].finished == "replay finished" and not sup.runners["good"].error


async def test_global_kill_flattens_and_blocks_new_orders(tmp_path: Path):
    bars = synth(3, seed=11)
    holder: dict = {}
    sup = Supervisor(Store(tmp_path / "w.db"), ScriptedFeed(bars, lambda i: holder["hook"](i)))
    killed_at: dict = {}

    def hook(i: int) -> None:
        eng = sup.runners["qqq"].engine
        if "i" not in killed_at and eng is not None and eng.position is not None:
            sup.kill_all(True)
            killed_at["i"] = i
            killed_at["ts"] = bars[i].ts

    holder["hook"] = hook
    sup.create_bot(bot())
    sup.start("qqq")
    await finish(sup)
    assert "i" in killed_at, "expected the bot to open a position at some point"
    trades = sup.runners["qqq"].engine.trades  # type: ignore[union-attr]
    last = [t for t in trades if t.entry_ts < killed_at["ts"]][-1]
    assert last.exit_reason == "global kill switch" and last.exit_ts == killed_at["ts"]
    assert all(t.entry_ts < killed_at["ts"] for t in trades)  # nothing new after the kill
    assert sup.state()["global_kill"] is True
    assert Supervisor(sup.store).global_kill is True  # stays on after a restart


async def test_stop_closes_position_at_next_open(tmp_path: Path):
    bars = synth(3, seed=11)
    holder: dict = {}
    sup = Supervisor(Store(tmp_path / "w.db"), ScriptedFeed(bars, lambda i: holder["hook"](i)))
    seen: dict = {}

    def hook(i: int) -> None:
        eng = sup.runners["qqq"].engine
        if "i" not in seen and eng is not None and eng.position is not None:
            sup.stop("qqq")
            seen["i"], seen["status"] = i, sup.bot_state("qqq")["status"]

    holder["hook"] = hook
    sup.create_bot(bot())
    sup.start("qqq")
    await finish(sup)
    t = sup.runners["qqq"].engine.trades[-1]  # type: ignore[union-attr]
    assert seen["status"] == "stopping"
    assert t.exit_reason == "bot stopped" and t.exit_ts == bars[seen["i"]].ts
    assert sup.bot_state("qqq")["status"] == "stopped"


async def test_stale_feed_halts_trading_until_resume(tmp_path: Path):
    never = asyncio.Event()

    class Silent(ScriptedFeed):
        async def bars(self, symbol: str) -> AsyncIterator[Bar]:
            await never.wait()
            yield synth(1)[0]

    sup = Supervisor(Store(tmp_path / "w.db"), Silent([]))
    sup.create_bot(bot())
    sup.start("qqq")
    await asyncio.sleep(0)
    sup.runners["qqq"].last_bar_wall -= 60
    sup.check_stale()
    assert "no market data" in sup.state()["halt"]
    assert sup.runners["qqq"].risk.halt_reason
    sup.resume()
    assert sup.state()["halt"] == "" and not sup.runners["qqq"].risk.halt_reason
    await sup.shutdown()


async def test_settings_locked_while_running(tmp_path: Path):
    sup = Supervisor(Store(tmp_path / "w.db"), ScriptedFeed(synth(2)))
    sup.create_bot(bot())
    with pytest.raises(ValueError, match="already exists"):
        sup.create_bot(bot())
    sup.start("qqq")
    with pytest.raises(ValueError, match="stop the bot"):
        sup.update_bot("qqq", {"profile": "high"})
    with pytest.raises(ValueError, match="stop every bot"):
        sup.set_start_cash(5000)
    await sup.shutdown()
    sup.update_bot("qqq", {"profile": "high"})
    assert sup.bot_state("qqq")["profile"]["name"] == "high"


def test_signal_scanner_measures_real_distance_to_the_trigger():
    from worlds.trading.strategies import RULES, Context, StrategyConfig, proximity

    bars = synth(2, seed=5)
    c = Context(bars)
    assert proximity(c, 0, StrategyConfig()) is None  # nothing to measure on the first bar
    for kind in RULES:
        seen = [proximity(c, i, StrategyConfig(kind=kind)) for i in range(60, len(bars), 37)]
        got = [p for p in seen if p is not None]
        assert got, kind
        for p in got:
            assert 0 <= p["charge"] <= 1 and p["away"] >= 0 and p["direction"] in ("long", "short")
    # EMA50 cross: the reading is the real gap between close and EMA50, in ATRs
    i = 200
    p = proximity(c, i, StrategyConfig(kind="ema50_cross"))
    assert p is not None
    assert p["away"] == round(abs(c.closes[i] - c.ema50[i]) / c.atr[i], 2)
    assert p["direction"] == ("short" if c.closes[i] > c.ema50[i] else "long")


async def test_live_feed_hands_out_only_complete_real_bars():
    from datetime import UTC, datetime

    from worlds.feed import LiveYahooFeed

    t0 = int(datetime(2026, 12, 10, 14, 30, tzinfo=UTC).timestamp())  # 09:30 ET
    ts = [t0 + 60 * i for i in range(5)] + [t0 + 6.5 * 3600]  # last one = the 16:00 close print
    q = {"open": [1, 2, None, 4, 5, 6], "high": [2, 3, 4, 5, 6, 7], "low": [0.5, 1, 2, 3, 4, 5],
         "close": [1.5, 2.5, 3.5, 4.5, 5.5, 6.5], "volume": [10, 20, 30, 40, 50, 0]}
    payload = {"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [q]}, "meta": {}}]}}

    async def fetch(sym: str, rng: str) -> dict:
        return payload

    feed = LiveYahooFeed(poll=0, fetch=fetch)
    bars = await feed.warmup("QQQ")
    assert [b.close for b in bars] == [1.5, 2.5, 4.5, 5.5]  # gap skipped, close print dropped
    assert feed.info.realtime and feed.info.mode == "paper-live"
    with pytest.raises(KeyError):
        feed._parse({"chart": {"result": None}}, datetime.now(UTC))

"""Worlds API server: sign-in rules, host check, bot API, replay, trades, performance, backtest."""

from __future__ import annotations

import asyncio
from pathlib import Path

import aiohttp
import pytest

from test_trading import synth
from test_worlds import write_csv
from worlds.server import WorldsServer, load_token
from worlds.store import Store
from worlds.supervisor import Supervisor

TOKEN = "t" * 40


@pytest.fixture
async def srv(tmp_path: Path):
    s = WorldsServer(Supervisor(Store(tmp_path / "w.db")), TOKEN)
    await s.start()
    yield s
    await s.stop()


def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


async def test_token_file_is_made_once(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("WORLDS_TOKEN", raising=False)
    a = load_token(tmp_path)
    assert len(a) >= 24 and load_token(tmp_path) == a
    monkeypatch.setenv("WORLDS_TOKEN", "short")
    with pytest.raises(ValueError):
        load_token(tmp_path)


async def test_sign_in_rules(srv: WorldsServer):
    async with aiohttp.ClientSession() as s:
        r = await s.get(srv.origin + "/api/health")
        assert r.status == 200 and (await r.json())["trading"] == "paper"
        assert (await s.get(srv.origin + "/api/state")).status == 401
        assert (await s.get(srv.origin + "/")).status == 403
        r = await s.get(srv.origin + "/api/state", headers={**auth(), "Host": "evil.example:80"})
        assert r.status == 403  # DNS-rebinding page
        assert (
            await s.get(srv.origin + "/api/state", headers={"Authorization": "Bearer nope"})
        ).status == 401
        assert (await s.get(srv.origin + "/api/state", headers=auth())).status == 200
        assert (await s.get(srv.origin + "/open?key=wrong")).status == 403

    jar = aiohttp.CookieJar(unsafe=True)
    async with aiohttp.ClientSession(cookie_jar=jar) as s:
        r = await s.get(srv.launch_url)
        assert r.status == 200 and str(r.url).endswith("/")  # redirected, key gone from the URL
        assert (await s.get(srv.origin + "/api/state")).status == 200
        # cookie + change without the X-Worlds header: refused (cross-site form posts)
        assert (await s.post(srv.origin + "/api/kill", json={"on": True})).status == 403
        r = await s.post(srv.origin + "/api/kill", json={"on": False}, headers={"X-Worlds": "1"})
        assert r.status == 200


async def test_bot_api_replay_trades_and_performance(srv: WorldsServer, tmp_path: Path):
    csv_path = write_csv(tmp_path / "qqq.csv", synth(3, seed=11))
    body = {
        "name": "QQQ",
        "symbol": "QQQ",
        "auto_trade": True,
        "profile": "medium",
        "strategy": {"kind": "ema_crossover", "trend_filter": False, "chop_filter": False},
    }
    async with aiohttp.ClientSession(headers=auth()) as s:
        o = srv.origin
        r = await s.post(o + "/api/bots", json={**body, "symbol": "bad symbol"})
        assert r.status == 400 and "ticker" in (await r.json())["error"]
        r = await s.post(o + "/api/bots", json=body)
        assert r.status == 201 and (await r.json())["status"] == "stopped"
        r = await s.post(o + "/api/bots/qqq/start")
        assert r.status == 400 and "feed" in (await r.json())["error"]
        r = await s.post(o + "/api/feed", json={"files": {"QQQ": str(tmp_path / "nope.csv")}})
        assert r.status == 400
        r = await s.post(o + "/api/feed", json={"files": {"QQQ": str(csv_path)}, "speed": 0})
        assert r.status == 200 and (await r.json())["feed"]["mode"] == "paper-replay"
        r = await s.post(o + "/api/speed", json={"speed": 300})
        assert r.status == 200 and (await r.json())["feed"]["speed"] == 300
        assert (await s.post(o + "/api/speed", json={"speed": 0})).status == 400
        assert (await s.post(o + "/api/speed", json={"speed": True})).status == 400
        await s.post(o + "/api/speed", json={"speed": 100_000})
        assert (await s.post(o + "/api/bots/qqq/start")).status == 200
        task = srv.sup.runners["qqq"].task
        assert task is not None
        await asyncio.wait_for(task, 60)
        trades = await (await s.get(o + "/api/trades?bot=qqq")).json()
        assert trades and all(t["mode"] == "paper" for t in trades)
        csv_text = await (await s.get(o + "/api/trades?format=csv")).text()
        assert csv_text.splitlines()[0].startswith("id,bot,symbol")
        assert len(csv_text.splitlines()) == len(trades) + 1
        perf = await (await s.get(o + "/api/performance?period=all")).json()
        assert perf["metrics"]["trades"] == len(trades)
        assert perf["metrics"]["net_pnl"] == pytest.approx(sum(t["pnl"] for t in trades), abs=0.05)
        assert (await s.get(o + "/api/performance?period=year")).status == 400
        bot_state = next(b for b in (await (await s.get(o + "/api/state")).json())["bots"])
        sc = bot_state["scanner"]
        assert sc is None or (0 <= sc["charge"] <= 1 and sc["direction"] in ("long", "short"))
        chart = await (await s.get(o + "/api/bots/qqq/chart?limit=120")).json()
        assert len(chart["bars"]) == 120 and len(chart["ema50"]) == 120
        assert (await s.post(o + "/api/bots/qqq/explode")).status == 400
        assert (await s.post(o + "/api/bots/ghost/start")).status == 404
        st = await (await s.post(o + "/api/kill", json={"on": True})).json()
        assert st["global_kill"] is True and st["live_trading"] is False
        r = await s.request("DELETE", o + "/api/bots/qqq")
        assert r.status == 200


async def test_backtest_endpoint(srv: WorldsServer, tmp_path: Path):
    csv_path = write_csv(tmp_path / "qqq.csv", synth(3, seed=11))
    bot = {
        "name": "BT",
        "symbol": "QQQ",
        "profile": "medium",
        "strategy": {"kind": "ema_crossover", "trend_filter": False, "chop_filter": False},
    }
    async with aiohttp.ClientSession(headers=auth()) as s:
        r = await s.post(srv.origin + "/api/backtest", json={"csv": str(csv_path), "bot": bot})
        assert r.status == 200
        res = await r.json()
        assert res["mode"] == "backtest" and res["metrics"]["trades"] == len(res["trades"])
        assert res["bars"] == 390 * 3 and res["notes"]
        r = await s.post(
            srv.origin + "/api/backtest", json={"csv": "C:/Windows/win.ini", "bot": bot}
        )
        assert r.status == 400


async def test_static_files_stay_in_their_folder(srv: WorldsServer):
    async with aiohttp.ClientSession(headers=auth()) as s:
        assert (await s.get(srv.origin + "/static/..%2Fserver.py")).status == 404
        assert (await s.get(srv.origin + "/static/nope.js")).status == 404
        r = await s.get(srv.origin + "/static/vendor/three/three.module.min.js")
        assert r.status == 200 and r.headers["Content-Type"].startswith("text/javascript")
        r = await s.get(srv.origin + "/static/vendor/three/addons/controls/OrbitControls.js")
        assert r.status == 200
        assert (await s.get(srv.origin + "/static/vendor/..%2F..%2Fserver.py")).status == 404


async def test_paper_test_replays_recent_days_and_broker_api(tmp_path: Path, monkeypatch):
    from worlds.feed import LiveYahooFeed
    from worlds.live import BrokerDesk

    bars = synth(5)

    async def fake_warmup(self, symbol):
        return bars

    monkeypatch.setattr(LiveYahooFeed, "warmup", fake_warmup)
    sup = Supervisor(Store(tmp_path / "w.db"))
    sup.attach_desk(BrokerDesk(sup.store, tmp_path, sup.note))
    s = WorldsServer(sup, TOKEN)
    await s.start()
    try:
        async with aiohttp.ClientSession(headers=auth()) as c:
            o = s.origin
            assert (await c.post(o + "/api/papertest", json={"kind": "nope"})).status == 400
            r = await c.post(o + "/api/papertest", json={"kind": "recent", "speed": 100000})
            st = await r.json()
            assert r.status == 200 and st["feed"]["mode"] == "paper-replay"
            from worlds.botlab import TEAM

            assert set(st["started"]) == set(TEAM)  # the whole team, on QQQ and SPY
            assert all(
                b["config"]["auto_trade"] and not b["config"]["broker_orders"] for b in st["bots"]
            )
            assert (
                await c.post(o + "/api/papertest", json={"kind": "recent"})
            ).status == 400  # bots running
            b = await (await c.get(o + "/api/broker")).json()
            assert b["mode"] == "off" and not b["armed"] and b["keys"]["live"] is None
            assert st["live_trading"] is False
            # live can't be picked without keys, can't be armed when not live, keys are validated
            assert (await c.post(o + "/api/broker/mode", json={"mode": "live"})).status == 400
            assert (
                await c.post(
                    o + "/api/broker/arm",
                    json={
                        "phrase": "REAL MONEY",
                        "max_order": 1,
                        "max_capital": 1,
                        "max_daily_loss": 1,
                    },
                )
            ).status == 400
            assert (
                await c.post(
                    o + "/api/broker/keys", json={"mode": "live", "key_id": "x", "secret": "y"}
                )
            ).status == 400
            assert (await c.post(o + "/api/broker/close-all", json={})).status == 400
    finally:
        await s.stop()


async def test_exam_and_starter_pack(srv: WorldsServer):
    """The exam runs every team bot on downloaded history; the starter pack adds only the passed
    ones, trading on paper. With no data at all nothing is invented."""
    async def history(sym: str, days: int = 29):
        return synth(7, seed=len(sym), drift=0.0003)

    srv.history = history
    async with aiohttp.ClientSession(headers=auth()) as s:
        r = await s.post(srv.origin + "/api/lab/starter", json={})
        assert r.status == 400                                   # no exam yet
        assert (await s.post(srv.origin + "/api/lab/exam", json={})).status == 200
        for _ in range(3000):                                    # up to 5 minutes on a slow PC
            j = await (await s.get(srv.origin + "/api/lab/exam")).json()
            if not j["running"]:
                break
            await asyncio.sleep(0.1)
        assert j["results"] and all("verdict" in x for x in j["results"])
        passed = {x["bot"] for x in j["results"] if x.get("passed")}
        r = await (await s.post(srv.origin + "/api/lab/starter", json={})).json()
        assert set(r["added"]) == passed
        for key in passed:
            assert srv.sup.runners[key].cfg.auto_trade


async def test_research_apply_only_takes_a_change_that_passed(srv: WorldsServer):
    from worlds.botlab import TEAM
    t = TEAM["qqq"]
    srv.sup.create_bot({**t, "id": "qqq", "auto_trade": False})
    srv.sup.create_bot({**TEAM["spy-rsi2"], "id": "spy-rsi2", "auto_trade": False})
    srv.sup.store.set("research", {"at": 1.0, "rows": [], "recommend": {
        "qqq": {"action": "use", "name": t["name"], "timeframe": "5Min", "variant": "can short",
                "change": {"allow_short": True}, "settings": {"stop_atr": 3.0},
                "exam_net": 5.24},
        "spy-rsi2": {"action": "bench", "name": "SPY RSI2", "exam_net": -8.0, "why": "x"}}})
    async with aiohttp.ClientSession(headers=auth()) as s:
        j = await (await s.get(srv.origin + "/api/lab/research")).json()
        assert j["recommend"]["qqq"]["action"] == "use" and not j["running"]
        r = await s.post(srv.origin + "/api/lab/research/apply", json={"bot": "spy-rsi2"})
        assert r.status == 400 and "passed" in (await r.json())["error"]
        r = await s.post(srv.origin + "/api/lab/research/apply", json={"bot": "nope"})
        assert r.status == 400
        r = await s.post(srv.origin + "/api/lab/research/apply", json={"bot": "qqq"})
        assert r.status == 200
    cfg = srv.sup.runners["qqq"].cfg
    assert cfg.timeframe == "5Min" and cfg.strategy.allow_short and cfg.strategy.stop_atr == 3.0
    assert not cfg.broker_orders                        # still paper

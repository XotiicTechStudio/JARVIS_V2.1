"""The Worlds API + dashboard server. Runs only on this PC (127.0.0.1).

Auth: one secret token, from $WORLDS_TOKEN or the file `api_token` in the Worlds data folder
(made on first run). It is never written to logs. The browser signs in once through
/open?key=<token> (sets an httponly SameSite=Strict cookie, then the URL drops the key); programs
like JARVIS send `Authorization: Bearer <token>`. Cookie-signed requests that change things must
also send the header `X-Worlds: 1` (blocks cross-site form posts). The Host header must be ours
(blocks DNS-rebinding pages).
"""

from __future__ import annotations

import asyncio
import contextlib
import csv
import dataclasses
import hmac
import io
import json
import os
import re
import secrets
import sys
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from aiohttp import web

from worlds import bots as botcfg
from worlds import research
from worlds.agents.factory import Factory, row_info
from worlds.agents.models import TEMPLATES, ConfigError
from worlds.agents.store import AgentStore
from worlds.agents.world import AgentWorld
from worlds.botlab import TEAM, BotLab, prove
from worlds.custom import CustomBots
from worlds.feed import LiveYahooFeed, ReplayFeed
from worlds.live import AlpacaError
from worlds.store import data_dir
from worlds.supervisor import Supervisor
from worlds.trading import indicators as ind
from worlds.trading.backtest import run as run_backtest
from worlds.trading.clock import session_date
from worlds.trading.metrics import summarize
from worlds.trading.models import Trade, load_csv
from worlds.trading.risk import PROFILES
from worlds.trading.strategies import RULES, StrategyConfig

COOKIE = "worlds_session"
STATIC = Path(__file__).parent / "web"
STATIC_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".glb": "model/gltf-binary",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
}
Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


def load_token(folder: Path | None = None) -> str:
    env = os.environ.get("WORLDS_TOKEN", "").strip()
    if env:
        if len(env) < 24:
            raise ValueError("WORLDS_TOKEN must be at least 24 characters")
        return env
    folder = folder or data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "api_token"
    if path.is_file():
        tok = path.read_text(encoding="utf-8").strip()
        if len(tok) >= 24:
            return tok
    tok = secrets.token_urlsafe(32)
    path.write_text(tok, encoding="utf-8")
    with contextlib.suppress(OSError):
        path.chmod(0o600)
    return tok


class BadRequest(Exception):
    pass


def _json_error(status: int, msg: str) -> web.Response:
    return web.json_response({"error": msg}, status=status)


def _trade_from_row(r: dict[str, Any]) -> Trade:
    return Trade(
        r["bot"],
        r["symbol"],
        r["direction"],
        r["qty"],
        r["entry_price"],
        datetime.fromisoformat(r["entry_ts"]),
        r["exit_price"],
        datetime.fromisoformat(r["exit_ts"]),
        r["fees"],
        r["exit_reason"],
        r["entry_reason"],
        r["mode"],
    )


def jarvis_projects_dir() -> Path:
    """Where JARVIS keeps planned projects (same rule as JARVIS's own settings)."""
    env = os.environ.get("JARVIS_FILES")
    if env:
        return Path(env) / "Projects"
    if sys.platform == "win32" and Path("D:/").exists():
        return Path("D:/JARVIS Files/Projects")
    return Path.home() / "Documents" / "JARVIS Files" / "Projects"


class WorldsServer:
    def __init__(
        self,
        sup: Supervisor,
        token: str,
        host: str = "127.0.0.1",
        port: int = 0,
        agents: AgentWorld | None = None,
        custom: CustomBots | None = None,
        lab: BotLab | None = None,
    ) -> None:
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("the Worlds server only runs on this PC (127.0.0.1)")
        self.sup, self.token, self.host, self.port = sup, token, host, port
        self.agents = agents or AgentWorld(
            AgentStore(sup.store.db), sup.store.path.parent / "agents", sup.store.get, sup.store.set
        )
        self.factory = Factory(sup.store.db, self.agents, jarvis_projects_dir(),
                               lambda kind, data: self.agents._publish("factory", kind, data))
        self._runner: web.AppRunner | None = None
        self.custom = custom or CustomBots(sup.store.path.parent)
        self.lab = lab or BotLab()
        self._exam: asyncio.Task[None] | None = None
        self._research: asyncio.Task[None] | None = None
        self.history = LiveYahooFeed().history   # real 1-minute bars, ~29 days (tests swap it)

    @property
    def origin(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def launch_url(self) -> str:
        return f"{self.origin}/open?key={self.token}"

    # --- security ---------------------------------------------------------------------------
    def _own_host(self, request: web.Request) -> bool:
        return request.host in (
            f"{self.host}:{self.port}",
            f"127.0.0.1:{self.port}",
            f"localhost:{self.port}",
        )

    def _auth(self, request: web.Request) -> str:
        """'bearer', 'cookie' or '' (not signed in)."""
        h = request.headers.get("Authorization", "")
        if h.startswith("Bearer ") and hmac.compare_digest(h[7:].strip(), self.token):
            return "bearer"
        c = request.cookies.get(COOKIE, "")
        if c and hmac.compare_digest(c, self.token):
            return "cookie"
        return ""

    @web.middleware
    async def guard(self, request: web.Request, handler: Handler) -> web.StreamResponse:
        if not self._own_host(request):
            return _json_error(403, "wrong host")
        path = request.path
        if path in ("/open", "/api/health"):
            return await handler(request)
        how = self._auth(request)
        if not how:
            if path.startswith("/api/"):
                return _json_error(401, "sign in: open the link `python -m worlds` printed")
            return web.Response(
                text="Open the Worlds from the link `python -m worlds` printed.", status=403
            )
        if (
            request.method not in ("GET", "HEAD")
            and how == "cookie"
            and request.headers.get("X-Worlds") != "1"
        ):
            return _json_error(403, "missing X-Worlds header")
        try:
            return await handler(request)
        except BadRequest as e:
            return _json_error(400, str(e))
        except ValueError as e:
            return _json_error(400, str(e))
        except KeyError as e:
            return _json_error(404, str(e).strip("'\""))

    async def _body(self, request: web.Request) -> dict[str, Any]:
        if request.content_length and request.content_length > 256_000:
            raise BadRequest("request too large")
        try:
            data = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise BadRequest("send JSON") from None
        if not isinstance(data, dict):
            raise BadRequest("send a JSON object")
        return data

    # --- pages ------------------------------------------------------------------------------
    async def open_page(self, request: web.Request) -> web.StreamResponse:
        if not hmac.compare_digest(request.query.get("key", ""), self.token):
            raise web.HTTPForbidden(
                text="That link is wrong or old. Use the one `python -m worlds` printed."
            )
        to = "/agents" if request.query.get("to") == "agents" else "/"   # only our own pages
        agent = request.query.get("agent", "")
        if to == "/agents" and re.fullmatch(r"[a-z0-9]{4,32}", agent):
            to += f"?agent={agent}"   # JARVIS's preview: fly to that agent's robot
        resp = web.HTTPFound(to)
        resp.set_cookie(COOKIE, self.token, httponly=True, samesite="Strict", path="/")
        raise resp

    async def agents_page(self, request: web.Request) -> web.StreamResponse:
        """Agent HQ: the builders' warehouse (project factory), apart from the trading city."""
        return web.FileResponse(STATIC / "agents.html", headers={"Cache-Control": "no-store"})

    async def index(self, request: web.Request) -> web.StreamResponse:
        return web.FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})

    async def static(self, request: web.Request) -> web.StreamResponse:
        name = request.match_info["name"]
        root = STATIC.resolve()
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise web.HTTPNotFound()
        headers = {"Cache-Control": "no-store"}
        kind = STATIC_TYPES.get(path.suffix.lower())
        if kind:  # Windows can map .js to text/plain, which browsers refuse for modules
            headers["Content-Type"] = kind
        return web.FileResponse(path, headers=headers)

    # --- read -------------------------------------------------------------------------------
    async def health(self, request: web.Request) -> web.Response:
        return web.json_response({"ok": True, "service": "worlds", "trading": "paper"})

    async def state(self, request: web.Request) -> web.Response:
        return web.json_response(self.sup.state())

    async def profiles(self, request: web.Request) -> web.Response:
        return web.json_response({k: p.describe() for k, p in PROFILES.items()})

    async def strategies(self, request: web.Request) -> web.Response:
        return web.json_response(
            {
                "rules": {k: v[1] for k, v in RULES.items()},
                "templates": botcfg.TEMPLATES,
                "ranges": {
                    **botcfg.RANGES,
                    **{f"params.{k}": v for k, v in botcfg.PARAM_RANGES.items()},
                },
            }
        )

    def _since(self, period: str) -> str | None:
        now = datetime.now(UTC)
        if period == "today":
            return self.sup.book.day.isoformat() if self.sup.book.day else now.date().isoformat()
        days = {"week": 7, "month": 30}.get(period)
        if days:
            return (now - timedelta(days=days)).isoformat()
        if period in ("all", ""):
            return None
        raise BadRequest("period must be today, week, month or all")

    async def trades(self, request: web.Request) -> web.StreamResponse:
        q = request.query
        rows = self.sup.store.trades(
            bot=q.get("bot") or None,
            since=self._since(q.get("period", "all")),
            limit=int(q.get("limit", "1000")) if q.get("limit", "").isdigit() else 1000,
        )
        if q.get("format") == "csv":
            buf = io.StringIO()
            if rows:
                w = csv.DictWriter(buf, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
            return web.Response(
                text=buf.getvalue(),
                content_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="trades.csv"'},
            )
        return web.json_response(rows)

    async def performance(self, request: web.Request) -> web.Response:
        q = request.query
        rows = self.sup.store.trades(
            bot=q.get("bot") or None, since=self._since(q.get("period", "all")), limit=10_000
        )
        trades = [_trade_from_row(r) for r in reversed(rows)]  # oldest first
        start = self.sup.start_cash()
        eq = start
        curve: list[tuple[datetime, float]] = []
        daily: dict[str, float] = {}
        for t in trades:
            eq += t.pnl
            curve.append((t.exit_ts, round(eq, 2)))
            d = session_date(t.exit_ts).isoformat()  # the trading day in New York
            daily[d] = round(daily.get(d, 0.0) + t.pnl, 2)
        m = summarize(trades, curve)
        by_bot: dict[str, float] = {}
        for t in trades:
            by_bot[t.bot] = round(by_bot.get(t.bot, 0.0) + t.pnl, 2)
        return web.json_response(
            {
                "metrics": m,
                "daily": daily,
                "by_bot": by_bot,
                "curve": [[t.isoformat(), v] for t, v in curve[-2000:]],
                "unrealized": round(self.sup.book.unrealized(), 2),
                "note": "Paper trading. Realized P/L only counts closed trades.",
            }
        )

    async def events(self, request: web.Request) -> web.Response:
        q = request.query
        after = int(q["after"]) if q.get("after", "").isdigit() else 0
        return web.json_response(
            self.sup.store.events(bot=q.get("bot") or None, after=after, limit=300)
        )

    async def stream(self, request: web.Request) -> web.StreamResponse:
        resp = web.StreamResponse(
            headers={"Content-Type": "text/event-stream", "Cache-Control": "no-store"}
        )
        await resp.prepare(request)
        q = self.sup.subscribe()
        try:
            while True:
                try:
                    e = await asyncio.wait_for(q.get(), 15)
                    await resp.write(f"data: {json.dumps(e)}\n\n".encode())
                except TimeoutError:
                    await resp.write(b": ping\n\n")
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            self.sup.unsubscribe(q)
        return resp

    async def chart(self, request: web.Request) -> web.Response:
        r = self.sup.runners.get(request.match_info["bot"])
        if r is None:
            raise KeyError("no such bot")
        lim = request.query.get("limit", "240")
        n = max(10, min(int(lim), 600)) if lim.isdigit() else 240
        return web.json_response(
            _chart_payload(list(r.history), self.sup.store.trades(bot=r.cfg.id, limit=200), n)
        )

    # --- write ------------------------------------------------------------------------------
    async def create_bot(self, request: web.Request) -> web.Response:
        return web.json_response(self.sup.create_bot(await self._body(request)), status=201)

    async def update_bot(self, request: web.Request) -> web.Response:
        return web.json_response(
            self.sup.update_bot(request.match_info["bot"], await self._body(request))
        )

    async def delete_bot(self, request: web.Request) -> web.Response:
        self.sup.delete_bot(request.match_info["bot"])
        return web.json_response({"deleted": True})

    async def control(self, request: web.Request) -> web.Response:
        bot, action = request.match_info["bot"], request.match_info["action"]
        s = self.sup
        acts: dict[str, Callable[[], dict[str, Any]]] = {
            "start": lambda: s.start(bot),
            "stop": lambda: s.stop(bot),
            "pause": lambda: s.pause(bot, True),
            "resume": lambda: s.pause(bot, False),
            "kill": lambda: s.kill_bot(bot, True),
            "unkill": lambda: s.kill_bot(bot, False),
        }
        if action not in acts:
            raise BadRequest("unknown action")
        return web.json_response(acts[action]())

    async def kill(self, request: web.Request) -> web.Response:
        on = (await self._body(request)).get("on")
        if not isinstance(on, bool):
            raise BadRequest("'on' must be true or false")
        self.sup.kill_all(on)
        return web.json_response(self.sup.state())

    async def resume(self, request: web.Request) -> web.Response:
        self.sup.resume()
        return web.json_response(self.sup.state())

    async def account(self, request: web.Request) -> web.Response:
        amount = (await self._body(request)).get("start_cash")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)):
            raise BadRequest("start_cash must be a number")
        self.sup.set_start_cash(float(amount))
        return web.json_response(self.sup.state())

    # --- real broker (Alpaca paper / live) ---------------------------------------------------
    def _desk(self) -> Any:
        if self.sup.desk is None:
            raise BadRequest("broker orders aren't set up in this server")
        return self.sup.desk

    async def broker_status(self, request: web.Request) -> web.Response:
        return web.json_response(self._desk().status())

    async def broker_account(self, request: web.Request) -> web.Response:
        mode = request.query.get("mode", "")
        if mode not in ("alpaca-paper", "live"):
            raise BadRequest("mode must be alpaca-paper or live")
        try:
            return web.json_response(await self._desk().account_view(mode))
        except AlpacaError as e:
            raise BadRequest(f"Alpaca: {e}") from e

    async def broker_keys(self, request: web.Request) -> web.Response:
        d = await self._body(request)
        mode, kid, sec = d.get("mode"), d.get("key_id"), d.get("secret")
        if not isinstance(kid, str) or not isinstance(sec, str) or not isinstance(mode, str):
            raise BadRequest("send mode, key_id and secret")
        desk = self._desk()
        desk.keys.save(mode, kid, sec)
        self.sup.note("*", "broker", f"{mode} keys saved")  # never the keys themselves
        try:
            acct = await desk.account_view(mode)
            check = {"ok": True, "status": acct["status"], "cash": acct["cash"]}
        except AlpacaError as e:
            check = {"ok": False, "error": str(e)}
        return web.json_response({**desk.status(), "check": check})

    async def broker_forget(self, request: web.Request) -> web.Response:
        mode = (await self._body(request)).get("mode")
        desk = self._desk()
        if mode == desk.mode and mode != "off":
            raise BadRequest("switch the mode off before removing its keys")
        desk.keys.forget(str(mode))
        return web.json_response(desk.status())

    async def broker_mode(self, request: web.Request) -> web.Response:
        self._desk().set_mode((await self._body(request)).get("mode"))
        return web.json_response(self.sup.state())

    async def broker_arm(self, request: web.Request) -> web.Response:
        d = await self._body(request)
        try:
            await self._desk().arm(
                d.get("phrase"), d.get("max_order"), d.get("max_capital"), d.get("max_daily_loss")
            )
        except AlpacaError as e:
            raise BadRequest(f"Alpaca: {e}") from e
        return web.json_response(self.sup.state())

    async def broker_disarm(self, request: web.Request) -> web.Response:
        self._desk().disarm("turned off by you")
        return web.json_response(self.sup.state())

    async def broker_close_all(self, request: web.Request) -> web.Response:
        if (await self._body(request)).get("confirm") is not True:
            raise BadRequest("send confirm: true")
        await self._desk().close_all()
        return web.json_response(self.sup.state())

    async def broker_trades(self, request: web.Request) -> web.Response:
        mode = request.query.get("mode") or None
        return web.json_response(self.sup.store.broker_trades(mode=mode, limit=500))

    async def papertest(self, request: web.Request) -> web.Response:
        """One click: the QQQ, QQQ OG and QQQ TREND bots trade simulated money, either on today's
        live market ("live") or on a fast replay of the last 5 real trading days ("recent", for
        when the market is closed). Never sends broker orders."""
        d = await self._body(request)
        kind, speed = d.get("kind"), d.get("speed", 300)
        if kind not in ("live", "recent"):
            raise BadRequest("kind must be live or recent")
        if (
            isinstance(speed, bool)
            or not isinstance(speed, (int, float))
            or not 1 <= speed <= 100_000
        ):
            raise BadRequest("speed must be 1-100000")
        if any(r.running for r in self.sup.runners.values()):
            raise BadRequest("stop every bot before starting a paper test")
        team = TEAM if d.get("team", True) else botcfg.TEMPLATES
        if kind == "live":
            self.sup.feed = LiveYahooFeed()
        else:
            got = await self._recent(sorted({t["symbol"] for t in team.values()}))
            days = len({b.ts.date() for b in next(iter(got.values()))})
            n = sum(len(v) for v in got.values())
            self.sup.feed = ReplayFeed.from_bars(
                got, float(speed), f"{', '.join(got)}, {days} real trading days, {n} bars"
            )
            team = {k: t for k, t in team.items() if t["symbol"] in got}
        started = []
        for key, tpl in team.items():
            cfg = {**tpl, "id": key, "auto_trade": True, "broker_orders": False}
            if key in self.sup.runners:
                self.sup.update_bot(key, {"auto_trade": True, "broker_orders": False})
            else:
                self.sup.create_bot({**cfg, "profile": "low"})
            self.sup.start(key)
            started.append(key)
        what = (
            "live market (delayed)" if kind == "live" else f"last real trading days at {speed:g}x"
        )
        self.sup.note(
            "*", "info", f"PAPER TEST started on the {what}: {', '.join(started)} (simulated money)"
        )
        return web.json_response({**self.sup.state(), "started": started})

    # --- Bot Lab: the team, your own bots, the AI bot writer ----------------------------------
    async def _recent(self, symbols: list[str]) -> dict[str, list[Any]]:
        out = {}
        for sym in symbols:
            bars = await LiveYahooFeed().warmup(sym)
            if len(bars) >= 100:
                out[sym] = bars
        if not out:
            raise BadRequest("couldn't get recent market data (check the internet connection)")
        return out

    async def lab_info(self, request: web.Request) -> web.Response:
        return web.json_response(
            {**self.custom.describe(), "team": TEAM, "existing": sorted(self.sup.runners)}
        )

    async def lab_write(self, request: web.Request) -> web.Response:
        try:
            return web.json_response(
                await self.lab.write(str((await self._body(request)).get("description", "")))
            )
        except ValueError as e:
            raise BadRequest(str(e)) from e

    async def lab_test(self, request: web.Request) -> web.Response:
        d = await self._body(request)
        code, sym = d.get("code"), str(d.get("symbol", "QQQ")).upper()
        if not isinstance(code, str) or not botcfg.SYMBOL.fullmatch(sym):
            raise BadRequest("send code and a symbol")
        bars = (await self._recent([sym]))[sym]
        try:
            res = await self.lab.test_code(code, bars, sym)
        except ValueError as e:
            raise BadRequest(str(e)) from e
        return web.json_response({**res, "bars": len(bars), "symbol": sym})

    async def lab_save(self, request: web.Request) -> web.Response:
        d = await self._body(request)
        name, code = d.get("name"), d.get("code")
        if not isinstance(name, str) or not isinstance(code, str):
            raise BadRequest("send name and code")
        bot = self.custom.save(name, code)
        self.sup.note("*", "info", f"custom bot saved: {bot.title} (strategy custom:{bot.name})")
        return web.json_response(self.custom.describe())

    async def lab_reload(self, request: web.Request) -> web.Response:
        self.custom.load()
        return web.json_response(self.custom.describe())

    async def lab_code(self, request: web.Request) -> web.Response:
        return web.json_response({"code": self.custom.code(request.match_info["name"])})

    async def lab_team(self, request: web.Request) -> web.Response:
        """Add every team bot that isn't there yet, watch-only (automatic trading off)."""
        added = []
        for key, t in TEAM.items():
            if key not in self.sup.runners:
                self.sup.create_bot({**t, "id": key, "auto_trade": False, "profile": "low"})
                added.append(key)
        return web.json_response({"added": added, **self.sup.state()})

    async def lab_tryout(self, request: web.Request) -> web.Response:
        syms = sorted({t["symbol"] for t in TEAM.values()})
        bars = await self._recent(syms)
        rows = await self.lab.tryout(bars, list(self.custom.bots))
        days = len({b.ts.date() for b in next(iter(bars.values()))})
        return web.json_response({"rows": rows, "days": days})

    # --- the exam (the video's 4 steps) and the starter pack -----------------------------------
    async def lab_exam(self, request: web.Request) -> web.Response:
        return web.json_response({**(self.sup.store.get("exam") or {"results": []}),
                                  "running": self._exam is not None and not self._exam.done()})

    async def lab_exam_start(self, request: web.Request) -> web.Response:
        if self._exam is not None and not self._exam.done():
            raise BadRequest("the exam is already running")

        async def work() -> None:
            syms = sorted({t["symbol"] for t in TEAM.values()})
            bars: dict[str, list[Any]] = {}
            for sym in syms:
                try:
                    got = await self.history(sym, 29)
                except Exception:  # noqa: BLE001 - no data for one symbol skips its bots
                    got = []
                if len(got) >= 500:
                    bars[sym] = got
            if not bars:
                self.sup.note("*", "error", "exam: couldn't download market history")
                return

            def run_all() -> list[dict[str, Any]]:
                out = []
                for key, t in TEAM.items():
                    if t["symbol"] not in bars:
                        continue
                    try:
                        r = prove(bars[t["symbol"]], botcfg.strategy_from_dict(t["strategy"]),
                                  t["symbol"], key)
                    except Exception as e:  # noqa: BLE001
                        r = {"bot": key, "symbol": t["symbol"], "passed": False,
                             "verdict": f"couldn't test: {str(e)[:150]}"}
                    out.append({**r, "name": t["name"]})
                return out

            results = await asyncio.to_thread(run_all)
            self.sup.store.set("exam", {"at": time.time(), "results": results})
            n = sum(1 for r in results if r.get("passed"))
            self.sup.note("*", "info", f"exam finished: {n} of {len(results)} bots passed")

        self._exam = asyncio.ensure_future(work())
        return web.json_response({"running": True})

    # --- research: every bot x bar length x change through the exam; apply only what passed ----
    async def lab_research(self, request: web.Request) -> web.Response:
        return web.json_response({**(self.sup.store.get("research") or {"rows": [],
                                                                        "recommend": {}}),
                                  "running": self._research is not None
                                  and not self._research.done()})

    async def lab_research_start(self, request: web.Request) -> web.Response:
        if self._research is not None and not self._research.done():
            raise BadRequest("the research is already running")

        async def work() -> None:
            bars: dict[str, list[Any]] = {}
            for sym in sorted({t["symbol"] for t in TEAM.values()}):
                try:
                    got = await self.history(sym, 29)
                except Exception:  # noqa: BLE001 - no data for one symbol skips its bots
                    got = []
                if len(got) >= 500:
                    bars[sym] = got
            if not bars:
                self.sup.note("*", "error", "research: couldn't download market history")
                return
            rows = await asyncio.to_thread(research.study, bars, None, (1, 5),
                                           lambda _m: None, research.VARIANTS)
            recs = research.recommend(rows)
            self.sup.store.set("research", {"at": time.time(), "rows": rows, "recommend": recs})
            n = sum(1 for v in recs.values() if v["action"] == "use")
            self.sup.note("*", "info", f"research finished: {n} of {len(recs)} bots have a "
                                       "change that passed the exam")

        self._research = asyncio.ensure_future(work())
        return web.json_response({"running": True})

    async def lab_research_apply(self, request: web.Request) -> web.Response:
        """Put a change that PASSED the exam on one of your bots (paper). A bot with no passing
        change is refused: nothing is applied on the training days' results."""
        b = await self._body(request)
        bot_id = str(b.get("bot") or "")
        recs = (self.sup.store.get("research") or {}).get("recommend") or {}
        r = self.sup.runners.get(bot_id)
        if r is None:
            raise BadRequest("no such bot")
        key = bot_id if bot_id in recs else next(
            (k for k, v in recs.items() if v.get("name") == r.cfg.name), "")
        rec = recs.get(key)
        if not rec or rec.get("action") != "use":
            raise BadRequest("no change for this bot passed the exam; nothing to apply")
        known = {f.name for f in dataclasses.fields(StrategyConfig)}
        strat = dict(r.cfg.to_dict()["strategy"])
        tuned = {**(rec.get("change") or {}), **(rec.get("settings") or {})}
        strat.update({k: v for k, v in tuned.items() if k in known})
        extra = {k: v for k, v in tuned.items() if k not in known}
        if extra:
            strat["params"] = {**strat.get("params", {}), **extra}
        note = (f"Research: {rec.get('variant', 'as is')} on {rec['timeframe']} bars passed the "
                f"exam ({rec['exam_net']:+.2f} on unseen days).")
        state = self.sup.update_bot(bot_id, {"strategy": strat, "timeframe": rec["timeframe"],
                                             "notes": note[:300]})
        return web.json_response(state)

    async def lab_starter(self, request: web.Request) -> web.Response:
        """Add the bots that passed the latest exam, trading on paper by themselves. Real money
        stays behind its own lock and arming on this PC."""
        exam = self.sup.store.get("exam") or {}
        passed = [r for r in exam.get("results", []) if r.get("passed")]
        if not exam:
            raise BadRequest("run the exam first")
        added = []
        for r in passed:
            key = r["bot"]
            if key in self.sup.runners or key not in TEAM:
                continue
            t = TEAM[key]
            known = {f.name for f in dataclasses.fields(StrategyConfig)}
            tuned = r.get("settings") or {}
            strat = {**t["strategy"], **{k: v for k, v in tuned.items() if k in known}}
            extra = {k: v for k, v in tuned.items() if k not in known}
            if extra:
                strat["params"] = {**strat.get("params", {}), **extra}
            self.sup.create_bot({**t, "strategy": strat, "id": key, "auto_trade": True,
                                 "profile": "low",
                                 "notes": f"Starter pack: passed the exam ({r['exam_days'][0]} to "
                                          f"{r['exam_days'][1]}). {t.get('notes', '')}"[:300]})
            added.append(key)
        return web.json_response({"added": added, "passed": len(passed), **self.sup.state()})

    # --- first run: premade or your own, per World -------------------------------------------
    def _welcome(self) -> dict[str, Any]:
        done = self.sup.store.get("welcome") or {}
        n_agents, n_bots = len(self.agents.store.agents()), len(self.sup.runners)
        # a World that already has agents or bots never asks
        return {"agents": {"ask": not done.get("agents") and n_agents == 0, "count": n_agents},
                "stocks": {"ask": not done.get("stocks") and n_bots == 0, "count": n_bots}}

    async def welcome(self, request: web.Request) -> web.Response:
        if request.method == "GET":
            return web.json_response(self._welcome())
        b = await self._body(request)
        world, choice = b.get("world"), b.get("choice")
        if world not in ("agents", "stocks") or choice not in ("premade", "own"):
            raise BadRequest("world must be agents or stocks, choice premade or own")
        added: list[str] = []
        if choice == "premade" and world == "agents":
            added = [a["name"] for a in self.agents.add_team()]
        elif choice == "premade":
            for key, t in TEAM.items():   # on paper, stopped until you press Start
                if key not in self.sup.runners:
                    self.sup.create_bot({**t, "id": key, "auto_trade": False, "profile": "low",
                                         "notes": f"Premade bot. {t.get('notes', '')}"[:300]})
                    added.append(key)
        done = self.sup.store.get("welcome") or {}
        self.sup.store.set("welcome", {**done, world: choice})
        return web.json_response({"added": added, **self._welcome()})

    async def speed(self, request: web.Request) -> web.Response:
        """Change how fast the replay plays (market seconds per real second), while it runs."""
        d = await self._body(request)
        speed = d.get("speed")
        if isinstance(speed, bool) or not isinstance(speed, (int, float)):
            raise BadRequest("speed must be 1-100000")
        if not 1 <= speed <= 100_000:
            raise BadRequest("speed must be 1-100000")
        feed = self.sup.feed
        if not isinstance(feed, ReplayFeed):
            raise BadRequest("only a replay feed has a speed")
        feed.speed = float(speed)
        self.sup.note("*", "info", f"replay speed set to {speed:g}x")
        return web.json_response(self.sup.state())

    async def feed(self, request: web.Request) -> web.Response:
        """Load recorded bars (CSV files on this PC) as a replay feed."""
        d = await self._body(request)
        if d.get("provider") == "live":
            if any(r.running for r in self.sup.runners.values()):
                raise BadRequest("stop every bot before changing the data feed")
            self.sup.feed = LiveYahooFeed()
            self.sup.note("*", "info", "live market data: Yahoo 1-minute bars (paper trading)")
            return web.json_response(self.sup.state())
        files, speed = d.get("files"), d.get("speed", 60)
        if not isinstance(files, dict) or not files or len(files) > 20:
            raise BadRequest("files must map up to 20 symbols to CSV paths")
        if (
            isinstance(speed, bool)
            or not isinstance(speed, (int, float))
            or not 0 <= speed <= 100_000
        ):
            raise BadRequest("speed must be 0-100000")
        if any(r.running for r in self.sup.runners.values()):
            raise BadRequest("stop every bot before changing the data feed")
        paths: dict[str, Path] = {}
        for sym, p in files.items():
            if not isinstance(sym, str) or not botcfg.SYMBOL.fullmatch(sym.upper()):
                raise BadRequest(f"bad symbol {sym!r}")
            path = Path(str(p)).expanduser()
            if path.suffix.lower() != ".csv" or not path.is_file():
                raise BadRequest(f"{path} is not a CSV file")
            paths[sym.upper()] = path
        self.sup.feed = await asyncio.to_thread(ReplayFeed, paths, float(speed))
        self.sup.note("*", "info", f"replay feed loaded: {self.sup.feed.info.source} at {speed:g}x")
        return web.json_response(self.sup.state())

    async def backtest(self, request: web.Request) -> web.Response:
        d = await self._body(request)
        path = Path(str(d.get("csv", ""))).expanduser()
        if path.suffix.lower() != ".csv" or not path.is_file():
            raise BadRequest("csv must be a CSV file on this PC")
        bot = d.get("bot")
        if isinstance(bot, str):
            cfg = self.sup.runners[bot].cfg
        else:
            cfg = botcfg.from_dict(bot or {"name": "backtest", "symbol": "QQQ"})
        cash = d.get("start_cash", 10_000)
        if (
            isinstance(cash, bool)
            or not isinstance(cash, (int, float))
            or not 100 <= cash <= 10_000_000
        ):
            raise BadRequest("start_cash must be 100-10,000,000")

        def work() -> dict[str, Any]:
            bars = load_csv(path)
            res = run_backtest(
                bars,
                cfg.strategy,
                symbol=cfg.symbol,
                bot=cfg.id,
                profile=PROFILES[cfg.profile],
                start_cash=float(cash),
                allow_short=cfg.strategy.allow_short,
            )
            step = max(1, len(res.curve) // 1500)
            return {
                "metrics": res.metrics,
                "notes": res.notes,
                "profile": res.profile.describe(),
                "trades": [
                    {
                        "direction": t.direction,
                        "qty": t.qty,
                        "entry_price": t.entry_price,
                        "entry_ts": t.entry_ts.isoformat(),
                        "exit_price": t.exit_price,
                        "exit_ts": t.exit_ts.isoformat(),
                        "pnl": round(t.pnl, 2),
                        "fees": t.fees,
                        "exit_reason": t.exit_reason,
                        "entry_reason": t.entry_reason,
                    }
                    for t in res.trades
                ],
                "events": [e.as_dict() for e in res.events[-400:]],
                "curve": [[t.isoformat(), v] for t, v in res.curve[::step]],
                "bars": len(bars),
                "from": bars[0].ts.isoformat(),
                "to": bars[-1].ts.isoformat(),
                "mode": "backtest",
            }

        return web.json_response(await asyncio.to_thread(work))

    # --- Agent World ------------------------------------------------------------------------
    async def agent_list(self, request: web.Request) -> web.Response:
        return web.json_response(self.agents.agents())

    async def agent_templates(self, request: web.Request) -> web.Response:
        return web.json_response(TEMPLATES)

    async def agent_create(self, request: web.Request) -> web.Response:
        return web.json_response(self.agents.create_agent(await self._body(request)))

    async def agent_update(self, request: web.Request) -> web.Response:
        aid = request.match_info["agent"]
        return web.json_response(self.agents.update_agent(aid, await self._body(request)))

    async def agent_delete(self, request: web.Request) -> web.Response:
        self.agents.delete_agent(request.match_info["agent"])
        return web.json_response({"ok": True})

    async def agent_mind(self, request: web.Request) -> web.Response:
        return web.json_response(self.agents.mind_of(request.match_info["agent"]))

    async def agent_feed(self, request: web.Request) -> web.Response:
        q = request.query
        a = q.get("after", "")
        agent = q.get("agent", "")
        kinds = q.get("kinds", "")
        bad_agent = agent and not re.match(r"^[a-z0-9]{4,32}$", agent)
        if bad_agent or not re.match(r"^[a-z,]{0,60}$", kinds):
            raise ConfigError("bad filter")
        return web.json_response(self.agents.feed(int(a) if a.isdigit() else 0, agent, kinds))

    async def agent_team(self, request: web.Request) -> web.Response:
        return web.json_response({"hired": self.agents.add_team()})

    async def agent_chat(self, request: web.Request) -> web.Response:
        b = await self._body(request)
        convo = self.agents.chatter.start(b.get("a"), b.get("b"), b.get("topic", ""),
                                          b.get("lines", 6))
        return web.json_response({"convo": convo})

    async def agent_chatter(self, request: web.Request) -> web.Response:
        if request.method == "POST":
            return web.json_response(self.agents.chatter.set_settings(await self._body(request)))
        return web.json_response(self.agents.chatter.settings())

    async def agent_files(self, request: web.Request) -> web.Response:
        return web.json_response(self.agents.files(request.match_info["agent"]))

    async def agent_models(self, request: web.Request) -> web.Response:
        return web.json_response(await self.agents.models())

    async def agent_set_model(self, request: web.Request) -> web.Response:
        self.agents.set_default_model((await self._body(request)).get("model", ""))
        return web.json_response(await self.agents.models())

    async def run_start(self, request: web.Request) -> web.Response:
        b = await self._body(request)
        return web.json_response(
            {"id": await self.agents.start_run(b.get("goal"), b.get("agents"))}
        )

    async def run_list(self, request: web.Request) -> web.Response:
        return web.json_response(self.agents.store.runs())

    async def run_get(self, request: web.Request) -> web.Response:
        return web.json_response(self.agents.store.run(request.match_info["run"]))

    async def run_cancel(self, request: web.Request) -> web.Response:
        self.agents.cancel(request.match_info["run"])
        return web.json_response({"ok": True})

    async def run_events(self, request: web.Request) -> web.Response:
        rid = request.match_info["run"]
        self.agents.store.run(rid)
        a = request.query.get("after", "")
        return web.json_response(self.agents.store.events(rid, int(a) if a.isdigit() else 0))

    async def agent_stream(self, request: web.Request) -> web.StreamResponse:
        resp = web.StreamResponse(
            headers={"Content-Type": "text/event-stream", "Cache-Control": "no-store"}
        )
        await resp.prepare(request)
        q = self.agents.subscribe()
        try:
            while True:
                try:
                    e = await asyncio.wait_for(q.get(), 15)
                    await resp.write(f"data: {json.dumps(e)}\n\n".encode())
                except TimeoutError:
                    await resp.write(b": ping\n\n")
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            self.agents.unsubscribe(q)
        return resp

    # --- project factory --------------------------------------------------------------------
    async def factory_rows(self, request: web.Request) -> web.Response:
        return web.json_response(row_info())

    async def factory_board(self, request: web.Request) -> web.Response:
        return web.json_response(self.factory.board())

    async def factory_add(self, request: web.Request) -> web.Response:
        b = await self._body(request)
        c = self.factory.add(b.get("row"), b.get("title"), b.get("brief", ""),
                             auto=b.get("auto", False))
        if c["auto"]:
            await self.factory.pump()
        return web.json_response(self.factory.card(c["id"]))

    async def factory_card(self, request: web.Request) -> web.Response:
        return web.json_response(self.factory.card(request.match_info["card"]))

    async def factory_action(self, request: web.Request) -> web.Response:
        cid, action = request.match_info["card"], request.match_info["action"]
        b = await self._body(request)
        f = self.factory
        if action == "run":
            out = await f.run(cid)
        elif action == "approve":
            out = f.approve(cid, b.get("note", ""))
            await f.pump()
        elif action == "move":
            out = f.move(cid, b.get("station"))
        elif action == "auto":
            out = f.set_auto(cid, b.get("on"))
            await f.pump()
        elif action == "archive":
            out = f.archive(cid)
        elif action == "stop":
            c = f.card(cid)
            if c["state"] != "working":
                return _json_error(400, "the agents aren't working on it")
            self.agents.cancel(c["run"])
            out = c
        else:
            return _json_error(404, "unknown action")
        return web.json_response(f.card(out["id"]))

    async def factory_jarvis(self, request: web.Request) -> web.Response:
        return web.json_response(self.factory.jarvis_list())

    async def factory_from_jarvis(self, request: web.Request) -> web.Response:
        b = await self._body(request)
        return web.json_response(self.factory.from_jarvis(b.get("id"), b.get("row", "")))

    # --- app --------------------------------------------------------------------------------
    def app(self) -> web.Application:
        app = web.Application(middlewares=[self.guard], client_max_size=512_000)
        g, p = app.router.add_get, app.router.add_post
        g("/open", self.open_page)
        g("/", self.index)
        g("/agents", self.agents_page)
        g("/static/{name:.+}", self.static)
        g("/api/health", self.health)
        g("/api/state", self.state)
        g("/api/profiles", self.profiles)
        g("/api/strategies", self.strategies)
        g("/api/trades", self.trades)
        g("/api/performance", self.performance)
        g("/api/events", self.events)
        g("/api/stream", self.stream)
        g("/api/bots/{bot}/chart", self.chart)
        p("/api/bots", self.create_bot)
        app.router.add_put("/api/bots/{bot}", self.update_bot)
        app.router.add_delete("/api/bots/{bot}", self.delete_bot)
        p("/api/bots/{bot}/{action}", self.control)
        p("/api/kill", self.kill)
        p("/api/resume", self.resume)
        p("/api/account", self.account)
        p("/api/feed", self.feed)
        p("/api/speed", self.speed)
        p("/api/papertest", self.papertest)
        g("/api/lab", self.lab_info)
        g("/api/lab/code/{name}", self.lab_code)
        p("/api/lab/write", self.lab_write)
        p("/api/lab/test", self.lab_test)
        p("/api/lab/save", self.lab_save)
        p("/api/lab/team", self.lab_team)
        p("/api/lab/tryout", self.lab_tryout)
        p("/api/lab/reload", self.lab_reload)
        g("/api/lab/exam", self.lab_exam)
        p("/api/lab/exam", self.lab_exam_start)
        g("/api/lab/research", self.lab_research)
        p("/api/lab/research", self.lab_research_start)
        p("/api/lab/research/apply", self.lab_research_apply)
        p("/api/lab/starter", self.lab_starter)
        g("/api/broker", self.broker_status)
        g("/api/broker/account", self.broker_account)
        g("/api/broker/trades", self.broker_trades)
        p("/api/broker/keys", self.broker_keys)
        p("/api/broker/forget", self.broker_forget)
        p("/api/broker/mode", self.broker_mode)
        p("/api/broker/arm", self.broker_arm)
        p("/api/broker/disarm", self.broker_disarm)
        p("/api/broker/close-all", self.broker_close_all)
        p("/api/backtest", self.backtest)
        g("/api/agents", self.agent_list)
        g("/api/agents/templates", self.agent_templates)
        g("/api/agents/models", self.agent_models)
        g("/api/agents/stream", self.agent_stream)
        p("/api/agents/models", self.agent_set_model)
        p("/api/agents", self.agent_create)
        app.router.add_put("/api/agents/{agent}", self.agent_update)
        app.router.add_delete("/api/agents/{agent}", self.agent_delete)
        g("/api/agents/{agent}/files", self.agent_files)
        g("/api/agents/{agent}/mind", self.agent_mind)
        g("/api/agents/feed", self.agent_feed)
        p("/api/agents/chat", self.agent_chat)
        p("/api/agents/team", self.agent_team)
        g("/api/welcome", self.welcome)
        p("/api/welcome", self.welcome)
        g("/api/agents/chatter", self.agent_chatter)
        p("/api/agents/chatter", self.agent_chatter)
        g("/api/runs", self.run_list)
        p("/api/runs", self.run_start)
        g("/api/runs/{run}", self.run_get)
        g("/api/runs/{run}/events", self.run_events)
        p("/api/runs/{run}/cancel", self.run_cancel)
        g("/api/factory/rows", self.factory_rows)
        g("/api/factory", self.factory_board)
        p("/api/factory/cards", self.factory_add)
        g("/api/factory/cards/{card}", self.factory_card)
        p("/api/factory/cards/{card}/{action}", self.factory_action)
        g("/api/factory/jarvis", self.factory_jarvis)
        p("/api/factory/jarvis", self.factory_from_jarvis)
        return app

    async def start(self) -> None:
        self._runner = web.AppRunner(self.app(), access_log=None)
        await self._runner.setup()
        site = web.TCPSite(self._runner, self.host, self.port)
        await site.start()
        if self.port == 0:
            sock = site._server.sockets[0]  # type: ignore[union-attr]
            self.port = sock.getsockname()[1]
        self.agents.chatter.run_forever()   # small talk between idle agents (a setting)
        self._resume = asyncio.ensure_future(self._resume_jobs())

    async def _resume_jobs(self) -> None:
        """Agent jobs a restart cut off pick up again instead of being forgotten."""
        try:
            got = await self.agents.resume_interrupted()
        except Exception as e:  # noqa: BLE001 - never stops the World from starting
            self.sup.note("*", "error", f"couldn't resume agent jobs: {str(e)[:150]}")
            return
        if got:
            self.sup.note("*", "info", f"resumed {len(got)} agent job(s) cut off by a restart")

    async def stop(self) -> None:
        await self.agents.shutdown()
        await self.sup.shutdown()
        if self._runner:
            await self._runner.cleanup()


def _chart_payload(bars: list[Any], trades: list[dict[str, Any]], n: int = 240) -> dict[str, Any]:
    """Indicators are computed on the bot's whole history (what it saw), then the last n shown."""
    if not bars:
        return {
            "bars": [],
            "ema9": [],
            "ema21": [],
            "ema50": [],
            "vwap": [],
            "rsi": [],
            "markers": [],
        }
    closes = [b.close for b in bars]
    cut = max(0, len(bars) - n)
    t0 = bars[cut].ts.isoformat()
    markers = []
    for t in trades:
        if t["entry_ts"] >= t0:
            markers.append(
                {
                    "ts": t["entry_ts"],
                    "price": t["entry_price"],
                    "kind": "entry",
                    "text": f"{t['direction']} {t['qty']}: {t['entry_reason']}",
                }
            )
        if t["exit_ts"] >= t0:
            markers.append(
                {
                    "ts": t["exit_ts"],
                    "price": t["exit_price"],
                    "kind": "exit",
                    "text": f"{t['exit_reason']} {t['pnl']:+.2f}",
                }
            )

    def r(xs: list[float | None]) -> list[float | None]:
        return [None if x is None else round(x, 4) for x in xs[cut:]]

    return {
        "bars": [[b.ts.isoformat(), b.open, b.high, b.low, b.close, b.volume] for b in bars[cut:]],
        "ema9": r(ind.ema(closes, 9)),
        "ema21": r(ind.ema(closes, 21)),
        "ema50": r(ind.ema(closes, 50)),
        "vwap": r(ind.vwap(bars)),
        "rsi": r(ind.rsi(closes, 14)),
        "markers": markers,
    }

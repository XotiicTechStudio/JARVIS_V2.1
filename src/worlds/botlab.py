"""Bot Lab: write bots with a local AI (Ollama, free, on this PC), test any bot on the last real
trading days, and try out the whole team side by side. Tests are backtests on recorded real bars:
they show what the rules WOULD have done, which says nothing certain about tomorrow."""

from __future__ import annotations

import asyncio
import os
import re
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from worlds import bots as botcfg
from worlds.custom import AI_PROMPT, PREFIX, CustomBot, check
from worlds.trading import strategies
from worlds.trading.backtest import run as run_backtest
from worlds.trading.backtest import walk_forward
from worlds.trading.models import Bar
from worlds.trading.risk import PROFILES

Generate = Callable[[str, str], Awaitable[str]]
FENCE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)


def extract_code(text: str) -> str:
    m = FENCE.search(text)
    return (m.group(1) if m else text).strip() + "\n"


async def ollama_models(url: str) -> list[str]:
    import aiohttp

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as s:
        async with s.get(url + "/api/tags") as r:
            return [m["name"] for m in (await r.json()).get("models", [])]


def pick_model(models: list[str]) -> str | None:
    want = os.environ.get("WORLDS_LLM_MODEL") or ""
    if want in models:
        return want
    coder = [m for m in models if "coder" in m]
    if coder:
        return coder[0]
    default = os.environ.get("JARVIS_DEFAULT_MODEL", "")
    return default if default in models else (models[0] if models else None)


class BotLab:
    def __init__(self, generate: Generate | None = None) -> None:
        self.url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        self._generate = generate

    async def _ollama(self, model: str, prompt: str) -> str:
        import aiohttp

        body = {"model": model, "prompt": prompt, "stream": False, "options": {"temperature": 0.2}}
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=240)) as s:
            async with s.post(self.url + "/api/generate", json=body) as r:
                if r.status >= 400:
                    raise ValueError(f"Ollama answered {r.status}")
                return str((await r.json()).get("response", ""))

    async def write(self, description: str) -> dict[str, Any]:
        """Ask the local AI for a bot. Nothing is saved: the code comes back for you to read,
        test and save. If the first try breaks a rule, the AI gets one go at fixing it."""
        description = description.strip()
        if not 5 <= len(description) <= 1000:
            raise ValueError("describe the bot in 5-1000 characters")
        if self._generate is not None:
            model, gen = "test", self._generate
        else:
            try:
                models = await ollama_models(self.url)
            except Exception as e:  # noqa: BLE001
                raise ValueError("Ollama isn't running on this PC (JARVIS starts it)") from e
            m = pick_model(models)
            if m is None:
                raise ValueError("no Ollama models installed (try: ollama pull qwen2.5-coder:7b)")
            model, gen = m, self._ollama
        prompt = AI_PROMPT + " " + description
        code = extract_code(await gen(model, prompt))
        errs = check(code)
        if errs:
            fix = (
                f"{prompt}\n\nYour last answer broke these rules: {'; '.join(errs)}.\n"
                f"Here it is:\n{code}\nReply with the fixed code only."
            )
            code = extract_code(await gen(model, fix))
            errs = check(code)
        if not errs:
            try:
                CustomBot("draft", code)
            except Exception as e:  # noqa: BLE001
                errs = [str(e)]
        return {"code": code, "errors": errs, "model": model}

    @staticmethod
    def _bt(
        bars: list[Bar], strategy: Any, symbol: str, name: str, profile: str = "low"
    ) -> dict[str, Any]:
        res = run_backtest(
            bars,
            strategy,
            symbol=symbol,
            bot=name,
            profile=PROFILES[profile],
            start_cash=10_000.0,
            allow_short=strategy.allow_short,
        )
        m = res.metrics
        return {
            "trades": m["trades"],
            "win_rate": m.get("win_rate"),
            "net_pnl": m["net_pnl"],
            "max_drawdown": m.get("max_drawdown"),
            "notes": res.notes[:3],
        }

    async def test_code(self, code: str, bars: list[Bar], symbol: str) -> dict[str, Any]:
        bot = CustomBot("draft", code)
        key = PREFIX + "draft-test"
        strategies.RULES[key] = (bot.rule, "draft")
        try:
            cfg = strategies.StrategyConfig(kind=key, trend_filter=False, chop_filter=False)
            return await asyncio.to_thread(self._bt, bars, cfg, symbol, "draft")
        finally:
            strategies.RULES.pop(key, None)

    async def tryout(
        self, bars_by_symbol: dict[str, list[Bar]], custom: list[str]
    ) -> list[dict[str, Any]]:
        """Every team template (and every custom bot) on the same recent real bars."""
        entries: list[tuple[str, str, Any, str]] = []
        for key, t in TEAM.items():
            sym = t["symbol"]
            if sym in bars_by_symbol:
                entries.append((t["name"], sym, botcfg.strategy_from_dict(t["strategy"]), key))
        sym0 = next(iter(bars_by_symbol))
        for name in custom:
            entries.append(
                (
                    name,
                    sym0,
                    strategies.StrategyConfig(
                        kind=PREFIX + name, trend_filter=False, chop_filter=False
                    ),
                    "custom",
                )
            )

        def work() -> list[dict[str, Any]]:
            out = []
            for name, sym, cfg, key in entries:
                try:
                    r = self._bt(bars_by_symbol[sym], cfg, sym, key)
                except Exception as e:  # noqa: BLE001
                    r = {"trades": 0, "net_pnl": 0.0, "error": str(e)[:200]}
                out.append({"name": name, "symbol": sym, "kind": cfg.kind, **r})
            return sorted(out, key=lambda x: x["net_pnl"], reverse=True)

        return await asyncio.to_thread(work)


# settings the tuner tries; each strategy's own knob is added to the shared ones
BASE_GRID: dict[str, list[Any]] = {"stop_atr": [1.0, 2.0, 3.0], "trail_atr": [2.0, 4.0]}
KIND_GRID: dict[str, dict[str, list[Any]]] = {
    "rsi2_pullback": {"rsi_low": [5, 15]},
    "mean_reversion": {"stretch_atr": [1.5, 2.5]},
    "orb5_rvol": {"rvol": [1.0, 1.5]},
    "noise_momentum": {"lookback": [10, 14]},
    "breakout": {"volume_x": [1.0, 1.5]},
    "squeeze_breakout": {"volume_x": [1.0, 1.5]},
    "momentum": {"volume_x": [1.2, 2.0]},
    "gap_and_go": {"gap_pct": [0.3, 0.6]},
    "orb": {"range_minutes": [5, 15]},
    "last_half_hour": {"confirm": [0, 1]},
}


def tune(
    bars: list[Bar], strategy: Any, symbol: str, bot: str, profile: str = "low"
) -> dict[str, Any]:
    """Walk-forward tuning: pick settings on one block of days, score them on the next block
    the choice never saw. Only those unseen-day results are the evidence. Recommends the settings
    picked on the most recent block."""
    grid: dict[str, Sequence[Any]] = {**BASE_GRID, **KIND_GRID.get(strategy.kind, {})}
    res = walk_forward(
        bars,
        strategy,
        grid,
        folds=3,
        min_trades=2,
        symbol=symbol,
        bot=bot,
        profile=PROFILES[profile],
        start_cash=10_000.0,
        allow_short=strategy.allow_short,
    )
    picked = [f["params"] for f in res["folds"] if f.get("params")]
    oos = res["out_of_sample"]
    base = run_backtest(
        bars,
        strategy,
        symbol=symbol,
        bot=bot,
        profile=PROFILES[profile],
        start_cash=10_000.0,
        allow_short=strategy.allow_short,
    ).metrics
    return {
        "folds": res["folds"],
        "out_of_sample": {k: oos.get(k) for k in ("trades", "win_rate", "net_pnl", "max_drawdown")},
        "current": {k: base.get(k) for k in ("trades", "win_rate", "net_pnl", "max_drawdown")},
        "recommended": picked[-1] if picked else None,
        "days": len({b.ts.date() for b in bars}),
        "verdict": (
            "Tuned settings made money on days they never saw."
            if (oos.get("net_pnl") or 0) > 0 and (oos.get("trades") or 0) >= 3
            else "Tuned settings did NOT make money on unseen days: no proven edge here."
        ),
    }


# the full team: one bot per strategy, on QQQ and SPY (templates; created watch-only)
TEAM: dict[str, dict[str, Any]] = {
    **botcfg.TEMPLATES,
    "spy-macd": {
        "name": "SPY MACD",
        "symbol": "SPY",
        "notes": "MACD signal-line cross.",
        "strategy": {"kind": "macd_cross", "style": "both"},
    },
    "qqq-bands": {
        "name": "QQQ BANDS",
        "symbol": "QQQ",
        "notes": "Bollinger band bounce (mean reversion).",
        "strategy": {"kind": "bollinger_bounce", "style": "scalp", "trend_filter": False},
    },
    "spy-rsi2": {
        "name": "SPY RSI2",
        "symbol": "SPY",
        "notes": "Buys sharp dips in an uptrend.",
        "strategy": {"kind": "rsi2_pullback", "style": "scalp", "trend_filter": False},
    },
    "qqq-squeeze": {
        "name": "QQQ SQUEEZE",
        "symbol": "QQQ",
        "notes": "Bollinger squeeze breakout.",
        "strategy": {"kind": "squeeze_breakout", "style": "trend"},
    },
    "spy-vwap": {
        "name": "SPY VWAP",
        "symbol": "SPY",
        "notes": "VWAP test in a trend.",
        "strategy": {"kind": "vwap_bounce", "style": "both"},
    },
    "qqq-super": {
        "name": "QQQ SUPER",
        "symbol": "QQQ",
        "notes": "Supertrend follower.",
        "strategy": {"kind": "supertrend", "style": "trend"},
    },
    "spy-gap": {
        "name": "SPY GAP",
        "symbol": "SPY",
        "notes": "Gap and go in the first 45 minutes.",
        "strategy": {"kind": "gap_and_go", "style": "both"},
    },
    "spy-orb": {
        "name": "SPY ORB",
        "symbol": "SPY",
        "notes": "15-minute opening range breakout.",
        "strategy": {"kind": "orb", "style": "both"},
    },
    "spy-noise": {
        "name": "SPY NOISE",
        "symbol": "SPY",
        "notes": "Research: noise-area intraday momentum (Zarattini, Aziz & Barbon 2024).",
        "strategy": {
            "kind": "noise_momentum",
            "style": "trend",
            "trail_atr": 4.0,
            "trend_filter": False,
            "chop_filter": False,
            "allow_short": True,
            "max_hold_bars": 400,
        },
    },
    "qqq-noise": {
        "name": "QQQ NOISE",
        "symbol": "QQQ",
        "notes": "Research: noise-area intraday momentum on QQQ.",
        "strategy": {
            "kind": "noise_momentum",
            "style": "trend",
            "trail_atr": 4.0,
            "trend_filter": False,
            "chop_filter": False,
            "allow_short": True,
            "max_hold_bars": 400,
        },
    },
    "spy-last30": {
        "name": "SPY LAST 30",
        "symbol": "SPY",
        "notes": "Research: first half hour predicts the last (Gao, Han, Li & Zhou 2018).",
        "strategy": {
            "kind": "last_half_hour",
            "style": "trend",
            "stop_atr": 3.0,
            "trail_atr": 6.0,
            "trend_filter": False,
            "chop_filter": False,
            "allow_short": True,
        },
    },
    "qqq-orb5": {
        "name": "QQQ ORB5",
        "symbol": "QQQ",
        "notes": "Research: 5-minute ORB on high opening volume (Zarattini, Barbon & Aziz 2024).",
        "strategy": {
            "kind": "orb5_rvol",
            "style": "trend",
            "stop_atr": 1.0,
            "trail_atr": 8.0,
            "trend_filter": False,
            "chop_filter": False,
            "allow_short": True,
            "max_hold_bars": 400,
        },
    },
    "qqq-fade": {
        "name": "QQQ FADE",
        "symbol": "QQQ",
        "notes": "Fades stretched moves away from VWAP.",
        "strategy": {"kind": "mean_reversion", "style": "scalp", "trend_filter": False},
    },
}

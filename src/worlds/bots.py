"""Bot configuration: what one trading bot trades and how. Strictly validated, because it comes
from the dashboard (user input) and is saved in the Worlds database.

TEMPLATES are starting points shaped after the bots in the user's reference screenshots (QQQ,
QQQ OG, QQQ TREND). They are never created automatically, and no figures from the screenshots are
used anywhere: every number in the app comes from real records.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from worlds.trading.risk import PROFILES
from worlds.trading.strategies import RULES, StrategyConfig

TIMEFRAMES = {"1Min": 1, "5Min": 5}
STYLES = ("scalp", "trend", "both")

# allowed ranges for the numeric strategy settings (inclusive)
RANGES: dict[str, tuple[float, float]] = {
    "chop_max": (30, 90),
    "stop_atr": (0.25, 10),
    "target_r": (0.25, 10),
    "trail_atr": (0.25, 10),
    "profit_lock_r": (0.1, 10),
    "profit_lock_keep_r": (0, 5),
    "max_hold_bars": (1, 1000),
    "cooldown_bars": (0, 500),
}
PARAM_RANGES: dict[str, tuple[float, float]] = {
    "stretch_atr": (0.25, 10),
    "rsi_low": (5, 50),
    "rsi_high": (50, 95),
    "volume_x": (0.5, 10),
    "range_minutes": (1, 120),
    "gap_pct": (0.1, 10),
    "lookback": (5, 60),
    "min_move_pct": (0, 5),
    "confirm": (0, 1),
    "rvol": (0.5, 10),
}
BOOLS = ("trend_filter", "chop_filter", "session_only", "allow_short")
SYMBOL = re.compile(r"[A-Z][A-Z.]{0,9}")
BOT_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")


@dataclass(frozen=True)
class BotConfig:
    id: str
    name: str
    symbol: str
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    profile: str = "low"
    auto_trade: bool = (
        False  # off = watch only (signals logged, never traded) until the user turns it on
    )
    timeframe: str = "1Min"
    notes: str = ""
    # send this bot's orders to the broker (Alpaca paper or live) as well; off = simulated only
    broker_orders: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["strategy"] = asdict(self.strategy)
        return d


def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
    return s or "bot"


def _num(v: Any, name: str, lo: float, hi: float, integer: bool = False) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not lo <= v <= hi:
        raise ValueError(f"{name} must be between {lo:g} and {hi:g}")
    if integer and int(v) != v:
        raise ValueError(f"{name} must be a whole number")
    return int(v) if integer else float(v)


def strategy_from_dict(d: Any) -> StrategyConfig:
    if not isinstance(d, dict):
        raise ValueError("strategy must be an object")
    known = {f.name for f in fields(StrategyConfig)}
    extra = set(d) - known
    if extra:
        raise ValueError(f"unknown strategy settings: {', '.join(sorted(extra))}")
    out: dict[str, Any] = {}
    kind = d.get("kind", "ema50_cross")
    if kind not in RULES:
        raise ValueError(f"unknown strategy {kind!r}")
    out["kind"] = kind
    style = d.get("style", "both")
    if style not in STYLES:
        raise ValueError("style must be scalp, trend or both")
    out["style"] = style
    for b in BOOLS:
        if b in d:
            if not isinstance(d[b], bool):
                raise ValueError(f"{b} must be true or false")
            out[b] = d[b]
    for k, (lo, hi) in RANGES.items():
        if k in d:
            out[k] = _num(d[k], k, lo, hi, integer=k in ("max_hold_bars", "cooldown_bars"))
    params = d.get("params", {})
    if not isinstance(params, dict):
        raise ValueError("params must be an object")
    clean: dict[str, Any] = {}
    custom = getattr(getattr(RULES[kind][0], "__self__", None), "params", None)
    for k, v in params.items():
        if isinstance(custom, dict) and k in custom:  # a custom bot's own PARAMS
            clean[k] = _num(v, k, -1_000_000, 1_000_000)
            continue
        if k not in PARAM_RANGES:
            raise ValueError(f"unknown strategy parameter {k!r}")
        clean[k] = _num(v, k, *PARAM_RANGES[k])
    out["params"] = clean
    return StrategyConfig(**out)


def from_dict(d: Any) -> BotConfig:
    if not isinstance(d, dict):
        raise ValueError("bot must be an object")
    extra = set(d) - {f.name for f in fields(BotConfig)}
    if extra:
        raise ValueError(f"unknown bot settings: {', '.join(sorted(extra))}")
    name = d.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
        raise ValueError("name must be 1-40 characters")
    name = name.strip()
    bot_id = d.get("id") or slug(name)
    if not isinstance(bot_id, str) or not BOT_ID.fullmatch(bot_id):
        raise ValueError("id must be lowercase letters, digits and dashes")
    symbol = d.get("symbol")
    if not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol.strip().upper()):
        raise ValueError("symbol must be a stock ticker like QQQ or BRK.B")
    profile = d.get("profile", "low")
    if profile not in PROFILES:
        raise ValueError("risk profile must be low, medium or high")
    auto = d.get("auto_trade", False)
    if not isinstance(auto, bool):
        raise ValueError("auto_trade must be true or false")
    tf = d.get("timeframe", "1Min")
    if tf not in TIMEFRAMES:
        raise ValueError("timeframe must be 1Min or 5Min")
    notes = d.get("notes", "")
    if not isinstance(notes, str) or len(notes) > 500:
        raise ValueError("notes must be text up to 500 characters")
    broker_orders = d.get("broker_orders", False)
    if not isinstance(broker_orders, bool):
        raise ValueError("broker_orders must be true or false")
    return BotConfig(
        bot_id,
        name,
        symbol.strip().upper(),
        strategy_from_dict(d.get("strategy", {})),
        profile,
        auto,
        tf,
        notes,
        broker_orders,
    )


TEMPLATES: dict[str, dict[str, Any]] = {
    "qqq": {
        "name": "QQQ",
        "symbol": "QQQ",
        "notes": "EMA50 cross, scalp target + trailing stop.",
        "strategy": {"kind": "ema50_cross", "style": "both"},
    },
    "qqq-og": {
        "name": "QQQ OG",
        "symbol": "QQQ",
        "notes": "VWAP cross with a quick target.",
        "strategy": {"kind": "vwap_cross", "style": "scalp"},
    },
    "qqq-trend": {
        "name": "QQQ TREND",
        "symbol": "QQQ",
        "notes": "Trend continuation: pullbacks to EMA21, trailing stop only.",
        "strategy": {"kind": "trend_continuation", "style": "trend"},
    },
}

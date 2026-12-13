"""Bot team, custom bots (safety checks), AI bot writer (fake AI) and the team tryout."""

from __future__ import annotations

from pathlib import Path

import pytest

from test_trading import synth
from worlds import bots as botcfg
from worlds.botlab import TEAM, BotLab, extract_code
from worlds.custom import EXAMPLE, PREFIX, CustomBots, check
from worlds.trading import indicators as ind
from worlds.trading.backtest import run as run_backtest
from worlds.trading.risk import PROFILES
from worlds.trading.strategies import RULES, Context, StrategyConfig, evaluate, proximity

NEW = (
    "bollinger_bounce",
    "macd_cross",
    "rsi2_pullback",
    "squeeze_breakout",
    "vwap_bounce",
    "supertrend",
    "gap_and_go",
)


def test_new_indicators_are_causal():
    bars = synth(4)
    closes = [b.close for b in bars]
    full_mid, full_up, _ = ind.bollinger(closes)
    full_macd, full_sig = ind.macd(closes)
    full_st, full_dir = ind.supertrend(bars)
    cut = 700
    mid, up, _ = ind.bollinger(closes[:cut])
    m, s = ind.macd(closes[:cut])
    st, d = ind.supertrend(bars[:cut])
    assert up[-1] == full_up[cut - 1] and m[-1] == full_macd[cut - 1] and s[-1] == full_sig[cut - 1]
    assert st[-1] == full_st[cut - 1] and d[-1] == full_dir[cut - 1]


@pytest.mark.parametrize("kind", NEW)
def test_every_new_strategy_runs_and_signals_are_valid(kind: str):
    bars = synth(6, drift=0.0003)
    cfg = StrategyConfig(kind=kind, trend_filter=False, chop_filter=False, allow_short=True)
    c = Context(bars)
    sigs = [s for i in range(len(bars)) if (s := evaluate(c, i, cfg)) is not None]
    for s in sigs:
        assert s.reason and (s.stop < bars[0].close * 10)
    for i in range(0, len(bars), 97):
        proximity(c, i, cfg)  # never raises
    res = run_backtest(
        bars,
        cfg,
        symbol="QQQ",
        bot="t",
        profile=PROFILES["low"],
        start_cash=10_000,
        allow_short=True,
    )
    assert res.metrics["trades"] >= 0


def test_team_templates_are_valid_bots():
    assert len(TEAM) >= 12
    for key, t in TEAM.items():
        cfg = botcfg.from_dict({**t, "id": key})
        assert cfg.strategy.kind in RULES


def test_custom_bot_safety_checks():
    assert check(EXAMPLE) == []
    bad = {
        "import os\ndef signal(c, i, p):\n    return 0, ''": "importing os",
        "def signal(c, i, p):\n    open('x')\n    return 0, ''": "open is not allowed",
        "def signal(c, i, p):\n    while True:\n        pass": "while loops",
        "def signal(c, i, p):\n    return c.__class__, ''": "names starting with _",
        "def signal(c, i, p):\n    return getattr(c, 'x'), ''": "getattr is not allowed",
        "def signal(c, i):\n    return 0, ''": "exactly three",
        "x = 1": "needs a function",
        "def signal(c, i, p) return": "syntax error",
    }
    for code, why in bad.items():
        errs = check(code)
        assert any(why in e for e in errs), (code, errs)


def test_custom_bots_load_save_and_trade(tmp_path: Path):
    cb = CustomBots(tmp_path)
    cb.save("three-green", EXAMPLE)
    (tmp_path / "bots" / "evil.py").write_text("import os\ndef signal(c, i, p):\n    return 0, ''")
    cb.load()
    assert PREFIX + "three-green" in RULES and "evil.py" in cb.broken
    cfg = botcfg.from_dict(
        {
            "name": "Mine",
            "symbol": "QQQ",
            "strategy": {"kind": PREFIX + "three-green", "params": {"bars": 4}},
        }
    )
    assert cfg.strategy.params == {"bars": 4.0}
    with pytest.raises(ValueError):
        botcfg.from_dict(
            {
                "name": "Mine",
                "symbol": "QQQ",
                "strategy": {"kind": PREFIX + "three-green", "params": {"nope": 1}},
            }
        )
    res = run_backtest(
        synth(3),
        StrategyConfig(kind=PREFIX + "three-green", trend_filter=False),
        symbol="QQQ",
        bot="m",
        profile=PROFILES["low"],
        start_cash=10_000,
    )
    assert res.metrics["trades"] > 0
    with pytest.raises(ValueError):
        cb.save("Bad Name!", EXAMPLE)
    with pytest.raises(ValueError):
        cb.save("evil2", "import subprocess\ndef signal(c, i, p):\n    return 0, ''")
    assert not (tmp_path / "bots" / "evil2.py").exists()
    del RULES[PREFIX + "three-green"]


async def test_ai_writer_returns_checked_code_and_retries_once():
    calls: list[str] = []

    async def fake(model: str, prompt: str) -> str:
        calls.append(prompt)
        if len(calls) == 1:
            return "```python\nimport os\ndef signal(c, i, p):\n    return 0, ''\n```"
        return "Sure!\n```python\n" + EXAMPLE + "```"

    out = await BotLab(generate=fake).write("buy three green bars above vwap")
    assert out["errors"] == [] and "def signal" in out["code"] and len(calls) == 2
    assert "broke these rules" in calls[1]
    with pytest.raises(ValueError):
        await BotLab(generate=fake).write("x")
    assert extract_code("no fences here") == "no fences here\n"


async def test_tryout_ranks_the_team_and_test_code():
    lab = BotLab()
    bars = synth(5)
    rows = await lab.tryout({"QQQ": bars, "SPY": synth(5, seed=3)}, [])
    assert len(rows) == len(TEAM) and rows == sorted(rows, key=lambda r: r["net_pnl"], reverse=True)
    r = await lab.test_code(EXAMPLE, bars, "QQQ")
    assert r["trades"] > 0 and PREFIX + "draft-test" not in RULES


def test_exam_tunes_on_old_days_and_grades_on_unseen_days():
    """The video's four steps: fees and slippage in, settings picked on old days only, one exam on
    the newest days, and it must beat holding the stock and a coin-flip bot."""
    from worlds.botlab import COIN, prove

    bars = synth(10, drift=0.0002)
    t = TEAM["qqq-bands"]
    r = prove(bars, botcfg.strategy_from_dict(t["strategy"]), "QQQ", "qqq-bands")
    assert r["train_days"][1] < r["exam_days"][0]     # exam days were never trained on
    assert set(r["checks"]) == {"made_money", "enough_trades", "beat_holding", "beat_coin"}
    assert r["passed"] == all(r["checks"].values())
    assert r["verdict"].startswith("Passed" if r["passed"] else "Not proven")
    assert isinstance(r["buy_and_hold"], float) and isinstance(r["coin_flip"], float)
    assert COIN not in RULES                                     # the coin bot is cleaned up
    with pytest.raises(ValueError):
        prove(synth(3), botcfg.strategy_from_dict(t["strategy"]), "QQQ", "x")

"""Your own bots: small Python files in the Worlds data folder's `bots` folder (or written by an AI
on the Bot Lab tab). Each one is a strategy rule like the built-in ones: it only says "long",
"short" or nothing, with a reason. Orders still go through the same filters, risk manager, stops,
kill switches and broker rules as every other bot, so a custom bot can't skip any safety rule.

A bot file looks like this:

    NAME = "Three green bars"
    DESCRIPTION = "Buys after three rising closes above VWAP."
    PARAMS = {"bars": 3}

    def signal(c, i, p):
        n = int(p["bars"])
        if i < n or c.vwap[i] is None:
            return 0, ""
        rising = all(c.closes[k] > c.closes[k - 1] for k in range(i - n + 1, i + 1))
        if rising and c.closes[i] > c.vwap[i]:
            return 1, f"{n} rising closes above VWAP"
        return 0, ""

`c` has the bar list and indicators (see INDICATORS), `i` is the bar index to decide on (use only
values at i or earlier), `p` is PARAMS with your overrides. Return (1, why) for long, (-1, why) for
short, (0, "") for nothing.

The code is checked before it runs: only `math` and `statistics` may be imported, no file, network
or system access, no names starting with "_", no `while` loops, no eval/exec/open/getattr. That
blocks mistakes and the obvious dangers, but it is not a perfect sandbox: only add bots you trust.
"""

from __future__ import annotations

import ast
import builtins
import math
import re
import statistics
from pathlib import Path
from typing import Any

from worlds.trading import strategies
from worlds.trading.strategies import Context, StrategyConfig

PREFIX = "custom:"
NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
MAX_CODE = 20_000
ALLOWED_IMPORTS = {"math", "statistics"}
BANNED_NAMES = {
    "open",
    "exec",
    "eval",
    "compile",
    "__import__",
    "globals",
    "locals",
    "vars",
    "getattr",
    "setattr",
    "delattr",
    "input",
    "breakpoint",
    "help",
    "exit",
    "quit",
    "memoryview",
    "type",
    "object",
    "super",
    "classmethod",
    "staticmethod",
    "property",
}
SAFE_BUILTINS = {
    n: getattr(builtins, n)
    for n in (
        "abs",
        "all",
        "any",
        "bool",
        "dict",
        "enumerate",
        "float",
        "int",
        "len",
        "list",
        "max",
        "min",
        "reversed",
        "round",
        "set",
        "sorted",
        "str",
        "sum",
        "tuple",
        "zip",
        "isinstance",
        "ValueError",
        "ZeroDivisionError",
        "Exception",
        "True",
        "False",
        "None",
    )
    if hasattr(builtins, n)
}
INDICATORS = (
    "bars (each has ts, open, high, low, close, volume), closes, ema9, ema21, ema50, ema50_slope, "
    "ema21_slope, vwap, rsi (14), rsi2, atr (14), chop, vol_ratio (volume vs its 20-bar average), "
    "high20, low20, bb (mid, upper, lower Bollinger bands), bb_width, macd (line, signal), "
    "supertrend (line, direction), gap (today's opening gap, 0.01 = 1%), day_high, day_low. "
    "Indicator lists hold None until warmed up."
)


def _range(*a: int) -> range:
    r = range(*a)
    if len(r) > 100_000:
        raise ValueError("range too big (100,000 steps at most)")
    return r


def check(code: str) -> list[str]:
    """Problems that stop this code from being loaded (an empty list = OK)."""
    if len(code) > MAX_CODE:
        return [f"the file is too big ({MAX_CODE:,} characters at most)"]
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return [f"syntax error on line {e.lineno}: {e.msg}"]
    errs: list[str] = []
    for node in ast.walk(tree):
        line = getattr(node, "lineno", "?")
        if isinstance(node, ast.Import | ast.ImportFrom):
            mods = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
            )
            bad = [m for m in mods if m.split(".")[0] not in ALLOWED_IMPORTS]
            if bad:
                errs.append(
                    f"line {line}: importing {', '.join(bad)} is not allowed "
                    "(only math, statistics)"
                )
        elif isinstance(node, ast.While):
            errs.append(f"line {line}: while loops are not allowed (use a for loop)")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            errs.append(f"line {line}: names starting with _ are not allowed ({node.attr})")
        elif isinstance(node, ast.Name) and (node.id.startswith("_") or node.id in BANNED_NAMES):
            errs.append(f"line {line}: {node.id} is not allowed")
        elif isinstance(
            node, ast.ClassDef | ast.AsyncFunctionDef | ast.Await | ast.Global | ast.Nonlocal
        ):
            errs.append(f"line {line}: {type(node).__name__} is not allowed")
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "signal"]
    if not fns:
        errs.append("the file needs a function: def signal(c, i, p)")
    elif len(fns[0].args.args) != 3:
        errs.append("signal must take exactly three arguments: (c, i, p)")
    return errs


class CustomBot:
    def __init__(self, name: str, code: str) -> None:
        errs = check(code)
        if errs:
            raise ValueError("; ".join(errs))
        env: dict[str, Any] = {
            "__builtins__": {**SAFE_BUILTINS, "range": _range, "__import__": self._importer}
        }
        exec(compile(code, f"<bot {name}>", "exec"), env)  # noqa: S102 - checked above
        self.name = name
        self.title = str(env.get("NAME", name))[:40]
        self.description = str(env.get("DESCRIPTION", ""))[:300]
        params = env.get("PARAMS", {})
        if not isinstance(params, dict) or not all(
            isinstance(k, str) and isinstance(v, int | float) and not isinstance(v, bool)
            for k, v in params.items()
        ):
            raise ValueError("PARAMS must be a dict of names to numbers")
        self.params: dict[str, float] = {k: float(v) for k, v in params.items()}
        self._fn = env["signal"]
        self.errors = 0

    @staticmethod
    def _importer(name: str, *a: Any, **k: Any) -> Any:
        if name == "math":
            return math
        if name == "statistics":
            return statistics
        raise ImportError(name)

    def rule(self, c: Context, i: int, cfg: StrategyConfig) -> tuple[int, str]:
        p = {**self.params, **{k: float(v) for k, v in cfg.params.items() if k in self.params}}
        try:
            out = self._fn(c, i, p)
        except Exception as e:  # noqa: BLE001 - a broken bot says nothing; it never stops trading
            self.errors += 1
            if self.errors <= 3:
                return 0, ""
            raise ValueError(f"custom bot {self.name} keeps failing: {e}") from e
        if not (isinstance(out, tuple) and len(out) == 2 and out[0] in (-1, 0, 1)):
            raise ValueError(f"custom bot {self.name}: signal must return (1, 0 or -1, reason)")
        return int(out[0]), str(out[1])[:200]


class CustomBots:
    """Loads every .py file in <data>/bots into the strategy list as custom:<file name>."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder / "bots"
        self.bots: dict[str, CustomBot] = {}
        self.broken: dict[str, str] = {}

    def load(self) -> None:
        for k in [k for k in strategies.RULES if k.startswith(PREFIX)]:
            del strategies.RULES[k]
        self.bots, self.broken = {}, {}
        if not self.folder.is_dir():
            return
        for f in sorted(self.folder.glob("*.py")):
            name = f.stem.lower()
            if not NAME_RE.fullmatch(name):
                self.broken[f.name] = "file name must be lowercase letters, digits, - or _"
                continue
            try:
                self._add(name, f.read_text(encoding="utf-8"))
            except (ValueError, SyntaxError, TypeError, OSError) as e:
                self.broken[f.name] = str(e)[:300]

    def _add(self, name: str, code: str) -> CustomBot:
        bot = CustomBot(name, code)
        self.bots[name] = bot
        strategies.RULES[PREFIX + name] = (bot.rule, f"Custom: {bot.description or bot.title}")
        return bot

    def save(self, name: str, code: str) -> CustomBot:
        name = name.strip().lower()
        if not NAME_RE.fullmatch(name):
            raise ValueError("bot file name: lowercase letters, digits, - or _ (up to 40)")
        bot = CustomBot(name, code)  # check before writing anything
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / f"{name}.py").write_text(code, encoding="utf-8")
        del bot
        return self._add(name, code)

    def code(self, name: str) -> str:
        f = self.folder / f"{name}.py"
        if not NAME_RE.fullmatch(name) or not f.is_file():
            raise ValueError("no such custom bot")
        return f.read_text(encoding="utf-8")

    def describe(self) -> dict[str, Any]:
        return {
            "folder": str(self.folder),
            "bots": [
                {
                    "name": n,
                    "kind": PREFIX + n,
                    "title": b.title,
                    "description": b.description,
                    "params": b.params,
                }
                for n, b in self.bots.items()
            ],
            "broken": self.broken,
            "indicators": INDICATORS,
            "example": EXAMPLE,
            "ai_prompt": AI_PROMPT,
        }


EXAMPLE = """NAME = "Three green bars"
DESCRIPTION = "Buys after three rising closes above VWAP."
PARAMS = {"bars": 3}


def signal(c, i, p):
    n = int(p["bars"])
    if i < n or c.vwap[i] is None:
        return 0, ""
    rising = all(c.closes[k] > c.closes[k - 1] for k in range(i - n + 1, i + 1))
    if rising and c.closes[i] > c.vwap[i]:
        return 1, f"{n} rising closes above VWAP"
    return 0, ""
"""

AI_PROMPT = f"""Write a trading bot for my bot app as ONE Python file. Rules:
- Define NAME (short title), DESCRIPTION (one sentence), PARAMS (dict of names to numbers) and
  def signal(c, i, p) returning (1, reason) to go long, (-1, reason) to go short, or (0, "").
- `c` has: {INDICATORS}
- Decide using only index i and earlier (never i+1). Check indicator values for None first.
- Only `import math` or `import statistics` are allowed. No while loops, no names starting with _,
  no open/eval/exec/getattr, no classes, no files or network.
- Stops, targets, position size and risk are handled by the app: only return the entry signal.
- Reply with only the Python code, no explanation.
Example:
{EXAMPLE}
The bot I want:"""

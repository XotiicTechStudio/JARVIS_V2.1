"""Everyday tools other assistants have that JARVIS was missing (ideas from the GitHub research,
research/RESEARCH.md section 8; no code copied):

weather     Open-Meteo (free, no key): only the place name the user said is sent
find_files  "that PDF from yesterday": searches the user's own folders by name/type/age,
            read-only, never system folders
read_file   reads a text-like file (or PDF text) the user names, capped in size
clipboard   reads what's on the clipboard (MONITOR: logged)
calculate   safe arithmetic and unit conversions, no eval
"""

from __future__ import annotations

import ast
import math
import operator
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from jarvis.core.permissions import Risk
from jarvis.tools.base import Param, Tool, ToolBox

KINDS = {
    "pdf": (".pdf",), "document": (".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".pdf"),
    "spreadsheet": (".xls", ".xlsx", ".csv", ".ods"), "slides": (".ppt", ".pptx", ".key"),
    "image": (".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".bmp"),
    "video": (".mp4", ".mov", ".mkv", ".avi", ".webm"),
    "audio": (".wav", ".mp3", ".flac", ".aif", ".aiff", ".ogg", ".m4a"),
    "code": (".py", ".js", ".ts", ".lua", ".luau", ".cs", ".cpp", ".c", ".h", ".rs", ".go",
             ".java", ".html", ".css", ".json"),
    "archive": (".zip", ".rar", ".7z", ".tar", ".gz"),
    "3d": (".blend", ".fbx", ".obj", ".glb", ".gltf", ".stl", ".rbxl", ".rbxm"),
    "project": (".als", ".flp", ".rpp", ".logicx", ".ptx"),
}
TEXT = {".txt", ".md", ".csv", ".json", ".log", ".ini", ".cfg", ".toml", ".yaml", ".yml",
        ".xml", ".html", ".css", *KINDS["code"]}
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "AppData", "$Recycle.Bin",
             "Windows", "Program Files", "Program Files (x86)", "ProgramData", "Library",
             ".cache", "site-packages", "System Volume Information"}
MAX_SCAN = 200_000
AGES = {"today": 1, "yesterday": 2, "week": 7, "month": 31, "year": 366}


def search_roots(extra: list[Path] | None = None) -> list[Path]:
    home = Path.home()
    roots = [home / n for n in ("Desktop", "Documents", "Downloads", "Pictures", "Videos",
                                "Music", "OneDrive")]
    roots += list(extra or [])
    out, seen = [], set()
    for r in roots:
        if r.exists() and str(r).lower() not in seen:
            seen.add(str(r).lower())
            out.append(r)
    return out


def find_files(words: str, kind: str = "", age: str = "", roots: list[Path] | None = None,
               limit: int = 15) -> list[Path]:
    exts = KINDS.get(kind.lower(), ())
    days = AGES.get(age.lower())
    since = time.time() - days * 86400 if days else 0.0
    terms = [w for w in words.lower().split() if w]
    hits: list[tuple[float, Path]] = []
    scanned = 0
    for root in roots if roots is not None else search_roots():
        for dirpath, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for fn in files:
                scanned += 1
                if scanned > MAX_SCAN:
                    break
                low = fn.lower()
                if exts and not low.endswith(exts):
                    continue
                if terms and not all(t in low for t in terms):
                    continue
                p = Path(dirpath) / fn
                try:
                    m = p.stat().st_mtime
                except OSError:
                    continue
                if m >= since:
                    hits.append((m, p))
    hits.sort(key=lambda h: -h[0])
    return [p for _, p in hits[:limit]]


def read_text(path: Path, max_chars: int = 12_000) -> str:
    if not path.is_file():
        raise ValueError(f"there's no file at {path}")
    ext = path.suffix.lower()
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as e:
            raise ValueError("reading PDFs needs the pypdf package") from e
        text = "\n".join((pg.extract_text() or "") for pg in PdfReader(str(path)).pages[:30])
    elif ext == ".docx":
        import re
        import zipfile

        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        text = re.sub(r"<[^>]+>", "", xml.replace("</w:p>", "\n"))
    elif ext in TEXT or path.stat().st_size < 200_000:
        raw = path.read_bytes()[: max_chars * 4]
        if b"\0" in raw[:4000]:
            raise ValueError(f"{path.name} isn't a text file")
        text = raw.decode("utf-8", "replace")
    else:
        raise ValueError(f"{path.name} isn't a text file")
    if len(text) > max_chars:
        text = text[:max_chars] + f"\n[... cut at {max_chars} characters]"
    return text


# --- calculator: arithmetic on an AST, never eval --------------------------------------------
_OPS: dict[type, Callable[..., Any]] = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
    ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
}
_FUNCS: dict[str, Callable[..., float]] = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan, "log": math.log,
    "log10": math.log10, "exp": math.exp, "abs": abs, "round": round, "floor": math.floor,
    "ceil": math.ceil,
}
_NAMES = {"pi": math.pi, "e": math.e}


def calculate(expr: str) -> float:
    expr = expr.replace("^", "**").replace("×", "*").replace("÷", "/").replace(",", "")
    if len(expr) > 200:
        raise ValueError("that's too long")

    def ev(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and abs(b) > 1000:
                raise ValueError("exponent too big")
            return float(_OPS[type(n.op)](a, b))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return float(_OPS[type(n.op)](ev(n.operand)))
        if isinstance(n, ast.Name) and n.id in _NAMES:
            return _NAMES[n.id]
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS
                and not n.keywords):
            return float(_FUNCS[n.func.id](*[ev(a) for a in n.args]))
        raise ValueError("only numbers, + - * / ^ %, brackets and sqrt/sin/cos/log... work")

    return ev(ast.parse(expr.strip(), mode="eval"))


UNITS: dict[str, tuple[str, float]] = {  # unit -> (dimension, factor to the base unit)
    "mm": ("len", 0.001), "cm": ("len", 0.01), "m": ("len", 1), "km": ("len", 1000),
    "in": ("len", 0.0254), "inch": ("len", 0.0254), "inches": ("len", 0.0254),
    "ft": ("len", 0.3048), "feet": ("len", 0.3048), "foot": ("len", 0.3048),
    "yd": ("len", 0.9144), "mi": ("len", 1609.344), "mile": ("len", 1609.344),
    "miles": ("len", 1609.344),
    "g": ("mass", 0.001), "kg": ("mass", 1), "lb": ("mass", 0.45359237),
    "lbs": ("mass", 0.45359237), "oz": ("mass", 0.028349523125), "stone": ("mass", 6.35029318),
    "ml": ("vol", 0.001), "l": ("vol", 1), "liter": ("vol", 1), "litre": ("vol", 1),
    "gal": ("vol", 3.785411784), "gallon": ("vol", 3.785411784), "cup": ("vol", 0.2365882365),
    "s": ("time", 1), "sec": ("time", 1), "min": ("time", 60), "h": ("time", 3600),
    "hour": ("time", 3600), "day": ("time", 86400), "week": ("time", 604800),
    "kb": ("data", 1e3), "mb": ("data", 1e6), "gb": ("data", 1e9), "tb": ("data", 1e12),
    "kmh": ("speed", 1 / 3.6), "km/h": ("speed", 1 / 3.6), "mph": ("speed", 0.44704),
    "m/s": ("speed", 1),
}


def convert(value: float, src: str, dst: str) -> float:
    s, d = src.lower().rstrip("."), dst.lower().rstrip(".")
    temps = {"c", "f", "k", "celsius", "fahrenheit", "kelvin"}
    if s in temps and d in temps:
        c = {"c": value, "celsius": value, "f": (value - 32) * 5 / 9,
             "fahrenheit": (value - 32) * 5 / 9, "k": value - 273.15,
             "kelvin": value - 273.15}[s]
        return {"c": c, "celsius": c, "f": c * 9 / 5 + 32, "fahrenheit": c * 9 / 5 + 32,
                "k": c + 273.15, "kelvin": c + 273.15}[d]
    if s not in UNITS or d not in UNITS:
        raise ValueError(f"I don't know the unit {s if s not in UNITS else d}")
    if UNITS[s][0] != UNITS[d][0]:
        raise ValueError(f"{src} and {dst} measure different things")
    return value * UNITS[s][1] / UNITS[d][1]


WMO = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "fog",
       48: "freezing fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
       61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
       71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "showers",
       81: "showers", 82: "heavy showers", 85: "snow showers", 86: "snow showers",
       95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail"}


async def weather(place: str, client: httpx.AsyncClient | None = None,
                  fahrenheit: bool = True) -> str:
    own = client is None
    c = client or httpx.AsyncClient(timeout=12)
    try:
        g = (await c.get("https://geocoding-api.open-meteo.com/v1/search",
                         params={"name": place, "count": 1})).json()
        if not g.get("results"):
            return f"I couldn't find a place called {place!r}."
        loc = g["results"][0]
        unit = "fahrenheit" if fahrenheit else "celsius"
        w = (await c.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": loc["latitude"], "longitude": loc["longitude"],
            "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,"
                       "relative_humidity_2m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
                     "weather_code",
            "temperature_unit": unit, "wind_speed_unit": "mph" if fahrenheit else "kmh",
            "timezone": "auto", "forecast_days": 3})).json()
    finally:
        if own:
            await c.aclose()
    deg = "°F" if fahrenheit else "°C"
    cur, day = w["current"], w["daily"]
    where = ", ".join(x for x in (loc.get("name"), loc.get("admin1"), loc.get("country")) if x)
    lines = [f"{where} now: {cur['temperature_2m']:.0f}{deg} (feels "
             f"{cur['apparent_temperature']:.0f}{deg}), "
             f"{WMO.get(int(cur['weather_code']), 'unknown sky')}, wind "
             f"{cur['wind_speed_10m']:.0f} {'mph' if fahrenheit else 'km/h'}, humidity "
             f"{cur['relative_humidity_2m']:.0f}%"]
    for i, name in enumerate(("Today", "Tomorrow", "Next day")[: len(day["time"])]):
        lines.append(f"{name}: {day['temperature_2m_min'][i]:.0f}-"
                     f"{day['temperature_2m_max'][i]:.0f}{deg}, "
                     f"{WMO.get(int(day['weather_code'][i]), '?')}, rain chance "
                     f"{day['precipitation_probability_max'][i] or 0}%")
    return "\n".join(lines) + "\n(Open-Meteo forecast)"


def read_clipboard() -> str:
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance()
    if app is None:
        raise ValueError("the clipboard isn't available here")
    return QGuiApplication.clipboard().text()  # type: ignore[attr-defined]


def install(box: ToolBox, clipboard: Callable[[], str] = read_clipboard) -> None:
    async def weather_tool(a: dict[str, Any]) -> str:
        place = str(a.get("place") or "").strip()
        if not place:
            return "Which city or town?"
        try:
            return await weather(place, fahrenheit=str(a.get("units") or "f") != "c")
        except (httpx.HTTPError, KeyError, ValueError) as e:
            return f"The weather service didn't answer ({type(e).__name__})."

    async def find_tool(a: dict[str, Any]) -> str:
        import asyncio

        found = await asyncio.to_thread(find_files, str(a.get("words") or ""),
                                        str(a.get("kind") or ""), str(a.get("age") or ""))
        if not found:
            return "No file in your Desktop/Documents/Downloads/Pictures/Videos/Music matches."
        return "Newest first:\n" + "\n".join(
            f"- {p.name} ({time.strftime('%b %d %H:%M', time.localtime(p.stat().st_mtime))})"
            f"\n   {p}" for p in found)

    async def read_tool(a: dict[str, Any]) -> str:
        p = Path(str(a.get("path") or "").strip().strip('"')).expanduser()
        try:
            return f"{p.name}:\n" + read_text(p)
        except (OSError, ValueError, KeyError) as e:
            return f"Can't read it: {e}"

    async def clip_tool(a: dict[str, Any]) -> str:
        try:
            text = clipboard()
        except Exception as e:  # noqa: BLE001 - no clipboard: say so
            return f"Can't read the clipboard ({e})."
        if not text:
            return "The clipboard has no text."
        return "Clipboard:\n" + (text[:6000] + ("\n[... cut]" if len(text) > 6000 else ""))

    async def calc_tool(a: dict[str, Any]) -> str:
        try:
            if a.get("from_unit") and a.get("to_unit"):
                v = calculate(str(a.get("expression") or "1"))
                r = convert(v, str(a["from_unit"]), str(a["to_unit"]))
                return f"{v:g} {a['from_unit']} = {r:.6g} {a['to_unit']}"
            return f"{a.get('expression')} = {calculate(str(a.get('expression') or '')):.10g}"
        except (ValueError, ZeroDivisionError, OverflowError, SyntaxError, TypeError) as e:
            return f"Can't work that out: {e}"

    box.add(Tool("weather", "Current weather and the next 3 days for a place.", Risk.SAFE,
                 weather_tool, {"place": Param("string", "City or town", max_len=80),
                                "units": Param("string", "f or c", enum=("f", "c"))},
                 ("place",), summary=lambda a: f"Weather in {a.get('place')}"))
    box.add(Tool("find_files", "Find the user's files by words in the name, kind and age "
                 "('that PDF from yesterday', 'my resume', 'videos this week'). Searches "
                 "Desktop, Documents, Downloads, Pictures, Videos, Music, OneDrive; newest first.",
                 Risk.SAFE, find_tool,
                 {"words": Param("string", "Words in the file name", max_len=100),
                  "kind": Param("string", "File kind", enum=tuple(KINDS)),
                  "age": Param("string", "Changed within", enum=tuple(AGES))},
                 (), summary=lambda a: f"Find files: {a.get('words', '')} {a.get('kind', '')}"))
    box.add(Tool("read_file", "Read a text file, document (docx) or PDF the user points to, "
                 "to summarise or answer questions about it.", Risk.MONITOR, read_tool,
                 {"path": Param("string", "Full path of the file", max_len=500)},
                 ("path",), summary=lambda a: f"Read {a.get('path')}"))
    box.add(Tool("read_clipboard", "Read the text the user has copied.", Risk.MONITOR,
                 clip_tool, {}, (), summary=lambda a: "Read the clipboard"))
    box.add(Tool("calculate", "Exact maths and unit conversions (no guessing): "
                 "expression like '(12.5*3)^2/7' or a value with from_unit/to_unit "
                 "(km, mi, ft, kg, lb, C, F, gal, l, gb, mph...).", Risk.SAFE, calc_tool,
                 {"expression": Param("string", "The maths, or the value to convert",
                                      max_len=200),
                  "from_unit": Param("string", "Unit to convert from", max_len=12),
                  "to_unit": Param("string", "Unit to convert to", max_len=12)},
                 ("expression",), summary=lambda a: f"Calculate {a.get('expression')}"))

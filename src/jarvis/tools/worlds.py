"""Stock World (NEXORA) for JARVIS: read-only.

NEXORA is the user's own separate paper-trading app. JARVIS only reads it on 127.0.0.1 (the
address and token NEXORA writes to %LOCALAPPDATA%\\NEXORA\\service.json) and can open its
windows. JARVIS never sends orders, starts or stops bots, or changes broker settings: there is
no tool for that on purpose.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import webbrowser
from pathlib import Path
from typing import Any

import httpx

from jarvis.core.permissions import Risk
from jarvis.tools.base import Param, Tool, ToolBox


class _Eastern(dt.tzinfo):
    """US Eastern time by the US rule (2nd Sunday of March to 1st Sunday of November).
    Windows Python has no tz database, so this is done by hand, as NEXORA does."""

    @staticmethod
    def _dst_bounds(year: int) -> tuple[dt.datetime, dt.datetime]:
        march = dt.datetime(year, 3, 8)
        start = march + dt.timedelta(days=(6 - march.weekday()) % 7, hours=2)
        nov = dt.datetime(year, 11, 1)
        end = nov + dt.timedelta(days=(6 - nov.weekday()) % 7, hours=1)   # 2:00 EDT = 1:00 EST
        return start, end

    def utcoffset(self, d: dt.datetime | None) -> dt.timedelta:
        return dt.timedelta(hours=-4) if self.dst(d) else dt.timedelta(hours=-5)

    def dst(self, d: dt.datetime | None) -> dt.timedelta:
        if d is None:
            return dt.timedelta(0)
        start, end = self._dst_bounds(d.year)
        naive = d.replace(tzinfo=None)
        return dt.timedelta(hours=1) if start <= naive < end else dt.timedelta(0)

    def tzname(self, d: dt.datetime | None) -> str:
        return "EDT" if self.dst(d) else "EST"

    def fromutc(self, d: dt.datetime) -> dt.datetime:  # type: ignore[override]
        naive = d.replace(tzinfo=None)
        start, end = self._dst_bounds(naive.year)
        summer = start + dt.timedelta(hours=5) <= naive < end + dt.timedelta(hours=4)
        return (naive + dt.timedelta(hours=-4 if summer else -5)).replace(tzinfo=self)


NY = _Eastern()


def data_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "NEXORA"


def installed_exe() -> Path | None:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    p = base / "Programs" / "NexoraGlobe" / "NEXORA.exe"
    return p if p.is_file() else None


def service(folder: Path | None = None) -> tuple[str, str] | None:
    """(base url, token) of a running NEXORA, from its service.json; only 127.0.0.1."""
    try:
        info = json.loads(((folder or data_dir()) / "service.json").read_text(encoding="utf-8"))
        port, token = int(info["port"]), str(info["token"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not (0 < port < 65536) or not token.isalnum():
        return None
    return f"http://127.0.0.1:{port}", token


def market_hours(now: dt.datetime | None = None) -> str:
    """NYSE 9:30-16:00 New York time, said in this PC's own time zone (weekends skipped)."""
    now = (now or dt.datetime.now(dt.UTC)).astimezone(NY)
    for i in range(8):
        day = (now + dt.timedelta(days=i)).date()
        if day.weekday() >= 5:
            continue
        open_ = dt.datetime.combine(day, dt.time(9, 30), NY)
        close = dt.datetime.combine(day, dt.time(16, 0), NY)
        if now >= close:
            continue
        # said in this PC's own clock (its own daylight saving), and "today"/"tomorrow" by its date
        lo, lc, ln = open_.astimezone(), close.astimezone(), now.astimezone()
        fmt = lambda t: t.strftime("%I:%M %p").lstrip("0")  # noqa: E731
        zone = lo.tzname() or "your time"
        if now >= open_:
            mins = int((close - now).total_seconds() // 60)
            return (f"The market is open; it closes at {fmt(lc)} {zone} "
                    f"(in {mins // 60}h {mins % 60}m).")
        mins = int((open_ - now).total_seconds() // 60)
        gap = (lo.date() - ln.date()).days
        when = "today" if gap == 0 else "tomorrow" if gap == 1 else lo.strftime("%A")
        return (f"The market opens {when} at {fmt(lo)} and closes at {fmt(lc)} {zone} "
                f"(opens in {mins // 60}h {mins % 60}m). Holidays are not counted here.")
    return "Market hours unknown."


def _money(v: float) -> str:
    return f"{'+' if v >= 0 else '-'}${abs(v):.2f}"


def today_text(wl: dict[str, Any]) -> str:
    rows = wl.get("symbols") or []
    if not rows:
        return "No watchlist bots are running in NEXORA."
    lines = [f"Paper money only. Today's watchlist total: {_money(float(wl.get('net') or 0))}."]
    for r in rows:
        held = ", holding" if r.get("holding") else ""
        state = "running" if r.get("running") else "stopped"
        lines.append(f"- {r.get('symbol')}: {state}, {r.get('trades', 0)} trades, "
                     f"{_money(float(r.get('net') or 0))}{held}. {str(r.get('note') or '')[:120]}")
    return "\n".join(lines)


def past_text(h: dict[str, Any], days: int = 5) -> str:
    out = []
    for d in (h.get("days") or [])[:days]:
        best = sorted((s for s in d.get("symbols") or [] if s.get("net", 0) >= 0.005),
                      key=lambda s: s.get("net", 0), reverse=True)
        top = ", ".join(f"{s['symbol']} {_money(s['net'])}" for s in best[:3])
        out.append(f"- {d['day']}: {_money(float(d['net']))} on closed trades, {d['trades']} sells"
                   + (" (some positions were still open)" if d.get("open") else "")
                   + (f". Best: {top}" if top else ""))
    return "Past paper days:\n" + "\n".join(out) if out else "No finished paper days yet."


def install(box: ToolBox) -> None:
    async def get(path: str) -> dict[str, Any] | None:
        svc = service()
        if svc is None:
            return None
        base, token = svc
        async with httpx.AsyncClient(timeout=8) as c:
            r = await c.get(base + path, headers={"X-Nexora": token})
            r.raise_for_status()
            return r.json()

    async def stock_world(a: dict[str, Any]) -> str:
        what = str(a.get("what") or "today")
        hours = market_hours()
        if what == "market_hours":
            return hours
        if what in ("open_app", "open_charts"):
            svc = service()
            if what == "open_charts" and svc:
                webbrowser.open(f"{svc[0]}/charts.html#{svc[1]}")
                return "Opened NEXORA's All charts screen."
            exe = installed_exe()
            if exe is None:
                return "NEXORA isn't installed (expected in AppData\\Local\\Programs\\NexoraGlobe)."
            subprocess.Popen([str(exe)], cwd=str(exe.parent))  # noqa: S603 - the user's own installed app
            return "Opening NEXORA." + (
                "" if svc else " It wasn't running; it starts its paper bots by itself.")
        try:
            if what == "past_days":
                h = await get("/api/history")
                if h is None:
                    return "NEXORA isn't running, so I can't read its results."
                return past_text(h)
            wl = await get("/api/watchlist")
        except (httpx.HTTPError, ValueError) as e:
            return f"NEXORA didn't answer ({type(e).__name__}). It may be starting or closed."
        if wl is None:
            return "NEXORA isn't running. " + hours
        return hours + "\n" + today_text(wl)

    box.add(Tool(
        "stock_world",
        "Read the Stock World (NEXORA, the user's paper-trading app): today's bots and results per "
        "symbol, past days' results, market open/close in the user's time, or open NEXORA / its "
        "All charts screen. Read-only: it cannot trade, start or stop bots, or change settings.",
        Risk.SAFE, stock_world,
        {"what": Param("string", "What to read or open", enum=(
            "today", "past_days", "market_hours", "open_app", "open_charts"))}))

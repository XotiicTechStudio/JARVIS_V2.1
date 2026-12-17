"""The AnkerMake M5 through ankerctl (open source, GPL-3.0, its own Python environment in
JARVIS Files/Tools). The eufyMake-aware fork (Django1982, in Tools/ankerctl-eufy) is used when it
is there, else the original (Tools/ankerctl). Connecting imports the sign-in that eufyMake Studio
3D keeps on this PC (or the old AnkerMake slicer's login.json); JARVIS never reads, shows or
stores the Anker password or token itself: only ankerctl opens that file.

The printer keeps only ONE uploaded file: a new upload replaces the old one.
"""

from __future__ import annotations

import asyncio
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from jarvis.making.slicer import tools_dir

TIMEOUT_S = 300.0
ANSI = re.compile(r"\x1b\[[0-9;]*m")


class PrinterError(RuntimeError):
    pass


# eufyMake Studio keeps its sign-in in its WebView storage; these words mark the right file
SIGNIN_MARKERS = (b"userinfo", b"vms-userinfo")


def ankerctl_dir() -> Path:
    env = os.environ.get("JARVIS_ANKERCTL")
    if env:
        return Path(env)
    fork = tools_dir() / "ankerctl-eufy"
    return fork if (fork / "ankerctl.py").is_file() else tools_dir() / "ankerctl"


def eufymake_signin() -> Path | None:
    """The newest eufyMake Studio storage file that holds a sign-in (checked for the marker
    only; its contents are never shown or kept)."""
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    for prof in ("eufyMake Studio 3D Profile", "eufyMake Studio Profile"):
        d = local / prof / "EBWebView" / "Default" / "Local Storage" / "leveldb"
        if not d.is_dir():
            continue
        files = sorted((f for f in d.iterdir() if f.suffix.lower() in (".ldb", ".log")),
                       key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files:
            try:
                blob = f.read_bytes()
            except OSError:
                continue
            if any(m in blob for m in SIGNIN_MARKERS):
                return f
    return None


def _python(d: Path) -> Path:
    win = d / ".venv" / "Scripts" / "python.exe"
    return win if win.is_file() else d / ".venv" / "bin" / "python"


def installed() -> bool:
    d = ankerctl_dir()
    return (d / "ankerctl.py").is_file() and _python(d).is_file()


async def run(*args: str, timeout: float = TIMEOUT_S) -> str:
    """Runs one ankerctl command; returns its output without colour codes."""
    d = ankerctl_dir()
    if not installed():
        raise PrinterError("ankerctl isn't installed in JARVIS Files/Tools/ankerctl")
    proc = await asyncio.create_subprocess_exec(
        str(_python(d)), "ankerctl.py", *args, cwd=str(d), stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT, env={**os.environ, "NO_COLOR": "1"})
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except TimeoutError:
        proc.kill()
        raise PrinterError(f"the printer didn't answer within {int(timeout)} s") from None
    text = ANSI.sub("", out.decode("utf-8", "replace")).strip()
    if proc.returncode != 0:
        raise PrinterError(last_error(text) or f"ankerctl stopped (code {proc.returncode})")
    return text


def last_error(text: str) -> str:
    """ankerctl's own error lines ([E] or [!])."""
    bad = [ln.split("]", 1)[1].strip() for ln in text.splitlines()
           if re.match(r"\s*\[[E!]\]", ln)]
    return bad[-1] if bad else ""


_MSG = re.compile(r"\[\s*(\d+)\]\s+\S+\s+(\{.*?\})", re.S)
LIVE_S = 15.0  # the M5 reports every few seconds while it prints


def parse_monitor(text: str) -> dict[int, dict[str, Any]]:
    """The newest message of each kind from `ankerctl mqtt monitor` output (wrapped lines OK)."""
    import ast

    out: dict[int, dict[str, Any]] = {}
    for kind, body in _MSG.findall(ANSI.sub("", text)):
        try:
            d = ast.literal_eval(" ".join(body.split()))
        except (ValueError, SyntaxError):
            continue
        if isinstance(d, dict):
            out[int(kind)] = d
    return out


def _clock(seconds: int) -> str:
    h, m = divmod(max(0, seconds) // 60, 60)
    return f"{h} h {m} min" if h else f"{m} min"


def live_text(msgs: dict[int, dict[str, Any]], now: datetime | None = None) -> str:
    """What the M5 is doing, in plain words, from its own status messages."""
    job = msgs.get(1001)
    temps = []
    for kind, what in ((1003, "nozzle"), (1004, "bed")):
        t = msgs.get(kind) or {}
        if isinstance(t.get("currentTemp"), int):
            cur, tgt = t["currentTemp"] / 100, (t.get("targetTemp") or 0) / 100
            temps.append(f"{what} {cur:.0f} °C" + (f" (target {tgt:.0f})" if tgt else ""))
    heat = ("; " + ", ".join(temps)) if temps else ""
    if not job:
        return ("The M5 is online but not printing anything right now" + heat + "."
                if msgs else "The M5 didn't report anything (it may be off or asleep).")
    raw = int(job.get("progress") or 0)
    pct = raw / 100 if raw > 100 else float(raw)
    left = int(job.get("time") or 0)
    name = str(job.get("name") or "a file").removesuffix(".gcode")
    done_at = (now or datetime.now()) + timedelta(seconds=left)
    used = job.get("filamentUsed")
    unit = job.get("filamentUnit") or "g"
    parts = [f"The M5 is printing \"{name}\": {pct:.1f}% done, about {_clock(left)} left "
             f"(done around {done_at.strftime('%I:%M %p').lstrip('0')})"]
    if isinstance(used, (int, float)) and used:
        parts.append(f"{used} {unit} of filament so far")
    return ", ".join(parts) + heat + "."


async def live_status(seconds: float = LIVE_S) -> str:
    """Listens to the printer's own status messages for a few seconds (read-only)."""
    d = ankerctl_dir()
    if not installed():
        raise PrinterError("ankerctl isn't installed in JARVIS Files/Tools/ankerctl")
    proc = await asyncio.create_subprocess_exec(
        str(_python(d)), "ankerctl.py", "mqtt", "monitor", cwd=str(d),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        env={**os.environ, "NO_COLOR": "1"})
    text = ""
    loop = asyncio.get_running_loop()
    end = loop.time() + seconds
    try:
        assert proc.stdout is not None
        while (left := end - loop.time()) > 0:
            try:
                chunk = await asyncio.wait_for(proc.stdout.read(4096), left)
            except TimeoutError:
                break
            if not chunk:
                break
            text += chunk.decode("utf-8", "replace")
            got = parse_monitor(text)
            if 1001 in got and 1003 in got and 1004 in got:
                break
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    err = last_error(ANSI.sub("", text))
    msgs = parse_monitor(text)
    if not msgs and err:
        raise PrinterError(err)
    return live_text(msgs)


async def status() -> str:
    """Whether a printer is set up (from ankerctl's saved config), in plain words."""
    text = await run("config", "show", timeout=60)
    err = last_error(text)
    if "No printers configured" in text or err:
        return ("No printer set up yet. Install the AnkerMake app/slicer, sign in there once, "
                "then ask JARVIS to connect the printer.")
    names = re.findall(r"(?im)^\s*name\s*[:=]\s*(.+)$", text)
    return "Printer set up" + (f": {', '.join(names[:3])}" if names else "") + "."


async def connect() -> str:
    """Imports the eufyMake Studio (or old AnkerMake) sign-in and the printer list."""
    cache = eufymake_signin()
    args = ["config", "import"] + ([str(cache)] if cache else [])
    try:
        text = await run(*args, timeout=120)
    except PrinterError as e:
        raise PrinterError(f"{e} (open eufyMake Studio 3D on this PC and sign in, then try "
                           "again)") from None
    err = last_error(text)
    if err or "Finished import" not in text:
        raise PrinterError((err or "the import didn't finish") +
                           " (open eufyMake Studio 3D on this PC and sign in, then try again)")
    n = len(re.findall(r"Adding printer", text))
    return (f"Connected: imported your eufyMake sign-in and {n} printer"
            f"{'' if n == 1 else 's'}.")


async def send(gcode: Path, start: bool = True) -> str:
    """Uploads the G-code to the M5 and (if start) begins printing."""
    if gcode.suffix.lower() != ".gcode" or not gcode.is_file():
        raise PrinterError("that isn't a G-code file JARVIS made")
    args = ["pppp", "print-file"] + ([] if start else ["--no-act"]) + [str(gcode)]
    text = await run(*args)
    err = last_error(text)
    if err:
        raise PrinterError(err)
    return ("Sent to the M5 and printing started." if start
            else "Uploaded to the M5 (not started).")

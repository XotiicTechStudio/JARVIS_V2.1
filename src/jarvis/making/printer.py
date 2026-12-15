"""The AnkerMake M5 through ankerctl (open source, GPL-3.0, JARVIS Files/Tools/ankerctl, its own
Python environment). ankerctl signs in with the login file the AnkerMake slicer/app saves
(`config import`); JARVIS never sees or stores the Anker password.

The printer keeps only ONE uploaded file: a new upload replaces the old one.
"""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path

from jarvis.making.slicer import tools_dir

TIMEOUT_S = 300.0
ANSI = re.compile(r"\x1b\[[0-9;]*m")


class PrinterError(RuntimeError):
    pass


def ankerctl_dir() -> Path:
    return Path(os.environ.get("JARVIS_ANKERCTL") or tools_dir() / "ankerctl")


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


async def status() -> str:
    """Whether a printer is set up (from ankerctl's saved config), in plain words."""
    text = await run("config", "show", timeout=60)
    err = last_error(text)
    if "No printers configured" in text or err:
        return ("No printer set up yet. Install the AnkerMake app/slicer, sign in there once, "
                "then ask JARVIS to connect the printer.")
    names = re.findall(r"(?im)^\s*(?:name|printer)\s*[:=]\s*(.+)$", text)
    return "Printer set up" + (f": {', '.join(names[:3])}" if names else "") + "."


async def connect() -> str:
    """Imports the AnkerMake sign-in (login.json) into ankerctl."""
    text = await run("config", "import", timeout=120)
    err = last_error(text)
    if err:
        raise PrinterError(err + " (sign in to the AnkerMake app/slicer on this PC first)")
    return "Connected: ankerctl imported the AnkerMake sign-in and printer list."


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

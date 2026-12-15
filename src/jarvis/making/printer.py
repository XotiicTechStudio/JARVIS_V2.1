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
from pathlib import Path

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

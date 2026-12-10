"""Real screenshots of the web pages JARVIS reads, for the live view. Uses a browser that is
already installed (Edge or Chrome, run headless, in a throw-away profile); nothing is
downloaded. Only public http(s) addresses (the same check as read_webpage)."""

from __future__ import annotations

import asyncio
import base64
import os
import shutil
import sys
import tempfile
from pathlib import Path

TIMEOUT_S = 25.0


def find_browser() -> str | None:
    cands: list[str] = []
    if sys.platform == "win32":
        for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""),
                     os.environ.get("LOCALAPPDATA", "")):
            if base:
                cands += [rf"{base}\Microsoft\Edge\Application\msedge.exe",
                          rf"{base}\Google\Chrome\Application\chrome.exe"]
    elif sys.platform == "darwin":
        cands += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                  "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    else:
        cands += [shutil.which(n) or "" for n in ("google-chrome", "chromium", "chromium-browser",
                                                   "microsoft-edge")]
    return next((c for c in cands if c and Path(c).is_file()), None)


async def shot(url: str, width: int = 1280, height: int = 800) -> str | None:
    """A PNG of the page as a data: URL, or None (no browser, timeout, error)."""
    from jarvis.tools.web import public_url

    try:
        url = public_url(url)
    except Exception:
        return None
    exe = find_browser()
    if exe is None:
        return None
    with tempfile.TemporaryDirectory(prefix="jarvis-shot-", ignore_cleanup_errors=True) as tmp:
        out = Path(tmp) / "page.png"
        args = [exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--mute-audio",
                "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                f"--user-data-dir={Path(tmp) / 'profile'}", f"--window-size={width},{height}",
                f"--screenshot={out}", "--virtual-time-budget=6000", url]
        try:
            proc = await asyncio.create_subprocess_exec(
                *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            try:
                await asyncio.wait_for(proc.wait(), TIMEOUT_S)
            except TimeoutError:
                proc.kill()
                return None
        except OSError:
            return None
        # Edge's launcher can exit before the browser has written the picture: wait for it
        loop = asyncio.get_running_loop()
        end = loop.time() + TIMEOUT_S
        last = -1
        while loop.time() < end:
            size = out.stat().st_size if out.is_file() else -1
            if size > 1000 and size == last:
                break
            last = size
            await asyncio.sleep(0.4)
        if not out.is_file() or out.stat().st_size < 1000:
            return None
        return "data:image/png;base64," + base64.b64encode(out.read_bytes()).decode()

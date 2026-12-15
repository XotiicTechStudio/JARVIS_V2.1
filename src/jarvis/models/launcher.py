"""Start a locally installed Ollama: the Setup button, or by itself when JARVIS needs it and
it's down (start-up, or the user talking to him). JARVIS never stops it."""

from __future__ import annotations

import subprocess  # noqa: S404 (fixed executable path, no shell, no user input)
import sys
from pathlib import Path


def start_ollama(exe: Path) -> None:
    """Prefer the Ollama tray app next to ollama.exe; fall back to `ollama serve`."""
    if sys.platform == "darwin":
        bundle = next((p for p in exe.parents if p.suffix == ".app"), None)
        if bundle is not None:  # the Ollama menu-bar app starts the server itself
            subprocess.Popen(["open", "-a", str(bundle)], close_fds=True)  # noqa: S603, S607
            return
    app = exe.with_name("ollama app.exe")
    args = [str(app)] if app.exists() else [str(exe), "serve"]
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
    subprocess.Popen(args, creationflags=flags, close_fds=True)  # noqa: S603

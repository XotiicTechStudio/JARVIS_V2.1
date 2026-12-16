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
    if sys.platform == "win32":
        # Started through `cmd /c start`, which exits at once: Ollama then belongs to nobody, so
        # closing JARVIS (even force-stopping its engine) can never close Ollama with it.
        flags = subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
        subprocess.Popen(["cmd.exe", "/d", "/c", "start", "", "/b", *args],  # noqa: S603, S607
                         creationflags=flags, close_fds=True)
        return
    subprocess.Popen(args, close_fds=True, start_new_session=True)  # noqa: S603

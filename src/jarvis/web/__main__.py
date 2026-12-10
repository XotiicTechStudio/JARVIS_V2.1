"""Starts JARVIS with the web command center.

    python -m jarvis.web              # native window (pywebview) if installed, else the browser
    python -m jarvis.web --browser    # always the default browser
    python -m jarvis.web --no-open    # just print the link

This is the entry point of the macOS .app and the Linux AppImage."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import logging
import os
import sys
import threading
import webbrowser
from typing import Any

from jarvis.web.server import WebServer

log = logging.getLogger("jarvis.web")


def _run_server(server: WebServer, ready: threading.Event, stop: threading.Event,
                errors: list[BaseException]) -> None:
    async def main() -> None:
        try:
            await server.start()
        except BaseException as exc:  # noqa: BLE001 (shown to the user by the main thread)
            errors.append(exc)
            ready.set()
            return
        ready.set()
        while not stop.is_set():
            await asyncio.sleep(0.25)
        await server.stop()

    asyncio.run(main())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="jarvis", description="J.A.R.V.I.S. command center")
    ap.add_argument("--browser", action="store_true", help="open in the default browser")
    ap.add_argument("--dock", action="store_true", help="also show the floating dock window "
                    "(always on with the Mac app)")
    ap.add_argument("--no-open", action="store_true", help="only print the link")
    ap.add_argument("--port", type=int, default=int(os.environ.get("JARVIS_WEB_PORT", "0")),
                    help="port on 127.0.0.1 (default: any free one)")
    args = ap.parse_args(argv)
    if not 0 <= args.port <= 65535:
        ap.error("port must be 0-65535")

    server = WebServer(port=args.port)
    ready, stop = threading.Event(), threading.Event()
    errors: list[BaseException] = []
    worker = threading.Thread(target=_run_server, args=(server, ready, stop, errors),
                              name="jarvis-engine", daemon=True)
    worker.start()
    ready.wait()
    if errors:
        print(f"JARVIS could not start: {errors[0]}", file=sys.stderr)
        return 1
    url = server.launch_url
    print(f"J.A.R.V.I.S. is running: {server.origin} (open it from this window's link)",
          file=sys.stderr)
    try:
        if args.no_open:
            print(url, flush=True)
            worker.join()
        elif not args.browser and _native_window(url, dock=args.dock or sys.platform == "darwin"):
            pass  # returns when the window is closed
        else:
            webbrowser.open(url)
            print("Press Ctrl+C here to stop JARVIS.", file=sys.stderr)
            worker.join()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        worker.join(timeout=20)
    return 0


DOCK_PAGES = frozenset({"home", "chat", "approvals", "memory", "discord", "assistant", "system",
                        "setup"})


class DockBridge:
    """What the dock page may ask the app for: show a page in the main window, hide or show
    the dock. Page names are checked against a fixed list; nothing else is exposed."""

    def __init__(self) -> None:
        self.main: Any = None
        self.dock: Any = None

    def open_page(self, name: str) -> bool:
        if name not in DOCK_PAGES or self.main is None:
            return False
        self.main.evaluate_js(f"show({json.dumps(name)})")
        self.main.restore()
        self.main.show()
        return True

    def hide_dock(self) -> bool:
        if self.dock is not None:
            self.dock.hide()
        return True

    def show_dock(self) -> bool:
        if self.dock is not None:
            self.dock.show()
        return True


def _native_window(url: str, dock: bool = True) -> bool:
    """A real app window (WebKit on macOS, GTK/Qt WebKit on Linux, WebView2 on Windows), plus
    on the Mac the floating dock: his hologram and reactor in a small see-through window that
    stays on top, like the Windows dock."""
    try:
        import webview  # pywebview
    except ImportError:
        return False
    try:
        bridge = DockBridge()
        bridge.main = webview.create_window("J.A.R.V.I.S.", url, width=1280, height=820,
                                            min_size=(900, 600), background_color="#07090d",
                                            js_api=bridge)
        if dock:
            bridge.dock = webview.create_window(
                "JARVIS Dock", url + "&to=dock", width=300, height=380, frameless=True,
                transparent=True, on_top=True, easy_drag=True, js_api=bridge,
                background_color="#000000")

            def close_dock() -> None:
                with contextlib.suppress(Exception):
                    bridge.dock.destroy()
            bridge.main.events.closed += close_dock
        webview.start()
        return True
    except Exception as exc:  # no GUI toolkit on this Linux box, etc.: use the browser
        log.warning("native window unavailable (%s): using the browser", exc)
        return False


if __name__ == "__main__":
    sys.exit(main())

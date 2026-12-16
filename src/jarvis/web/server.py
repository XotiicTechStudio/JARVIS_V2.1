"""The JARVIS web command center: the engine plus a local-only page that drives it.

This is how JARVIS runs on macOS and Linux (and in any browser on Windows). The page talks to
the engine with exactly the same JSON messages the Windows app sends over stdin/stdout, through
one WebSocket.

Safety (the engine can control the PC, so this is strict):
- it only listens on 127.0.0.1, never on the network;
- every launch makes a new random secret; the page and the socket both need it (a cookie set
  from the launch link), so other websites and other users of the PC can't reach it;
- the Host and Origin headers must be this server's own address (blocks DNS rebinding and
  cross-site WebSocket hijacking);
- requests are size-limited and go through the engine's normal checks and approvals.
"""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import logging
import secrets
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

log = logging.getLogger(__name__)

STATIC = Path(__file__).resolve().parent / "static"
COOKIE = "jarvis_session"
MAX_MESSAGE = 64 * 1024
REPLAY_EVENTS = ("boot", "ready")  # shown to a page that connects after start-up


class Hub:
    """Fans the engine's output lines out to every open page (all on this PC)."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.clients: set[web.WebSocketResponse] = set()
        self.replay: deque[str] = deque(maxlen=40)

    # the engine writes to this like a file (from the event loop or another thread)
    def write(self, text: str) -> int:
        for line in text.splitlines():
            if line.strip():
                self.loop.call_soon_threadsafe(self._send, line)
        return len(text)

    def flush(self) -> None:
        return None

    def reply_to(self, ws: web.WebSocketResponse) -> Callable[[str], None]:
        """A reply goes only to the page that asked (from any thread)."""
        def send(line: str) -> None:
            self.loop.call_soon_threadsafe(self._send_one, ws, line)
        return send

    def _send_one(self, ws: web.WebSocketResponse, line: str) -> None:
        if not ws.closed:
            asyncio.ensure_future(ws.send_str(line)).add_done_callback(_ignore_errors)

    def _send(self, line: str) -> None:
        if any(f'"event": "{e}"' in line for e in REPLAY_EVENTS):
            self.replay.append(line)
        for ws in list(self.clients):
            if ws.closed:
                self.clients.discard(ws)
                continue
            task = asyncio.ensure_future(ws.send_str(line))
            task.add_done_callback(_ignore_errors)


def _ignore_errors(task: asyncio.Future[Any]) -> None:
    with contextlib.suppress(Exception):
        task.result()


class WebServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("the JARVIS command center only runs on this PC (127.0.0.1)")
        self.host = host
        self.port = port
        self.secret = secrets.token_urlsafe(32)
        self.engine: Any = None
        self.data_dir: Path | None = None  # where the face picture lives (the engine's data)
        self.hub: Hub | None = None
        self._owns_engine = False  # False when attached to the Windows app's running engine
        self._runner: web.AppRunner | None = None

    # --- addresses ---------------------------------------------------------------------------
    @property
    def origin(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def launch_url(self) -> str:
        """Opening this sets the session cookie, then lands on the page without the secret."""
        return f"{self.origin}/open?key={self.secret}"

    # --- checks ----------------------------------------------------------------------------
    def _own_host(self, request: web.Request) -> bool:
        return request.host in (f"{self.host}:{self.port}", f"127.0.0.1:{self.port}",
                                f"localhost:{self.port}")

    def _signed_in(self, request: web.Request) -> bool:
        got = request.cookies.get(COOKIE, "")
        return bool(got) and hmac.compare_digest(got, self.secret)

    # --- routes ----------------------------------------------------------------------------
    async def open_page(self, request: web.Request) -> web.StreamResponse:
        if not self._own_host(request):
            raise web.HTTPForbidden(text="wrong host")
        if not hmac.compare_digest(request.query.get("key", ""), self.secret):
            raise web.HTTPForbidden(text="This link has expired. Start JARVIS again.")
        # "to=dock" opens the small always-on-top dock view (Mac app); nothing else is accepted
        resp = web.HTTPFound("/?dock=1" if request.query.get("to") == "dock" else "/")
        resp.set_cookie(COOKIE, self.secret, httponly=True, samesite="Strict", path="/")
        raise resp

    async def index(self, request: web.Request) -> web.StreamResponse:
        if not self._own_host(request):
            raise web.HTTPForbidden(text="wrong host")
        if not self._signed_in(request):
            return web.Response(text="Open JARVIS from its app or the link it printed.",
                                status=403)
        return web.FileResponse(STATIC / "index.html", headers=_no_cache())

    async def static(self, request: web.Request) -> web.StreamResponse:
        if not self._own_host(request) or not self._signed_in(request):
            raise web.HTTPForbidden()
        name = request.match_info["name"]
        path = (STATIC / name).resolve()
        if path.parent != STATIC or not path.is_file():  # no ../ tricks, flat folder only
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers=_no_cache())

    async def face(self, request: web.Request) -> web.StreamResponse:
        """The talking-face picture from the data folder (never bundled with the app)."""
        if not self._own_host(request) or not self._signed_in(request):
            raise web.HTTPForbidden()
        if self.data_dir is None:
            raise web.HTTPNotFound()
        path = self.data_dir / "avatar" / "face.png"
        if not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={**_no_cache(), "Content-Type": "image/png"})

    async def socket(self, request: web.Request) -> web.StreamResponse:
        if not self._own_host(request) or not self._signed_in(request):
            raise web.HTTPForbidden()
        if request.headers.get("Origin") not in (self.origin, f"http://127.0.0.1:{self.port}",
                                                 f"http://localhost:{self.port}"):
            raise web.HTTPForbidden(text="wrong origin")
        ws = web.WebSocketResponse(max_msg_size=MAX_MESSAGE, heartbeat=30)
        await ws.prepare(request)
        assert self.hub is not None
        for line in list(self.hub.replay):
            await ws.send_str(line)
        self.hub.clients.add(ws)
        self._clients_changed()
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT and self.engine is not None:
                    text = msg.data.strip()
                    if text:
                        self.engine.spawn(self.engine.handle_line(text, self.hub.reply_to(ws)))
                elif msg.type == WSMsgType.ERROR:
                    break
        finally:
            self.hub.clients.discard(ws)
            self._clients_changed()
        return ws

    def _clients_changed(self) -> None:
        """Tells the Windows app how many web pages are open: it hides its hologram and orb
        while the web panel is in use and brings them back when the last page closes."""
        if self.engine is not None and self.hub is not None:
            n = sum(1 for w in self.hub.clients if not w.closed)
            with contextlib.suppress(Exception):
                self.engine.event("web.clients", {"count": n})

    # --- lifecycle -------------------------------------------------------------------------
    def app(self) -> web.Application:
        app = web.Application(client_max_size=MAX_MESSAGE)
        app.router.add_get("/", self.index)
        app.router.add_get("/open", self.open_page)
        app.router.add_get("/ws", self.socket)
        app.router.add_get("/static/{name}", self.static)
        app.router.add_get("/avatar/face.png", self.face)
        return app

    async def start(self, with_engine: bool = True) -> None:
        self.hub = Hub(asyncio.get_running_loop())
        self._runner = web.AppRunner(self.app(), access_log=None)
        await self._runner.setup()
        site = web.TCPSite(self._runner, self.host, self.port)
        await site.start()
        if self.port == 0:  # the OS picked a free port
            server = site._server  # noqa: SLF001
            sockets = getattr(server, "sockets", None) or []
            self.port = sockets[0].getsockname()[1]
        log.info("command center on %s (this PC only)", self.origin)
        if with_engine:
            from jarvis.engine import start_engine

            self.engine = await start_engine(self.hub)  # type: ignore[arg-type]
            self._owns_engine = True
            self.engine._web = self  # "open web view" then reopens this same page
            self.data_dir = self.engine.s.settings.data_dir

    def attach(self, engine: Any) -> None:
        """Serve an engine that is already running (opened from the app or by voice)."""
        assert self.hub is not None, "start() first"
        self.engine = engine
        self.data_dir = engine.s.settings.data_dir
        engine.taps.append(self.hub)

    async def stop(self) -> None:
        if self.engine is not None and not self._owns_engine:
            with contextlib.suppress(ValueError, AttributeError):
                self.engine.taps.remove(self.hub)
            self.engine = None
        if self.engine is not None:
            from jarvis.engine import stop_engine

            with contextlib.suppress(Exception):
                await stop_engine(self.engine)
            self.engine = None
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None


def _no_cache() -> dict[str, str]:
    return {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; connect-src 'self' ws://127.0.0.1:* "
                                       "ws://localhost:*; img-src 'self' data:; "
                                       "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"}


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)

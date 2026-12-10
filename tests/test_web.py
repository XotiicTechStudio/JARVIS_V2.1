"""The web command center: local-only, secret per launch, origin/host checks, engine wiring."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import aiohttp
import pytest

from jarvis.web.server import WebServer


class FakeEngine:
    """Answers every request like the real engine would (one JSON line per reply)."""

    def __init__(self, out: Any) -> None:
        self.out = out
        self.tasks: set[asyncio.Task[None]] = set()

    def spawn(self, coro: Any) -> None:
        t = asyncio.ensure_future(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)

    async def handle_line(self, line: str, reply: Any = None) -> None:
        msg = json.loads(line)
        text = json.dumps({"id": msg["id"], "result": {"echo": msg["method"]}})
        if reply is not None:
            reply(text)
        else:
            self.out.write(text + "\n")


async def _server() -> WebServer:
    srv = WebServer()
    await srv.start(with_engine=False)
    assert srv.hub is not None
    srv.engine = FakeEngine(srv.hub)
    return srv


def _session() -> aiohttp.ClientSession:
    # browsers keep cookies for 127.0.0.1; aiohttp's client only does with unsafe=True
    return aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True))


def test_only_this_pc() -> None:
    with pytest.raises(ValueError):
        WebServer(host="0.0.0.0")  # noqa: S104 (checking that it is refused)


async def test_page_needs_the_launch_secret() -> None:
    srv = await _server()
    try:
        async with _session() as s:
            r = await s.get(srv.origin + "/", allow_redirects=False)
            assert r.status == 403
            r = await s.get(srv.origin + "/open?key=nope", allow_redirects=False)
            assert r.status == 403
            r = await s.get(srv.origin + "/static/app.js")
            assert r.status == 403
            r = await s.get(srv.launch_url, allow_redirects=False)
            assert r.status == 302 and r.headers["Location"] == "/"
            r = await s.get(srv.origin + "/")
            assert r.status == 200 and "J.A.R.V.I.S." in await r.text()
            assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
            for name in ("app.js", "avatar.js", "style.css"):
                r = await s.get(srv.origin + "/static/" + name)
                assert r.status == 200, name
            r = await s.get(srv.origin + "/static/..%2F__init__.py")
            assert r.status in (403, 404)
    finally:
        await srv.stop()


async def test_other_sites_and_hosts_are_refused() -> None:
    srv = await _server()
    try:
        async with _session() as s:
            await s.get(srv.launch_url)
            with pytest.raises(aiohttp.WSServerHandshakeError) as e:
                await s.ws_connect(srv.origin + "/ws", headers={"Origin": "http://evil.example"})
            assert e.value.status == 403
            r = await s.get(srv.origin + "/", headers={"Host": f"evil.example:{srv.port}"})
            assert r.status == 403  # DNS rebinding: the name isn't ours
    finally:
        await srv.stop()


async def test_socket_round_trip() -> None:
    srv = await _server()
    try:
        async with _session() as s:
            await s.get(srv.launch_url)
            ws = await s.ws_connect(srv.origin + "/ws", headers={"Origin": srv.origin})
            await ws.send_str(json.dumps({"id": "a1", "method": "hello", "params": {}}))
            msg = await asyncio.wait_for(ws.receive(), 5)
            assert json.loads(msg.data) == {"id": "a1", "result": {"echo": "hello"}}
            assert srv.hub is not None
            srv.hub.write(json.dumps({"event": "ready", "data": {"name": "J"}}) + "\n")
            msg = await asyncio.wait_for(ws.receive(), 5)
            assert json.loads(msg.data)["event"] == "ready"
            await ws.close()
            # a page that opens later still sees start-up (boot/ready are replayed)
            ws2 = await s.ws_connect(srv.origin + "/ws", headers={"Origin": srv.origin})
            msg = await asyncio.wait_for(ws2.receive(), 5)
            assert json.loads(msg.data)["event"] == "ready"
            await ws2.close()
    finally:
        await srv.stop()


class RunningEngine(FakeEngine):
    """The Windows app's engine, already running when the command center is opened."""

    def __init__(self, tmp: Any) -> None:
        super().__init__(None)
        self.taps: list[Any] = []
        self.s = type("S", (), {"settings": type("T", (), {"data_dir": tmp})()})()


async def test_attached_to_the_running_engine(tmp_path: Any) -> None:
    eng = RunningEngine(tmp_path)
    srv = WebServer()
    await srv.start(with_engine=False)
    srv.attach(eng)
    assert srv.hub in eng.taps and srv.data_dir == tmp_path
    try:
        async with _session() as s:
            await s.get(srv.launch_url)
            a = await s.ws_connect(srv.origin + "/ws", headers={"Origin": srv.origin})
            b = await s.ws_connect(srv.origin + "/ws", headers={"Origin": srv.origin})
            await a.send_str(json.dumps({"id": 1, "method": "status", "params": {}}))
            msg = await asyncio.wait_for(a.receive(), 5)
            assert json.loads(msg.data) == {"id": 1, "result": {"echo": "status"}}
            with pytest.raises(asyncio.TimeoutError):  # a reply goes only to the page that asked
                await asyncio.wait_for(b.receive(), 0.5)
            for tap in eng.taps:  # events reach every page
                tap.write(json.dumps({"event": "voice.state", "data": {"state": "idle"}}) + "\n")
            for ws in (a, b):
                msg = await asyncio.wait_for(ws.receive(), 5)
                assert json.loads(msg.data)["event"] == "voice.state"
            await a.close()
            await b.close()
    finally:
        await srv.stop()
    assert eng.taps == [] and srv.engine is None  # closing the page server leaves JARVIS running


def test_open_web_view_phrases() -> None:
    from jarvis.engine import OPEN_WEB

    for said in ("Jarvis open webview", "open the web view", "open your web command center",
                 "show me the command center", "launch the web app"):
        assert OPEN_WEB.search(said), said
    for said in ("open chrome", "what is a web view", "open youtube"):
        assert not OPEN_WEB.search(said), said


async def test_dock_link_only_goes_to_the_dock_view() -> None:
    srv = await _server()
    try:
        async with _session() as s:
            r = await s.get(srv.launch_url + "&to=dock", allow_redirects=False)
            assert r.status == 302 and r.headers["Location"] == "/?dock=1"
            r = await s.get(srv.launch_url + "&to=https://evil.example", allow_redirects=False)
            assert r.headers["Location"] == "/"  # anything else lands on the normal page
    finally:
        await srv.stop()


def test_dock_bridge_only_opens_known_pages() -> None:
    from jarvis.web.__main__ import DockBridge

    class Win:
        def __init__(self) -> None:
            self.js: list[str] = []

        def evaluate_js(self, code: str) -> None:
            self.js.append(code)

        def restore(self) -> None: ...
        def show(self) -> None: ...

    b = DockBridge()
    b.main = Win()
    assert b.open_page("chat") and b.main.js == ['show("chat")']
    assert not b.open_page("chat\");alert(1);//")
    assert b.main.js == ['show("chat")']

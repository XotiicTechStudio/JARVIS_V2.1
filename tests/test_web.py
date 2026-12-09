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

    async def handle_line(self, line: str) -> None:
        msg = json.loads(line)
        self.out.write(json.dumps({"id": msg["id"], "result": {"echo": msg["method"]}}) + "\n")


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

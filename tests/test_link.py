"""Linked PCs: two real listeners on loopback (127.0.0.1, two ports: macOS has no 127.0.0.2)."""

from __future__ import annotations

import json
import socket
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from jarvis import link as L


class Prefs:
    def __init__(self) -> None:
        self.d: dict[str, Any] = {}

    async def get(self, key: str, default: Any = None) -> Any:
        return self.d.get(key, default)

    async def set(self, key: str, value: Any) -> None:
        self.d[key] = value


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def loopback(ip: str) -> bool:
    return ip.startswith("127.")


async def make(tmp: Path, name: str, port: int, other: int, calls: list[Any]) -> L.Link:
    async def on_call(peer: L.Peer, call: str, params: dict[str, Any]) -> Any:
        calls.append((peer.name, call, params))
        if call == "ask":
            return f"{name} says hi to {peer.name}"
        if params.get("boom"):
            raise L.LinkError("nope")
        return {"ok": True}

    lk = L.Link(Prefs(), tmp / f"{name}.env", name, on_call, port=port,
                bind=lambda: "127.0.0.1", allowed=loopback, peer_port=other)
    await lk.load()
    return lk


async def test_pair_then_signed_calls_both_ways(tmp_path: Path) -> None:
    port, port2, got = free_port(), free_port(), []
    win = await make(tmp_path, "WIN", port, port2, got)
    mac = await make(tmp_path, "MAC", port2, port, got)
    assert await win.start() and await mac.start()
    try:
        with pytest.raises(L.LinkError):  # Mac isn't showing a code
            await win.pair("127.0.0.1", "ABCDEFGHJKMN")
        code = mac.start_pairing()
        with pytest.raises(L.LinkError, match="Wrong code"):
            await win.pair("127.0.0.1", "ABCDEFGHJKMN")
        peer = await win.pair("127.0.0.1", code.lower()[:6] + "-" + code.lower()[6:])
        assert peer.name == "MAC" and mac.status()["pairing"] is None  # one use
        # the key is only in .env, never in prefs
        key = L.read_env(tmp_path / "WIN.env")[L.env_key(peer.id)]
        assert key and key not in json.dumps(win.prefs.d)  # type: ignore[attr-defined]
        assert L.read_env(tmp_path / "MAC.env")[L.env_key(win.my_id)] == key

        assert await win.call(mac.my_id, "ask", {"text": "hi"}) == "MAC says hi to WIN"
        assert await mac.call(win.my_id, "handoff", {"x": 1}) == {"ok": True}
        with pytest.raises(L.LinkError, match="nope"):
            await mac.call(win.my_id, "hello", {"boom": 1})

        # after a restart the pairing is still there
        again = await make(tmp_path, "WIN", port, port2, got)
        again.prefs = win.prefs
        await again.load()
        assert mac.my_id in again.peers

        await mac.forget(win.my_id)
        with pytest.raises(L.LinkError, match="doesn't recognise"):
            await win.call(mac.my_id, "ask", {"text": "still there?"})
    finally:
        await win.stop()
        await mac.stop()


async def test_forged_replayed_and_unknown_calls_are_refused(tmp_path: Path) -> None:
    port, port2, got = free_port(), free_port(), []
    win = await make(tmp_path, "WIN", port, port2, got)
    mac = await make(tmp_path, "MAC", port2, port, got)
    await mac.start()
    try:
        await win.pair("127.0.0.1", mac.start_pairing())
        key = win._keys[mac.my_id]
        url = f"http://127.0.0.1:{port2}/link/call"

        def signed(call: str, ts: float | None = None, nonce: str = "a" * 32,
                   k: bytes = key) -> tuple[bytes, dict[str, str]]:
            body = L.seal(k, nonce, "call", json.dumps({"call": call, "params": {}}).encode())
            t = f"{ts or time.time():.3f}"
            return body, {"X-Link-Id": win.my_id, "X-Link-Ts": t, "X-Link-Nonce": nonce,
                          "X-Link-Sig": L.sign(k, win.my_id, t, nonce, body),
                          "X-Link-Enc": "1"}

        async with httpx.AsyncClient() as c:
            # off Tailscale (home Wi-Fi) a message in the clear is refused, even if signed
            plain = json.dumps({"call": "hello", "params": {}}).encode()
            t = f"{time.time():.3f}"
            h = {"X-Link-Id": win.my_id, "X-Link-Ts": t, "X-Link-Nonce": "f" * 32,
                 "X-Link-Sig": L.sign(key, win.my_id, t, "f" * 32, plain)}
            assert (await c.post(url, content=plain, headers=h)).status_code == 403
            body, h = signed("hello")
            assert (await c.post(url, content=body, headers=h)).status_code == 200
            # the same message again: a replay
            assert (await c.post(url, content=body, headers=h)).status_code == 403
            body, h = signed("hello", nonce="b" * 32, k=b"x" * 32)  # wrong key
            assert (await c.post(url, content=body, headers=h)).status_code == 403
            body, h = signed("hello", ts=time.time() - 600, nonce="c" * 32)  # too old
            assert (await c.post(url, content=body, headers=h)).status_code == 403
            body, h = signed("approve", nonce="d" * 32)  # not a call a linked PC may make
            assert (await c.post(url, content=body, headers=h)).status_code == 400
            body, h = signed("hello", nonce="e" * 32)
            assert (await c.post(url, content=body + b" ", headers=h)).status_code == 403
        assert [g[1] for g in got] == ["hello"]
    finally:
        await mac.stop()


async def test_pairing_code_dies_after_five_wrong_tries(tmp_path: Path) -> None:
    port, port2 = free_port(), free_port()
    win = await make(tmp_path, "WIN", port, port2, [])
    mac = await make(tmp_path, "MAC", port2, port, [])
    await mac.start()
    try:
        code = mac.start_pairing()
        for _ in range(L.CODE_TRIES):
            with pytest.raises(L.LinkError):
                await win.pair("127.0.0.1", "ABCDEFGHJKMN")
        with pytest.raises(L.LinkError, match="isn't showing"):
            await win.pair("127.0.0.1", code)  # even the right code is dead now
    finally:
        await mac.stop()


def test_only_tailscale_and_home_network_addresses_by_default() -> None:
    assert L._in_tailnet("100.101.102.103")
    assert not L._in_tailnet("192.168.1.5") and not L._in_tailnet("8.8.8.8")
    assert not L._in_tailnet("not an ip")
    for ip in ("192.168.1.5", "10.0.0.7", "172.20.1.1", "100.101.102.103"):
        assert L.allowed_ip(ip), ip
    for ip in ("8.8.8.8", "172.32.0.1", "127.0.0.1", "nope"):
        assert not L.allowed_ip(ip), ip
    assert len(L.new_code()) == L.CODE_LEN


async def test_no_tailscale_means_off_with_a_reason(tmp_path: Path) -> None:
    lk = L.Link(Prefs(), tmp_path / ".env", "PC", lambda *a: None, bind=lambda: None)  # type: ignore[arg-type,return-value]
    await lk.load()
    assert not await lk.start()
    assert "home network" in lk.status()["error"]
    with pytest.raises(L.LinkError):
        lk.start_pairing()


def test_home_wifi_messages_are_encrypted_and_tamper_proof() -> None:
    key = bytes(range(32))
    msg = b'{"call": "ask", "params": {"text": "my secret plans"}}'
    box = L.seal(key, "ab" * 16, "call", msg)
    assert b"secret" not in box and len(box) == len(msg)
    assert L.seal(key, "ab" * 16, "call", box) == msg
    assert L.seal(key, "cd" * 16, "call", msg) != box   # fresh nonce, different bytes
    assert L.seal(key, "ab" * 16, "reply", msg) != box  # each direction its own stream


async def test_wifi_finding_then_pairing_with_only_the_code(tmp_path: Path) -> None:
    import json

    port, port2, got = free_port(), free_port(), []
    a = await make(tmp_path, "PC", port, port2, got)
    b = await make(tmp_path, "LAPTOP", port2, port, got)
    assert await a.start() and await b.start()
    try:
        code = a.start_pairing()
        b.heard(a.beacon(), "192.168.1.20")     # b hears a on the Wi-Fi
        b.heard(b"junk", "192.168.1.21")
        b.heard(a.beacon(), "8.8.8.8")          # never from outside the home network
        assert [f["address"] for f in b.showing_code()] == ["192.168.1.20"]
        assert json.loads(a.beacon())["pairing"] is True and "key" not in a.beacon().decode()
        b.found[a.my_id]["address"] = "127.0.0.1"  # the test PCs really live on loopback
        peer = await b.pair("", code)
        assert peer.id == a.my_id
        assert await b.call(peer.id, "hello") is not None
    finally:
        await a.stop()
        await b.stop()

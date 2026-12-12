"""Linked PCs: JARVIS on your Windows PC and your Mac work as one, over the internet.

How it stays safe:
- Off until you turn it on. It only listens on your Tailscale address (100.64.0.0/10), never
  on the open internet or your home network, and drops anyone not coming from Tailscale.
  Tailscale (WireGuard) encrypts everything between your PCs; no router ports are opened.
- PCs must be paired: one shows a 12-character code for 10 minutes, the other types it in
  (5 wrong tries and the code is dead). Pairing gives both PCs a random 256-bit key, kept in
  .env (never in code, notes or the database).
- Every request and reply is signed with that key (HMAC-SHA256) with a timestamp and a
  one-time nonce, so nothing can be forged, changed or replayed.
- Each PC keeps its own permissions. A linked PC can only ask questions and hand over a
  chat; it can use tools here only if you allow it on this PC, and then only the safe ones
  (nothing that needs an approval). A linked PC can never approve anything.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import platform
import re
import secrets
import socket
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from aiohttp import web

log = logging.getLogger(__name__)

PORT = 47821
TAILNET = ipaddress.ip_network("100.64.0.0/10")
CODE_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L
CODE_LEN = 12
CODE_TTL = 600.0
CODE_TRIES = 5
SKEW = 90.0          # seconds a signed message stays valid
MAX_BODY = 512_000   # a handed-over chat fits easily
CALLS = ("hello", "ask", "handoff", "face", "jump", "recall")
_ID = re.compile(r"^[0-9a-f]{16}$")
PEERS_PREF, ID_PREF, ON_PREF, TOOLS_PREF = "link.peers", "link.id", "link.enabled", "link.tools"


class Prefs(Protocol):
    async def get(self, key: str, default: Any = None) -> Any: ...
    async def set(self, key: str, value: Any) -> None: ...


@dataclass
class Peer:
    id: str
    name: str
    os: str
    address: str
    paired: float
    seen: float = 0.0


class LinkError(Exception):
    """Something the user should read (wrong code, PC offline...)."""


def tailnet_ip() -> str | None:
    """This PC's Tailscale address, if Tailscale is running."""
    import psutil

    for addrs in psutil.net_if_addrs().values():
        for a in addrs:
            if a.family == socket.AF_INET:
                try:
                    if ipaddress.ip_address(a.address) in TAILNET:
                        return str(a.address)
                except ValueError:
                    continue
    return None


def os_name() -> str:
    return {"Darwin": "macOS", "Windows": "Windows"}.get(platform.system(), platform.system())


def new_code() -> str:
    return "".join(secrets.choice(CODE_CHARS) for _ in range(CODE_LEN))


def clean_code(code: str) -> str:
    return re.sub(r"[\s-]", "", code).upper()


def _mac(key: bytes, *parts: str | bytes) -> str:
    h = hmac.new(key, digestmod=hashlib.sha256)
    for p in parts:
        b = p.encode() if isinstance(p, str) else p
        h.update(len(b).to_bytes(4, "big") + b)  # length-prefixed: no ambiguous joins
    return h.hexdigest()


def _pad(code: str, nonce_a: str, nonce_b: str) -> bytes:
    return hashlib.sha256(bytes.fromhex(_mac(code.encode(), "wrap", nonce_a, nonce_b))).digest()


def sign(key: bytes, sender: str, ts: str, nonce: str, body: bytes) -> str:
    return _mac(key, "call", sender, ts, nonce, hashlib.sha256(body).digest())


def sign_reply(key: bytes, nonce: str, body: bytes) -> str:
    return _mac(key, "reply", nonce, hashlib.sha256(body).digest())


def env_key(peer_id: str) -> str:
    return f"JARVIS_LINK_KEY_{peer_id.upper()}"


def read_env(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


Handler = Callable[[Peer, str, dict[str, Any]], Awaitable[Any]]


class Link:
    """Pairing, the signed listener and the client. `on_call(peer, name, params)` answers a
    linked PC's request (only the names in CALLS ever reach it)."""

    def __init__(self, prefs: Prefs, env_path: Path, name: str, on_call: Handler,
                 port: int = PORT, bind: Callable[[], str | None] = tailnet_ip,
                 allowed: Callable[[str], bool] | None = None,
                 peer_port: int | None = None) -> None:
        self.prefs, self.env_path, self.name, self.on_call = prefs, env_path, name, on_call
        self.port, self.bind = port, bind
        self.peer_port = peer_port or port  # other PCs listen on the same port (tests differ)
        self.allowed = allowed or (lambda ip: _in_tailnet(ip))
        self.my_id = ""
        self.peers: dict[str, Peer] = {}
        self._keys: dict[str, bytes] = {}
        self._code: tuple[str, float] | None = None
        self._tries = 0
        self._nonces: dict[str, float] = {}
        self._runner: web.AppRunner | None = None
        self.address: str | None = None
        self.error = ""

    # --- state ------------------------------------------------------------------------------
    async def load(self) -> None:
        self.my_id = str(await self.prefs.get(ID_PREF, "") or "")
        if not _ID.match(self.my_id):
            self.my_id = secrets.token_hex(8)
            await self.prefs.set(ID_PREF, self.my_id)
        env = await asyncio.to_thread(read_env, self.env_path)
        for raw in await self.prefs.get(PEERS_PREF, []) or []:
            try:
                p = Peer(**{k: raw[k] for k in Peer.__dataclass_fields__ if k in raw})
                key = base64.b64decode(env.get(env_key(p.id), ""), validate=True)
            except (TypeError, KeyError, ValueError):
                continue
            if _ID.match(p.id) and len(key) == 32:
                self.peers[p.id], self._keys[p.id] = p, key

    async def _save(self) -> None:
        await self.prefs.set(PEERS_PREF, [asdict(p) for p in self.peers.values()])

    async def _keep(self, peer: Peer, key: bytes) -> None:
        from jarvis.config.envfile import set_values

        await asyncio.to_thread(set_values, self.env_path,
                                {env_key(peer.id): base64.b64encode(key).decode()})
        self.peers[peer.id], self._keys[peer.id] = peer, key
        await self._save()

    async def forget(self, peer_id: str) -> None:
        from jarvis.config.envfile import set_values

        if peer_id not in self.peers:
            raise LinkError("No linked PC with that id.")
        del self.peers[peer_id]
        self._keys.pop(peer_id, None)
        await asyncio.to_thread(set_values, self.env_path, {env_key(peer_id): None})
        await self._save()

    def status(self) -> dict[str, Any]:
        code = None
        if self._code and self._code[1] > time.time():
            code = {"code": self._code[0], "expires_in": int(self._code[1] - time.time())}
        return {"on": self._runner is not None, "address": self.address, "port": self.port,
                "error": self.error, "id": self.my_id, "name": self.name, "pairing": code,
                "peers": [asdict(p) for p in self.peers.values()]}

    # --- listening --------------------------------------------------------------------------
    async def start(self) -> bool:
        if self._runner is not None:
            return True
        self.address = self.bind()
        if self.address is None:
            self.error = ("Tailscale isn't running on this PC. Install it (free for personal "
                          "use), sign in, and do the same on your other PC.")
            return False
        app = web.Application(client_max_size=MAX_BODY)
        app.router.add_post("/link/pair", self._pair)
        app.router.add_post("/link/call", self._call)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        try:
            await web.TCPSite(runner, self.address, self.port).start()
        except OSError as e:
            await runner.cleanup()
            self.error = f"Couldn't listen on {self.address}:{self.port} ({e.strerror})."
            return False
        self._runner, self.error = runner, ""
        log.info("linked PCs: listening on %s:%s", self.address, self.port)
        return True

    async def stop(self) -> None:
        if self._runner is not None:
            await self._runner.cleanup()
        self._runner, self._code = None, None

    def start_pairing(self) -> str:
        if self._runner is None:
            raise LinkError("Turn on Linked PCs first.")
        code = new_code()
        self._code, self._tries = (code, time.time() + CODE_TTL), 0
        return code

    def _guard(self, request: web.Request) -> None:
        if not self.allowed(request.remote or ""):
            raise web.HTTPForbidden()

    async def _pair(self, request: web.Request) -> web.Response:
        """The other PC proves it knows the code; this PC sends it a fresh key, wrapped."""
        self._guard(request)
        d = await _json(request)
        nb, pid, proof = str(d.get("nonce", "")), str(d.get("id", "")), str(d.get("proof", ""))
        if (not self._code or self._code[1] < time.time() or not _ID.match(pid)
                or not re.fullmatch(r"[0-9a-f]{32}", nb)):
            raise web.HTTPGone(text="no pairing code is open")
        code = self._code[0]
        if not hmac.compare_digest(proof, _mac(code.encode(), "pair", nb, pid)):
            self._tries += 1
            if self._tries >= CODE_TRIES:
                self._code = None
                log.warning("linked PCs: pairing code burned after %s wrong tries", CODE_TRIES)
            raise web.HTTPForbidden(text="wrong code")
        self._code = None  # one use
        key, na = secrets.token_bytes(32), secrets.token_hex(16)
        wrapped = bytes(a ^ b for a, b in zip(key, _pad(code, na, nb), strict=True))
        peer = Peer(pid, _text(d.get("name"), 60) or "Other PC", _text(d.get("os"), 20),
                    request.remote or "", time.time(), time.time())
        await self._keep(peer, key)
        log.info("linked PCs: paired with %s (%s)", peer.name, peer.os)
        return web.json_response({"id": self.my_id, "name": self.name, "os": os_name(),
                                  "nonce": na, "key": wrapped.hex(),
                                  "check": _mac(key, "paired", nb)})

    async def _call(self, request: web.Request) -> web.Response:
        self._guard(request)
        body = await request.read()
        pid = request.headers.get("X-Link-Id", "")
        ts, nonce = request.headers.get("X-Link-Ts", ""), request.headers.get("X-Link-Nonce", "")
        key = self._keys.get(pid)
        if key is None or not re.fullmatch(r"[0-9a-f]{32}", nonce):
            raise web.HTTPForbidden()
        if not hmac.compare_digest(request.headers.get("X-Link-Sig", ""),
                                   sign(key, pid, ts, nonce, body)):
            raise web.HTTPForbidden()
        if not self._fresh(ts, nonce):
            raise web.HTTPForbidden(text="old or repeated message")
        try:
            d = json.loads(body)
            name, params = str(d["call"]), d.get("params") or {}
        except (ValueError, KeyError, TypeError):
            raise web.HTTPBadRequest() from None
        if name not in CALLS or not isinstance(params, dict):
            raise web.HTTPBadRequest(text="unknown call")
        peer = self.peers[pid]
        peer.seen, peer.address = time.time(), request.remote or peer.address
        try:
            out: dict[str, Any] = {"result": await self.on_call(peer, name, params)}
        except LinkError as e:
            out = {"error": str(e)}
        except Exception:  # noqa: BLE001 - the other PC gets a short reason, the log the rest
            log.exception("linked PCs: %s from %s failed", name, peer.name)
            out = {"error": "It failed on the other PC."}
        reply = json.dumps(out).encode()
        return web.Response(body=reply, content_type="application/json",
                            headers={"X-Link-Sig": sign_reply(key, nonce, reply)})

    def _fresh(self, ts: str, nonce: str) -> bool:
        now = time.time()
        try:
            if abs(now - float(ts)) > SKEW:
                return False
        except ValueError:
            return False
        self._nonces = {n: t for n, t in self._nonces.items() if now - t < SKEW * 2}
        if nonce in self._nonces:
            return False
        self._nonces[nonce] = now
        return True

    # --- the other side ---------------------------------------------------------------------
    async def pair(self, address: str, code: str) -> Peer:
        """Pairs with the PC showing `code` at `address` (its Tailscale address or name)."""
        import httpx

        code, host = clean_code(code), address.strip()
        if len(code) != CODE_LEN or any(c not in CODE_CHARS for c in code):
            raise LinkError(f"The code is {CODE_LEN} letters and numbers, as shown on the "
                            "other PC.")
        if not re.fullmatch(r"[A-Za-z0-9.\-:]{1,100}", host):
            raise LinkError("Type the other PC's Tailscale address (100.x.y.z) or its name.")
        nb = secrets.token_hex(16)
        body = {"id": self.my_id, "name": self.name, "os": os_name(), "nonce": nb,
                "proof": _mac(code.encode(), "pair", nb, self.my_id)}
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post(f"http://{_host(host)}:{self.peer_port}/link/pair", json=body)
        except httpx.HTTPError:
            raise LinkError("Couldn't reach that PC. Is JARVIS open there with Linked PCs on, "
                            "and Tailscale signed in on both?") from None
        if r.status_code == 403:
            raise LinkError("Wrong code.")
        if r.status_code != 200:
            raise LinkError("That PC isn't showing a pairing code (or it ran out). Make a "
                            "new one there.")
        try:
            d = r.json()
            na, pid = str(d["nonce"]), str(d["id"])
            key = bytes(a ^ b for a, b in zip(bytes.fromhex(d["key"]), _pad(code, na, nb),
                                              strict=True))
        except (ValueError, KeyError, TypeError):
            raise LinkError("That PC sent a reply that doesn't make sense.") from None
        if not _ID.match(pid) or not hmac.compare_digest(str(d.get("check", "")),
                                                          _mac(key, "paired", nb)):
            raise LinkError("Pairing failed the safety check. Try a new code.")
        peer = Peer(pid, _text(d.get("name"), 60) or "Other PC", _text(d.get("os"), 20),
                    host, time.time(), time.time())
        await self._keep(peer, key)
        return peer

    async def call(self, peer_id: str, name: str, params: dict[str, Any] | None = None,
                   timeout: float = 120) -> Any:
        import httpx

        peer, key = self.peers.get(peer_id), self._keys.get(peer_id)
        if peer is None or key is None:
            raise LinkError("No linked PC with that id.")
        body = json.dumps({"call": name, "params": params or {}}).encode()
        ts, nonce = f"{time.time():.3f}", secrets.token_hex(16)
        headers = {"X-Link-Id": self.my_id, "X-Link-Ts": ts, "X-Link-Nonce": nonce,
                   "X-Link-Sig": sign(key, self.my_id, ts, nonce, body),
                   "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=timeout) as c:
                r = await c.post(f"http://{_host(peer.address)}:{self.peer_port}/link/call",
                                 content=body, headers=headers)
        except httpx.HTTPError:
            raise LinkError(f"{peer.name} is offline (or JARVIS isn't open there).") from None
        if r.status_code == 403:
            raise LinkError(f"{peer.name} doesn't recognise this PC any more. Pair again.")
        if r.status_code != 200 or not hmac.compare_digest(
                r.headers.get("X-Link-Sig", ""), sign_reply(key, nonce, r.content)):
            raise LinkError(f"{peer.name} sent a reply that failed the safety check.")
        d = r.json()
        peer.seen = time.time()
        if "error" in d:
            raise LinkError(str(d["error"]))
        return d.get("result")


def _in_tailnet(ip: str) -> bool:
    try:
        return ipaddress.ip_address(ip) in TAILNET
    except ValueError:
        return False


def _host(h: str) -> str:
    return f"[{h}]" if ":" in h else h


def _text(v: Any, n: int) -> str:
    return re.sub(r"[\x00-\x1f]", "", str(v or ""))[:n]


async def _json(request: web.Request) -> dict[str, Any]:
    try:
        d = await request.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not isinstance(d, dict):
        raise web.HTTPBadRequest()
    return d

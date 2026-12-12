"""Linked PCs: JARVIS on your PCs (Windows PC, Windows laptop, Mac) work as one: over your home
Wi-Fi with nothing extra installed, or over Tailscale when the PCs are in different places.

How it stays safe:
- Off until you turn it on. It listens on your Tailscale address (100.64.0.0/10) if Tailscale
  is running, otherwise on this PC's home-network address, and drops anyone not coming from
  Tailscale or a private home network (10.x, 172.16-31.x, 192.168.x). Never the open internet;
  no router ports are opened.
- On the home network everything sent between the PCs is encrypted with the pair's key
  (keystream from HMAC-SHA256, a fresh nonce per message, then signed), because there is no
  Tailscale tunnel. While a pairing code is open the PC announces itself on the Wi-Fi (name and
  port only, UDP broadcast) so the other PC finds it: you only type the code.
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
import contextlib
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
BEACON_PORT = 47822  # UDP: "JARVIS is here" on the home Wi-Fi (no secrets in it)
TAILNET = ipaddress.ip_network("100.64.0.0/10")
HOME_NETS = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12",
                                                    "192.168.0.0/16"))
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


def home_ip() -> str | None:
    """This PC's address on the home network (the one used to reach the router), if private."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.0.1", 9))  # picks the route only: no packet is sent
            ip = str(s.getsockname()[0])
    except OSError:
        return None
    return ip if _at_home(ip) else None


def best_ip() -> str | None:
    """Tailscale if it's running (works anywhere), otherwise the home network."""
    return tailnet_ip() or home_ip()


def _at_home(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(a in n for n in HOME_NETS)


def allowed_ip(ip: str) -> bool:
    return _in_tailnet(ip) or _at_home(ip)


def _stream(key: bytes, nonce: str, way: str, n: int) -> bytes:
    k = hmac.new(key, b"enc", hashlib.sha256).digest()
    out = bytearray()
    i = 0
    while len(out) < n:
        out += hmac.new(k, f"{way}|{nonce}|{i}".encode(), hashlib.sha256).digest()
        i += 1
    return bytes(out[:n])


def seal(key: bytes, nonce: str, way: str, data: bytes) -> bytes:
    """Encrypts (and decrypts: same operation) one message. The signature over the result
    is checked separately (encrypt-then-MAC); nonces are never reused (replay guard)."""
    return bytes(a ^ b for a, b in zip(data, _stream(key, nonce, way, len(data)), strict=True))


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
                 port: int = PORT, bind: Callable[[], str | None] = best_ip,
                 allowed: Callable[[str], bool] | None = None,
                 peer_port: int | None = None) -> None:
        self.prefs, self.env_path, self.name, self.on_call = prefs, env_path, name, on_call
        self.port, self.bind = port, bind
        self.peer_port = peer_port or port  # other PCs listen on the same port (tests differ)
        self.allowed = allowed or allowed_ip
        self.my_id = ""
        self.peers: dict[str, Peer] = {}
        self._keys: dict[str, bytes] = {}
        self._code: tuple[str, float] | None = None
        self._tries = 0
        self._nonces: dict[str, float] = {}
        self._runner: web.AppRunner | None = None
        self.address: str | None = None
        self.error = ""
        self.found: dict[str, dict[str, Any]] = {}  # PCs heard on the Wi-Fi: id -> info
        self._beacon: asyncio.Task[None] | None = None
        self._udp: asyncio.DatagramTransport | None = None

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
            self.error = ("This PC isn't on a home network (Wi-Fi or cable) and Tailscale "
                          "isn't running.")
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
        if _at_home(self.address):
            await self._start_beacon()
        return True

    async def stop(self) -> None:
        if self._beacon is not None:
            self._beacon.cancel()
        if self._udp is not None:
            self._udp.close()
        self._beacon, self._udp = None, None
        if self._runner is not None:
            await self._runner.cleanup()
        self._runner, self._code = None, None

    # --- finding each other on the home Wi-Fi ----------------------------------------------
    def beacon(self) -> bytes:
        return json.dumps({"jarvis": 1, "id": self.my_id, "name": self.name, "os": os_name(),
                           "port": self.port, "pairing": self.status()["pairing"] is not None
                           }).encode()

    def heard(self, data: bytes, ip: str) -> None:
        """A beacon from another JARVIS: remembered (and a linked PC's new address used)."""
        if not _at_home(ip) or len(data) > 1000:
            return
        try:
            d = json.loads(data)
            pid = str(d["id"])
        except (ValueError, KeyError, TypeError):
            return
        if d.get("jarvis") != 1 or not _ID.match(pid) or pid == self.my_id:
            return
        self.found[pid] = {"id": pid, "name": _text(d.get("name"), 60),
                           "os": _text(d.get("os"), 20), "address": ip,
                           "pairing": bool(d.get("pairing")), "at": time.time()}
        peer = self.peers.get(pid)
        if peer is not None and peer.address != ip and _at_home(peer.address or ip):
            peer.address = ip  # the router gave it a new address: calls still find it

    async def _start_beacon(self) -> None:
        link = self

        class Ear(asyncio.DatagramProtocol):
            def datagram_received(self, data: bytes, addr: tuple[str | Any, int]) -> None:
                link.heard(data, str(addr[0]))

        loop = asyncio.get_running_loop()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind(("", BEACON_PORT))
            transport, _ = await loop.create_datagram_endpoint(Ear, sock=sock)
        except OSError as e:
            log.info("linked PCs: Wi-Fi finding is off (%s)", e)
            return
        self._udp = transport  # type: ignore[assignment]
        self._beacon = asyncio.create_task(self._announce())

    async def _announce(self) -> None:
        """Every 3 s while a pairing code is open, otherwise every 30 s."""
        while self._udp is not None:
            with contextlib.suppress(OSError):
                self._udp.sendto(self.beacon(), ("255.255.255.255", BEACON_PORT))
            await asyncio.sleep(3 if self.status()["pairing"] else 30)

    def showing_code(self) -> list[dict[str, Any]]:
        """PCs on the Wi-Fi showing a pairing code right now (heard in the last 10 s)."""
        now = time.time()
        return [f for f in self.found.values() if f["pairing"] and now - f["at"] < 10]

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
        enc = request.headers.get("X-Link-Enc") == "1"
        if not enc and not _in_tailnet(request.remote or ""):
            raise web.HTTPForbidden(text="must be encrypted")  # home Wi-Fi: never in clear
        if enc:
            body = seal(key, nonce, "call", body)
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
        if enc:
            reply = seal(key, nonce, "reply", reply)
        return web.Response(body=reply, content_type="application/octet-stream" if enc
                            else "application/json",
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
        if not host:  # nothing typed: the PC on this Wi-Fi that's showing a code
            showing = self.showing_code()
            if not showing:
                raise LinkError("No PC on this Wi-Fi is showing a pairing code. Make one on "
                                "the other PC (both need Linked PCs on), or type its address.")
            if len(showing) > 1:
                raise LinkError("More than one PC is showing a code: type the address of the "
                                "one you want (" + ", ".join(
                                    f"{f['name']} {f['address']}" for f in showing) + ").")
            host = showing[0]["address"]
        if not re.fullmatch(r"[A-Za-z0-9.\-:]{1,100}", host):
            raise LinkError("Type the other PC's address (192.168.x.y on Wi-Fi, 100.x.y.z on "
                            "Tailscale) or its name.")
        nb = secrets.token_hex(16)
        body = {"id": self.my_id, "name": self.name, "os": os_name(), "nonce": nb,
                "proof": _mac(code.encode(), "pair", nb, self.my_id)}
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post(f"http://{_host(host)}:{self.peer_port}/link/pair", json=body)
        except httpx.HTTPError:
            raise LinkError("Couldn't reach that PC. Is JARVIS open there with Linked PCs on? "
                            "On Wi-Fi both PCs must be on the same network, and Windows may "
                            "ask once to allow JARVIS on private networks.") from None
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
        enc = not _in_tailnet(peer.address)  # Tailscale is already encrypted
        if enc:
            body = seal(key, nonce, "call", body)
        headers = {"X-Link-Id": self.my_id, "X-Link-Ts": ts, "X-Link-Nonce": nonce,
                   "X-Link-Sig": sign(key, self.my_id, ts, nonce, body),
                   "Content-Type": "application/octet-stream" if enc else "application/json"}
        if enc:
            headers["X-Link-Enc"] = "1"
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
        try:
            d = json.loads(seal(key, nonce, "reply", r.content) if enc else r.content)
        except ValueError:
            raise LinkError(f"{peer.name} sent a reply that doesn't make sense.") from None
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

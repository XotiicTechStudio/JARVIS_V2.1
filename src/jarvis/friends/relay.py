"""ntfy.sh as a dumb mailbox: publish = POST /<topic>, listen = streaming GET /<topics>/json.
It only carries sealed (encrypted) bodies."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx

DEFAULT_URL = "https://ntfy.sh"


class RelayError(Exception):
    pass


@dataclass(frozen=True)
class Incoming:
    relay_id: str
    topic: str
    body: str


class NtfyRelay:
    def __init__(self, base_url: str = DEFAULT_URL,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        # ntfy sends a keepalive every ~45 s, so a long read timeout means a dead connection
        self._http = httpx.AsyncClient(base_url=self.base_url, transport=transport,
                                       timeout=httpx.Timeout(15.0, read=120.0),
                                       headers={"User-Agent": "JARVIS-desktop"})

    async def publish(self, topic: str, body: str) -> None:
        try:
            r = await self._http.post(f"/{topic}", content=body.encode(),
                                      headers={"Cache": "yes"})
        except httpx.TransportError as e:
            raise RelayError("the relay can't be reached (offline?)") from e
        if r.status_code == 429:
            raise RelayError("the relay says slow down: too many messages, try again soon")
        if r.status_code >= 400:
            raise RelayError(f"the relay refused the message ({r.status_code})")

    async def listen(self, topics: list[str], since: str) -> AsyncIterator[Incoming]:
        """Yields messages until the connection drops (then the caller reconnects)."""
        if not topics:
            return
        url = f"/{','.join(topics)}/json"
        try:
            async with self._http.stream("GET", url, params={"since": since}) as r:
                if r.status_code >= 400:
                    raise RelayError(f"the relay refused to listen ({r.status_code})")
                async for line in r.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        continue
                    if (isinstance(ev, dict) and ev.get("event") == "message"
                            and isinstance(ev.get("message"), str)):
                        yield Incoming(str(ev.get("id", "")), str(ev.get("topic", "")),
                                       ev["message"])
        except httpx.TransportError as e:
            raise RelayError("lost the relay connection") from e

    async def close(self) -> None:
        await self._http.aclose()

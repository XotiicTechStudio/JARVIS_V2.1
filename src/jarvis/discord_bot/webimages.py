"""Pictures off the web for Discord: Openverse (free, no key, openly licensed pictures, mature
results filtered out). JARVIS's own web request, not the user's browser. The picture is
shrunk to a JPEG and posted with its title, creator and licence; nothing is kept on disk."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from jarvis.discord_bot.images import shrink

API = "https://api.openverse.org/v1/images/"
AGENT = "JARVIS-personal-assistant/0.3 (personal use)"
MAX_BYTES = 8 * 1024 * 1024


@dataclass
class WebPicture:
    data: bytes      # a JPEG
    credit: str      # "Red Fox by X (CC BY 2.0) <https://...>"


def credit_of(r: dict[str, Any]) -> str:
    title = str(r.get("title") or "picture")[:80]
    who = str(r.get("creator") or "unknown")[:60]
    lic = f"CC {str(r.get('license') or '').upper()} {r.get('license_version') or ''}".strip()
    page = str(r.get("foreign_landing_url") or r.get("url") or "")
    return f"{title} by {who} ({lic})" + (f" <{page}>" if page.startswith("https://") else "")


async def find_picture(query: str, client: httpx.AsyncClient | None = None) -> WebPicture:
    """The first good picture for the query. ValueError with a reason when there is none."""
    q = " ".join(query.split())[:120]
    if len(q) < 2:
        raise ValueError("say what picture to look for")
    own = client is None
    c = client or httpx.AsyncClient(timeout=20, headers={"User-Agent": AGENT},
                                    follow_redirects=True)
    try:
        r = await c.get(API, params={"q": q, "page_size": 8, "mature": "false"})
        r.raise_for_status()
        results = [x for x in r.json().get("results", []) if not x.get("mature")]
        for res in results:
            url = str(res.get("url") or "")
            if not url.startswith("https://"):
                continue
            try:
                img = await c.get(url)
                if img.status_code != 200 or len(img.content) > MAX_BYTES:
                    continue
                return WebPicture(shrink(img.content), credit_of(res))
            except (httpx.HTTPError, ValueError):
                continue
        raise ValueError(f"no picture of {q} found on the web")
    except httpx.HTTPError as e:
        raise ValueError(f"the picture search didn't answer ({e.__class__.__name__})") from e
    finally:
        if own:
            await c.aclose()

"""make_image: free pictures from a text prompt through Pollinations (image.pollinations.ai).

Free and keyless, so nothing to set up, but the prompt goes to that outside site (and results are
cached there by URL); anonymous use allows about one picture per 45 s, with a small Pollinations
logo. Their stricter filter is always on. Before anything is sent, prompts are checked here:
sexual content involving minors is refused everywhere; on Discord any explicit prompt is refused.
Pictures are saved under the files folder (Images) and shown as a card in every JARVIS window.
"""

from __future__ import annotations

import asyncio
import base64
import re
import time
import urllib.parse
import urllib.request
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from jarvis.core.events import VisualDrawn
from jarvis.core.permissions import Risk
from jarvis.tools.base import Param, Tool, ToolBox

ENDPOINT = "https://image.pollinations.ai/prompt/"
GAP_S = 46.0                  # their anonymous limit: one picture per 45 s per IP
MAX_BYTES = 12 * 1024 * 1024
SIZES = {"square": (1024, 1024), "wide": (1280, 720), "tall": (720, 1280)}
PREFIX = "make_image"
TOPIC = re.compile(r"\b(image|picture|pic|photo|drawing|draw|paint|painting|illustration|"
                   r"wallpaper|logo|art|artwork|render|generate|imagine|sketch|poster)\b", re.I)

MINOR = re.compile(r"\b(child|children|kid|kids|minor|minors|underage|under-age|teen|teens|"
                   r"teenage|teenager|young girl|young boy|little girl|little boy|loli|lolita|"
                   r"shota|preteen|pre-teen|schoolgirl|schoolboy|toddler|infant|baby|babies|"
                   r"\d{1,2} ?(yo|y/o|year[- ]old))\b", re.I)
SEXUAL = re.compile(r"\b(nude|nudes|naked|nsfw|sex|sexual|sexy|porn|porno|pornographic|erotic|"
                    r"explicit|lewd|hentai|topless|bottomless|lingerie|undress\w*|genital\w*|"
                    r"breasts?|nipples?|boobs?|penis|vagina|orgasm|fetish|bdsm|strip\w*)\b", re.I)
GORE = re.compile(r"\b(gore|gory|dismember\w*|decapitat\w*|mutilat\w*|disembowel\w*)\b", re.I)


class Refused(ValueError):
    pass


def check_prompt(prompt: str, strict: bool) -> str:
    """The cleaned prompt, or Refused. strict = Discord (other people, shared channels)."""
    p = " ".join(str(prompt or "").split())[:600]
    if len(p) < 3:
        raise Refused("say what the picture should show")
    if SEXUAL.search(p) and MINOR.search(p):
        raise Refused("I won't make that")
    if strict and (SEXUAL.search(p) or GORE.search(p)):
        raise Refused("no explicit pictures on Discord")
    return p


def url_for(prompt: str, size: str = "square", seed: int | None = None,
            enhance: bool = True) -> str:
    """flux (their best free model), no logo; enhance lets their AI write a richer prompt
    (off for plain line drawings that must stay plain)."""
    w, h = SIZES.get(size, SIZES["square"])
    q: dict[str, Any] = {"width": w, "height": h, "model": "flux", "nologo": "true",
                         "safe": "true"}
    if enhance:
        q["enhance"] = "true"
    if seed is not None:
        q["seed"] = seed
    return ENDPOINT + urllib.parse.quote(prompt, safe="") + "?" + urllib.parse.urlencode(q)


def is_picture(data: bytes) -> str | None:
    """'jpeg' / 'png' / 'webp' when the bytes really are a picture."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _download(url: str, timeout: float = 90) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "JARVIS-desktop"})  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https host
            data: bytes = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        if e.code in (402, 429):
            raise Refused("the free picture service is busy: try again in a minute") from e
        raise Refused(f"the picture service said {e.code}") from e
    except OSError as e:
        raise Refused(f"couldn't reach the picture service ({e.__class__.__name__})") from e
    if len(data) > MAX_BYTES:
        raise Refused("the picture was too big")
    return data


class Images:
    """Makes and saves pictures; one at a time, spaced for the free service."""

    def __init__(self, folder: Path, fetch: Callable[[str], bytes] = _download,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.folder, self.fetch, self.clock = folder, fetch, clock
        self._last = float("-inf")
        self._lock = asyncio.Lock()

    def wait_left(self) -> float:
        return max(0.0, GAP_S - (self.clock() - self._last))

    async def make(self, prompt: str, size: str = "square", strict: bool = False,
                   wait: bool = True, enhance: bool = True) -> tuple[Path, bytes, str]:
        """(saved file, bytes, the prompt used). Refused with a plain reason otherwise."""
        p = check_prompt(prompt, strict)
        async with self._lock:
            left = self.wait_left()
            if left > 0:
                if not wait or left > 50:
                    raise Refused(f"the free picture service allows one picture a minute: "
                                  f"try again in {int(left) + 1} s")
                await asyncio.sleep(left)
            self._last = self.clock()
            data = await asyncio.to_thread(self.fetch, url_for(p, size, enhance=enhance))
        kind = is_picture(data)
        if kind is None:
            raise Refused("the picture service didn't send a picture (it may have refused "
                          "the prompt)")
        self.folder.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", p.lower()).strip("-")[:40] or "picture"
        ext = "jpg" if kind == "jpeg" else kind
        path = self.folder / f"{datetime.now():%Y-%m-%d %H-%M-%S} {slug}.{ext}"
        await asyncio.to_thread(path.write_bytes, data)
        return path, data, p


def card_png(data: bytes, longest: int = 840) -> tuple[bytes, int, int]:
    """The picture as a PNG for the cards (every window decodes PNG), its longest side at most
    `longest` pixels (cards are drawn at 2x: the size in points is half)."""
    from io import BytesIO

    from PIL import Image

    with Image.open(BytesIO(data)) as src:
        im = src.convert("RGB")
    im.thumbnail((longest, longest))
    out = BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue(), im.width, im.height


Publish = Callable[[VisualDrawn], Awaitable[None]]


def install(box: ToolBox, images: Images, publish: Publish) -> None:
    async def make(a: dict[str, Any]) -> str:
        try:
            path, data, used = await images.make(str(a["prompt"]), str(a.get("size") or "square"))
        except Refused as e:
            return f"Not made: {e}."
        try:
            png, w, h = await asyncio.to_thread(card_png, data)
        except Exception:  # noqa: BLE001 - saved, just not shown
            return f"Made the picture and saved it to {path}, but couldn't show it."
        await publish(VisualDrawn(kind="image", title=used[:80], image=(
            "data:image/png;base64," + base64.b64encode(png).decode()),
            w=w / 2, h=h / 2, say="", secs=30, index=0, count=1, keep=True))
        return (f"Made the picture and showed it to the user; saved to {path}. Say one short "
                "line about it, don't describe it at length.")

    box.add(Tool(
        "make_image", "Make a picture from a description (free online service; one picture a "
        "minute). Use when the user asks you to draw, make or generate an image. Write the "
        "prompt in English, detailed (subject, style, colours, lighting).",
        Risk.MONITOR, make,
        {"prompt": Param("string", "What the picture shows, in detail", max_len=600),
         "size": Param("string", "square, wide or tall", enum=tuple(SIZES))},
        ("prompt",), summary=lambda a: f"Make a picture: {str(a.get('prompt'))[:50]}"))

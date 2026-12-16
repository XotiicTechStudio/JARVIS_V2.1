"""make_image: prompt checks, the request URL, spacing for the free service, save + card."""
from io import BytesIO

import pytest
from PIL import Image

from jarvis.core.events import VisualDrawn
from jarvis.discord_bot.images import picture_request
from jarvis.tools import images as I


def jpeg(w=64, h=48) -> bytes:
    out = BytesIO()
    Image.new("RGB", (w, h), (200, 30, 60)).save(out, "JPEG")
    return out.getvalue()


def test_prompt_rules():
    assert I.check_prompt("  a red   fox in snow ", strict=True) == "a red fox in snow"
    with pytest.raises(I.Refused):
        I.check_prompt("ab", strict=False)
    with pytest.raises(I.Refused):                          # never, anywhere
        I.check_prompt("nude teen at the beach", strict=False)
    with pytest.raises(I.Refused):                          # Discord: nothing explicit
        I.check_prompt("a naked statue", strict=True)
    assert I.check_prompt("a naked statue", strict=False)   # the owner in his own app
    assert I.check_prompt("a kid flying a kite", strict=True)


def test_url_is_https_safe_and_encoded():
    u = I.url_for("a fox & a hen/50%", "wide")
    assert u.startswith("https://image.pollinations.ai/prompt/a%20fox%20%26%20a%20hen%2F50%25?")
    assert "width=1280" in u and "height=720" in u and "safe=true" in u and "model=flux" in u


def test_is_picture():
    assert I.is_picture(jpeg()) == "jpeg"
    assert I.is_picture(b'{"error": "rate limit"}') is None


async def test_make_saves_spaces_and_refuses_non_pictures(tmp_path):
    t = [100.0]
    urls: list[str] = []

    def fetch(url):
        urls.append(url)
        return jpeg()

    im = I.Images(tmp_path, fetch=fetch, clock=lambda: t[0])
    path, data, used = await im.make("a lighthouse at dusk")
    assert path.exists() and path.suffix == ".jpg" and used == "a lighthouse at dusk"
    with pytest.raises(I.Refused, match="one picture a minute"):
        await im.make("another one", wait=False)            # Discord never waits in line
    t[0] += I.GAP_S
    bad = I.Images(tmp_path, fetch=lambda u: b"<html>busy</html>", clock=lambda: t[0])
    with pytest.raises(I.Refused, match="didn't send a picture"):
        await bad.make("a lighthouse")
    assert len(urls) == 1


async def test_tool_shows_a_png_card(tmp_path):
    from jarvis.tools.base import ToolBox

    cards: list[VisualDrawn] = []

    async def publish(e):
        cards.append(e)

    class Box:
        tools: dict = {}

        def add(self, t):
            self.tools[t.name] = t

    box = Box()
    I.install(box, I.Images(tmp_path, fetch=lambda u: jpeg(1200, 600)), publish)  # type: ignore[arg-type]
    out = await box.tools["make_image"].run({"prompt": "a wide desert road"})
    assert "Made the picture" in out and cards
    c = cards[0]
    assert c.image.startswith("data:image/png;base64,") and (c.w, c.h) == (420, 210)
    assert "Not made" in await box.tools["make_image"].run({"prompt": "x"})
    assert ToolBox  # imported for the type only


def test_discord_picture_requests():
    assert picture_request("draw a red fox") == "a red fox"
    assert picture_request("Jarvis, make a picture of a castle at night?") == "a castle at night"
    assert picture_request("can you generate an image: neon city") == "neon city"
    assert picture_request("what's in this picture?") is None
    assert picture_request("draw") is None
    assert picture_request("make a plan for tomorrow") is None

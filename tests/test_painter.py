"""Drawing in Paint: requests, tracing lines into strokes, and the drawing run (fake desktop)."""

import io

from PIL import Image, ImageDraw

from jarvis.screen import painter as P
from jarvis.screen.pointing import Control


def line_art() -> bytes:
    img = Image.new("RGB", (600, 600), "white")
    d = ImageDraw.Draw(img)
    d.ellipse((100, 100, 500, 500), outline="black", width=8)
    d.line((150, 300, 450, 300), fill="black", width=8)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def test_paint_requests_and_subjects():
    for t in ("draw a cat in paint", "I want you to paint me a dog in the paint app that is open",
              "open ms paint and draw a house", "can you sketch a car on paint"):
        assert P.paint_job(t), t
    for t in ("draw me a cat", "paint the wall blue", "make a picture of a dog"):
        assert not P.paint_job(t), t
    assert P.subject_of("can you draw me a big red dragon in paint please") == "a big red dragon"
    assert P.subject_of("draw in paint") == "a simple smiley face"


def test_lines_become_strokes_inside_the_box():
    strokes = P.strokes_from(line_art())
    assert 1 <= len(strokes) < 60 and sum(len(s) for s in strokes) > 200
    pts = [p for s in P.fit(strokes, (100, 200, 800, 400)) for p in s]
    assert all(300 <= x <= 700 and 200 <= y <= 600 for x, y in pts)   # centred square


class Desk:
    def __init__(self):
        self.did = []

    def focus(self, t):
        return "Untitled - Paint"

    def keys(self, vks):
        self.did.append("keys")

    def click(self, x, y, b, d):
        self.did.append(("click", x, y))

    def screen_size(self):
        return (1920, 1080)

    def drag(self, pts, step):
        self.did.append(("drag", len(pts)))


async def test_draws_in_the_open_paint_with_the_pencil():
    asked = []

    async def picture(prompt):
        asked.append(prompt)
        return line_art()

    async def reader():
        return "Untitled - Paint", [Control("Pencil", "Button", "", (300, 60, 30, 30))]
    desk = Desk()
    out = await P.Painter(desk, picture, reader, step_s=0).draw("a cat")
    assert "Drew a cat in Paint" in out and "no shading" in asked[0]
    assert ("click", 315, 75) in desk.did and any(d[0] == "drag" for d in desk.did if
                                                 isinstance(d, tuple))


async def test_esc_stops_drawing():
    async def picture(prompt):
        return line_art()

    async def reader():
        return "Paint", []
    desk = Desk()
    out = await P.Painter(desk, picture, reader, stop_pressed=lambda: True).draw("x")
    assert "Stopped" in out and not any(isinstance(d, tuple) and d[0] == "drag" for d in desk.did)

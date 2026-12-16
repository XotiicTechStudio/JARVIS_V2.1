"""Drawing in Microsoft Paint with the mouse, for real.

How: the free picture service makes a plain black line drawing of the subject, the dark lines
are turned into mouse strokes (no AI coordinates: small models can't draw by numbers), then
JARVIS opens Paint (or uses the one already open), picks the pencil and drags the mouse along
the strokes on the canvas.

Behind the Full PC control switch. Esc or the mouse in the top-left corner stops it between
strokes. Windows only (Paint).
"""

from __future__ import annotations

import asyncio
import io
import re
import sys
from collections.abc import Awaitable, Callable
from typing import Any

from jarvis.core.permissions import Risk
from jarvis.tools.base import Param, Tool, ToolBox

PREFIX = "paint_"
TOPIC = re.compile(r"\b(ms ?paint|paint app|in paint|on paint|with paint|using paint|paint)\b",
                   re.I)
# "draw a cat in paint", "paint me a dog in the paint app that is open"
_JOB = re.compile(r"\b(draw|paint|sketch|doodle)\b.*\b(in|on|with|using|into)\s+(the\s+)?"
                  r"(ms\s*)?paint\b|\b(ms\s*paint|paint app)\b.*\b(draw|sketch|doodle|paint)\b",
                  re.I | re.S)
MAX_SIDE = 200          # traced at this size (each pixel = one mouse step)
MAX_POINTS = 7000
STEP_S = 0.003          # between mouse moves while drawing

Strokes = list[list[tuple[float, float]]]


def paint_job(text: str) -> bool:
    return bool(_JOB.search(text))


def subject_of(text: str) -> str:
    """'can you draw me a big red dragon in paint please' -> 'a big red dragon'."""
    t = re.sub(r"\b(in|on|with|using|into)\s+(the\s+)?(ms\s*)?paint(\s+app)?\b.*$", "", text,
               flags=re.I | re.S)
    t = re.sub(r"^.*?\b(draw|paint|sketch|doodle)\b\s*(me\s+|us\s+)?", "", t, flags=re.I | re.S)
    t = re.sub(r"\b(please|for me|now|right now)\b", "", t, flags=re.I)
    return " ".join(t.split()).strip(" .,!?") or "a simple smiley face"


def line_prompt(subject: str) -> str:
    return (f"simple black line drawing of {subject}, clean thick black outlines only, pure "
            "white background, coloring book page, no shading, no fill, no text, centered")


def thin(mask: Any) -> Any:
    """Zhang-Suen thinning: lines become one pixel wide (so a thick line is one stroke)."""
    import numpy as np

    m = np.pad(mask.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            p2, p3, p4 = m[:-2, 1:-1], m[:-2, 2:], m[1:-1, 2:]
            p5, p6, p7 = m[2:, 2:], m[2:, 1:-1], m[2:, :-2]
            p8, p9 = m[1:-1, :-2], m[:-2, :-2]
            ring = [p2, p3, p4, p5, p6, p7, p8, p9, p2]
            b = sum(ring[:8])
            a = sum(((ring[k] == 0) & (ring[k + 1] == 1)).astype(np.uint8) for k in range(8))
            if step == 0:
                c = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)
            else:
                c = (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
            gone = (m[1:-1, 1:-1] == 1) & (b >= 2) & (b <= 6) & (a == 1) & c
            if gone.any():
                m[1:-1, 1:-1][gone] = 0
                changed = True
        if not changed:
            return m[1:-1, 1:-1].astype(bool)


def edges(data: bytes, max_side: int = MAX_SIDE) -> Any:
    """The outlines of a picture as a one-pixel mask (shading and fills left out)."""
    import numpy as np
    from PIL import Image, ImageFilter

    img = Image.open(io.BytesIO(data)).convert("L")
    img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    e = np.asarray(img.filter(ImageFilter.GaussianBlur(0.8)).filter(ImageFilter.FIND_EDGES),
                   dtype=np.float32)
    h, w = e.shape
    e[:3, :], e[-3:, :], e[:, :3], e[:, -3:] = 0, 0, 0, 0        # frame lines
    e[int(h * 0.90):, int(w * 0.62):] = 0                       # the service's logo corner
    level = max(28.0, float(np.percentile(e, 90)))
    return thin(e > level)


def strokes_from(data: bytes, max_side: int = MAX_SIDE) -> Strokes:
    """A picture's outlines -> strokes of points from 0 to 1 (x, y), in drawing order."""
    import numpy as np

    mask = edges(data, max_side)
    h, w = mask.shape
    left = mask.copy()
    out: Strokes = []
    order = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys.tolist(), xs.tolist(), strict=True):
        if not left[y0, x0]:
            continue
        y, x = y0, x0
        line = []
        heading = 0
        while True:
            left[y, x] = False
            line.append((x / max(1, w - 1), y / max(1, h - 1)))
            for k in (0, 1, 7, 2, 6, 3, 5, 4):   # keep going the same way when possible
                dy, dx = order[(heading + k) % 8]
                ny, nx = y + dy, x + dx
                if 0 <= ny < h and 0 <= nx < w and left[ny, nx]:
                    heading = (heading + k) % 8
                    y, x = ny, nx
                    break
            else:
                break
        if len(line) >= 4:
            out.append(line)
        if sum(map(len, out)) > MAX_POINTS:
            break
    return out


def fit(strokes: Strokes, box: tuple[int, int, int, int]) -> list[list[tuple[int, int]]]:
    """Strokes into a screen box (x, y, w, h), same shape, centred."""
    bx, by, bw, bh = box
    side = min(bw, bh)
    ox, oy = bx + (bw - side) // 2, by + (bh - side) // 2
    return [[(ox + round(px * side), oy + round(py * side)) for px, py in s] for s in strokes]


def canvas_box(controls: list[Any], screen: tuple[int, int]) -> tuple[int, int, int, int]:
    """Where to draw: Paint's canvas if UI Automation names it, else a safe middle area."""
    sw, sh = screen
    for c in controls:
        if "canvas" in c.name.lower() and c.rect[2] > 200 and c.rect[3] > 200:
            x, y, w, h = c.rect
            pad = int(min(w, h) * 0.08)
            return x + pad, y + pad, w - 2 * pad, h - 2 * pad
    return int(sw * 0.06), int(sh * 0.30), int(sw * 0.42), int(sh * 0.42)


class Painter:
    def __init__(self, desk: Any, picture: Callable[[str], Awaitable[bytes]],
                 reader: Callable[[], Awaitable[tuple[str, list[Any]]]],
                 stop_pressed: Callable[[], bool] = lambda: False, step_s: float = STEP_S
                 ) -> None:
        self.desk, self.picture, self.reader = desk, picture, reader
        self.stop_pressed, self.step_s = stop_pressed, step_s
        self.last_box: tuple[int, int, int, int] | None = None   # canvas of the last drawing

    async def draw(self, subject: str) -> str:
        from jarvis.tools.control import VK_NAMES
        from jarvis.tools.desk_unix import Aborted

        try:
            data = await self.picture(line_prompt(subject))
        except Exception as e:  # noqa: BLE001 - the service refused or is down
            return f"Not drawn: couldn't get a line drawing to copy ({e})."
        strokes = await asyncio.to_thread(strokes_from, data)
        if not strokes:
            return "Not drawn: the line drawing came back empty."
        front = await asyncio.to_thread(self.desk.focus, "Paint")
        if not front:
            await asyncio.to_thread(self.desk.start, "mspaint")
            for _ in range(20):
                await asyncio.sleep(0.5)
                front = await asyncio.to_thread(self.desk.focus, "Paint")
                if front:
                    break
            if not front:
                return "Not drawn: Paint didn't open."
            await asyncio.sleep(1.0)
        await asyncio.to_thread(self.desk.keys, [VK_NAMES["win"], VK_NAMES["up"]])  # maximise
        await asyncio.sleep(0.8)
        try:
            _, controls = await self.reader()
        except (RuntimeError, OSError, ValueError):
            controls = []
        pencil = next((c for c in controls if c.name.strip().lower() == "pencil"), None)
        if pencil is not None:
            x, y, w, h = pencil.rect
            await asyncio.to_thread(self.desk.click, x + w // 2, y + h // 2, "left", False)
            await asyncio.sleep(0.3)
        box = canvas_box(controls, self.desk.screen_size())
        self.last_box = box
        lines = fit(strokes, box)
        done = 0
        try:
            for line in lines:
                if self.stop_pressed():
                    return f"Stopped: you pressed Esc ({done} of {len(lines)} strokes drawn)."
                await asyncio.to_thread(self.desk.drag, line, self.step_s)
                done += 1
        except Aborted as e:
            return f"Stopped: {e} ({done} of {len(lines)} strokes drawn)."
        return (f"Drew {subject} in Paint: {len(lines)} strokes, traced from a line drawing. "
                "It isn't saved: save it in Paint if you want to keep it.")


    def canvas_png(self) -> bytes:
        """A PNG of just the Paint canvas where the last drawing went (nothing else on the
        screen). ValueError when nothing was drawn yet."""
        import io

        from PIL import Image

        if self.last_box is None:
            raise ValueError("nothing drawn yet")
        w, h, raw = self.desk.screenshot()
        shot = Image.frombuffer("RGBA", (w, h), raw, "raw", "BGRA", 0, 1).convert("RGB")
        x, y, bw, bh = self.last_box
        pad = 12
        crop = shot.crop((max(0, x - pad), max(0, y - pad), min(w, x + bw + pad),
                          min(h, y + bh + pad)))
        out = io.BytesIO()
        crop.save(out, "PNG")
        return out.getvalue()


def install(box: ToolBox, enabled: Callable[[], Awaitable[bool]], painter: Painter) -> None:
    async def run(a: dict[str, Any]) -> str:
        if not await enabled():
            return ("Not done: full PC control is off. The user can turn it on in "
                    "Settings > PC control.")
        if sys.platform != "win32":
            return "Not done: drawing in Paint needs Windows."
        return await painter.draw(str(a["subject"]))

    box.add(Tool(
        "paint_draw", "Draw something in Microsoft Paint with the mouse (opens Paint, or uses "
        "the Paint already open). Use when the user asks to draw or paint IN PAINT; for a "
        "picture without Paint use make_image.", Risk.MONITOR, run,
        {"subject": Param("string", "What to draw, e.g. 'a cat sitting'", max_len=200)},
        ("subject",), summary=lambda a: f"Draw in Paint: {str(a.get('subject'))[:60]}"))

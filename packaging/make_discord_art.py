"""Draws the Discord panel art with Pillow (build-time only; JARVIS doesn't need Pillow to run):
- reactor.gif: looping arc reactor (spinning segments, pulsing core) for the panel
- icons/jv_*.png: line icons uploaded as the bot's own app emojis (button icons, no emoji)

Run: .venv\\Scripts\\python packaging\\make_discord_art.py"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "src" / "jarvis" / "assets" / "discord"
RED = (255, 40, 62, 255)
DEEP = (150, 12, 30, 255)
HOT = (255, 225, 230, 255)
BG = (14, 3, 6, 255)
SS = 4  # supersampling


def reactor_frame(t: float, size: int = 160) -> Image.Image:
    s = size * SS
    c = s / 2
    img = Image.new("RGBA", (s, s), BG)
    d = ImageDraw.Draw(img)
    for g in range(0, s, 16 * SS):  # faint HUD grid
        d.line([(g, 0), (g, s)], fill=(34, 6, 10, 255), width=SS)
        d.line([(0, g), (s, g)], fill=(34, 6, 10, 255), width=SS)
    pulse = 0.5 + 0.5 * math.sin(t * 2 * math.pi)
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gr = s * (0.30 + 0.03 * pulse)
    gd.ellipse([c - gr, c - gr, c + gr, c + gr], fill=(255, 30, 55, int(120 + 80 * pulse)))
    glow = glow.filter(ImageFilter.GaussianBlur(s * 0.08))
    img.alpha_composite(glow)
    d = ImageDraw.Draw(img)
    r = s * 0.44
    d.ellipse([c - r, c - r, c + r, c + r], outline=RED, width=int(s * 0.035))
    r1, r2, rot = s * 0.27, s * 0.38, t * 36.0
    for i in range(10):
        a0 = math.radians(i * 36 + 5 + rot)
        a1 = math.radians(i * 36 + 31 + rot)
        pts = [(c + r1 * math.cos(a0), c + r1 * math.sin(a0)),
               (c + r2 * math.cos(a0), c + r2 * math.sin(a0)),
               (c + r2 * math.cos(a1), c + r2 * math.sin(a1)),
               (c + r1 * math.cos(a1), c + r1 * math.sin(a1))]
        d.polygon(pts, fill=RED)
    r = s * 0.235
    d.ellipse([c - r, c - r, c + r, c + r], outline=DEEP, width=int(s * 0.022))
    core_r = s * (0.175 + 0.012 * pulse)
    steps = 24
    for k in range(steps, 0, -1):  # radial gradient: red edge -> hot centre
        f = k / steps
        col = tuple(int(HOT[j] + (RED[j] - HOT[j]) * f) for j in range(3)) + (255,)
        rr = core_r * f
        d.ellipse([c - rr, c - rr, c + rr, c + rr], fill=col)
    return img.resize((size, size), Image.LANCZOS)


def write_reactor() -> Path:
    frames = [reactor_frame(i / 36).convert("RGB") for i in range(36)]
    pal = [f.quantize(colors=128, method=Image.Quantize.MEDIANCUT) for f in frames]
    path = OUT / "reactor.gif"
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=40, loop=0,
                optimize=False, disposal=1)
    return path


# --- icons: simple line art, crimson with a soft glow, transparent ---------------------------
def icon(draw_fn) -> Image.Image:  # type: ignore[no-untyped-def]
    s = 128 * SS
    art = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(art), s, max(1, int(s * 0.085)))
    glow = art.filter(ImageFilter.GaussianBlur(s * 0.03))
    out = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    out.alpha_composite(glow)
    out.alpha_composite(art)
    return out.resize((128, 128), Image.LANCZOS)


def _ring(d, s, w, frac=0.36, col=RED):  # type: ignore[no-untyped-def]
    c, r = s / 2, s * frac
    d.ellipse([c - r, c - r, c + r, c + r], outline=col, width=w)


def i_normal(d, s, w):  # type: ignore[no-untyped-def]
    _ring(d, s, w)
    d.line([(s * .33, s * .52), (s * .45, s * .64), (s * .68, s * .38)], fill=HOT, width=w,
           joint="curve")


def i_naughty(d, s, w):  # type: ignore[no-untyped-def]  # a flame
    pts = [(s * .5, s * .1), (s * .68, s * .38), (s * .76, s * .62), (s * .66, s * .82),
           (s * .5, s * .9), (s * .34, s * .82), (s * .24, s * .62), (s * .34, s * .42),
           (s * .42, s * .52), (s * .44, s * .3)]
    d.polygon(pts, outline=RED, width=w)
    d.ellipse([s * .42, s * .6, s * .58, s * .8], fill=HOT)


def i_funny(d, s, w):  # type: ignore[no-untyped-def]
    _ring(d, s, w)
    d.arc([s * .32, s * .3, s * .68, s * .7], 20, 160, fill=HOT, width=w)
    for x in (.4, .6):
        d.ellipse([s * x - s * .04, s * .36, s * x + s * .04, s * .44], fill=HOT)


def i_brain(d, s, w):  # type: ignore[no-untyped-def]  # a chip
    d.rounded_rectangle([s * .28, s * .28, s * .72, s * .72], radius=s * .06, outline=RED,
                        width=w)
    d.rectangle([s * .42, s * .42, s * .58, s * .58], fill=HOT)
    for k in (.38, .5, .62):
        for a, b in (((k, .12), (k, .26)), ((k, .74), (k, .88)), ((.12, k), (.26, k)),
                     ((.74, k), (.88, k))):
            d.line([(s * a[0], s * a[1]), (s * b[0], s * b[1])], fill=RED, width=w // 2)


def i_voice(d, s, w):  # type: ignore[no-untyped-def]  # sound bars
    for x, h in ((.22, .2), (.36, .4), (.5, .6), (.64, .4), (.78, .2)):
        d.line([(s * x, s * (.5 - h / 2)), (s * x, s * (.5 + h / 2))],
               fill=HOT if x == .5 else RED, width=w)


def i_refresh(d, s, w):  # type: ignore[no-untyped-def]
    d.arc([s * .2, s * .2, s * .8, s * .8], 40, 330, fill=RED, width=w)
    d.polygon([(s * .7, s * .12), (s * .86, s * .34), (s * .6, s * .36)], fill=HOT)


def i_friend(d, s, w):  # type: ignore[no-untyped-def]  # two heads
    for x, col in ((.36, RED), (.64, HOT)):
        d.ellipse([s * (x - .1), s * .24, s * (x + .1), s * .44], outline=col, width=w)
        d.arc([s * (x - .18), s * .5, s * (x + .18), s * .9], 200, 340, fill=col, width=w)


def i_stop(d, s, w):  # type: ignore[no-untyped-def]
    _ring(d, s, w)
    d.rounded_rectangle([s * .38, s * .38, s * .62, s * .62], radius=s * .03, fill=HOT)


def i_trash(d, s, w):  # type: ignore[no-untyped-def]
    d.line([(s * .22, s * .28), (s * .78, s * .28)], fill=RED, width=w)
    d.line([(s * .42, s * .2), (s * .58, s * .2)], fill=RED, width=w)
    d.polygon([(s * .3, s * .34), (s * .7, s * .34), (s * .65, s * .84), (s * .35, s * .84)],
              outline=RED, width=w)
    for x in (.44, .56):
        d.line([(s * x, s * .45), (s * x, s * .74)], fill=HOT, width=w // 2)


def i_leave(d, s, w):  # type: ignore[no-untyped-def]  # door + arrow out
    d.line([(s * .45, s * .2), (s * .22, s * .2), (s * .22, s * .8), (s * .45, s * .8)],
           fill=RED, width=w, joint="curve")
    d.line([(s * .4, s * .5), (s * .82, s * .5)], fill=HOT, width=w)
    d.polygon([(s * .86, s * .5), (s * .7, s * .36), (s * .7, s * .64)], fill=HOT)


def i_status(d, s, w):  # type: ignore[no-untyped-def]  # heartbeat line
    _ring(d, s, w // 2 + 1, .42, DEEP)
    d.line([(s * .14, s * .52), (s * .36, s * .52), (s * .44, s * .3), (s * .56, s * .74),
            (s * .64, s * .52), (s * .86, s * .52)], fill=HOT, width=w, joint="curve")


ICONS = {"jv_normal": i_normal, "jv_naughty": i_naughty, "jv_funny": i_funny,
         "jv_brain": i_brain, "jv_voice": i_voice, "jv_refresh": i_refresh,
         "jv_friend": i_friend, "jv_stop": i_stop, "jv_trash": i_trash, "jv_leave": i_leave,
         "jv_status": i_status}


if __name__ == "__main__":
    (OUT / "icons").mkdir(parents=True, exist_ok=True)
    print("wrote", write_reactor())
    for name, fn in ICONS.items():
        icon(fn).save(OUT / "icons" / f"{name}.png")
    sheet = Image.new("RGBA", (128 * len(ICONS), 128), (30, 31, 34, 255))
    for i, name in enumerate(ICONS):
        sheet.alpha_composite(Image.open(OUT / "icons" / f"{name}.png"), (128 * i, 0))
    root = Path(__file__).resolve().parents[1]
    sheet.save(root / "docs" / "release" / "bot-art" / "icons-preview.png")
    print("icons:", len(ICONS))

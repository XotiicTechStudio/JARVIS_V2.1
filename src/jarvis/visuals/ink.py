"""Glowing glass cards drawn to pictures: what the draw tool's checked marks look like.

Ported from Roamies' showcase/roamies/glass.js and ink.js (https://github.com/KenKaiii/Roamies,
Ken Kai, AGPL-3.0): the palette, the card chrome and header, and each card's layout (card, note,
list, mindmap, clip, sources, graph, legend, timeline, flow, table, bars). Changes: Python and
Pillow instead of a canvas overlay; each card is a still picture (no typing-in animation, no
clicks: a list's ring can't be ticked, a mind map shows every branch open); the font is Martian
Mono (SIL Open Font License, fonts/OFL-MartianMono.txt), as in Roamies; a line graph of values far
from zero (prices) uses their own range instead of starting at zero.
"""

from __future__ import annotations

import base64
import io
import math
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from jarvis.visuals import draw as D

# --- the palette: glass.js's layout, in JARVIS's crimson (Roamies' cards are teal) -------------
ACC, HOT, MID, DEEP = "#ff4d63", "#fff0f2", "#e8102c", "#6e0f1e"
TEXT, DIM, CORAL, BORDER, PANEL = "#f4eef0", "#b39aa0", "#ff9a7a", "#a3283c", "#12040a"
GLASS = (16, 5, 9)
GLASS_ALPHA = 0.94
EDGE = (42, 4, 12, 153)
RADIUS = 12
LIME, AMBER, SKY, LILAC = "#b6f36b", "#ffcf5c", "#7cc8ff", "#b9a4ff"
DATA = [ACC, AMBER, SKY, LILAC, LIME, CORAL]  # chart series: crimson first, then clear contrasts
TONE = {
    "accent": ACC,
    "teal": "#4fd8c4",
    "amber": AMBER,
    "coral": CORAL,
    "lilac": LILAC,
    "sky": SKY,
    "lime": LIME,
    "red": "#ff5a5a",
    "white": HOT,
}
MAX_H = 620  # the tallest a card is laid out for before it tries a wider layout
SS = 4  # drawn at 4x, handed out at 2x: smooth edges on any screen
OUT = 2
MARGIN = 12  # room round the card for its shadow


def tone(name: str | None, default: str = ACC) -> str:
    return TONE.get(name or "", default)


def rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def rgba(h: str, a: float) -> tuple[int, int, int, int]:
    return (*rgb(h), round(255 * a))


# --- fonts -------------------------------------------------------------------------------------
FONT_DIR = Path(__file__).with_name("fonts")
MARTIAN = FONT_DIR / "martian-mono.woff2"
FALLBACKS = {
    "win32": ["C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/CascadiaMono.ttf"],
    "darwin": ["/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Monaco.ttf"],
    "linux": ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"],
}


@lru_cache(maxsize=64)
def font(weight: int, size: float) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Martian Mono at a weight (100 to 800) and size in points, drawn at SS times."""
    px = max(1, round(size * SS))
    if MARTIAN.is_file():
        try:
            f = ImageFont.truetype(str(MARTIAN), px)
            f.set_variation_by_axes([weight, 112])
            return f
        except (OSError, ValueError):
            pass
    plat = "linux" if sys.platform.startswith("linux") else sys.platform
    for p in FALLBACKS.get(plat, []):
        bold = p.replace("consola.ttf", "consolab.ttf") if weight >= 600 else p
        for cand in (bold, p):
            if Path(cand).is_file():
                try:
                    return ImageFont.truetype(cand, px)
                except OSError:
                    continue
    return ImageFont.load_default(px)


def BODY() -> Any:  # noqa: N802 (named as in ink.js)
    return font(400, 13)


def SMALL() -> Any:  # noqa: N802
    return font(400, 11)


def text_w(s: str, f: Any) -> float:
    return float(f.getlength(str(s))) / SS


def wrap_rows(s: Any, w: float, f: Any, mx: float = math.inf) -> list[str]:
    """Lines of at most w points (a word wider than a line is broken, with a hyphen).

    Past mx rows the last one ends in …"""

    def fits(t: str) -> bool:
        return text_w(t, f) <= w

    rows: list[str] = []
    for para in str(s if s is not None else "").split("\n"):
        row = ""
        for wd in para.split():
            tr = f"{row} {wd}" if row else wd
            if fits(tr):
                row = tr
                continue
            if row:
                rows.append(row)
                row = ""
            while not fits(wd) and len(wd) > 1:  # broken with a hyphen, never 1 letter on
                k = len(wd) - 1
                while k > 1 and not fits(wd[:k] + "-"):
                    k -= 1
                k = min(k, len(wd) - 3) if len(wd) > 5 else k  # 3+ letters go on
                rows.append(wd[:k] + ("-" if k > 1 and wd[k - 1].isalpha() else ""))
                wd = wd[k:]
            row = wd
        rows.append(row)
    if len(rows) > mx:
        n = int(mx)
        full = f"{rows[n - 1]} {' '.join(rows[n:])}"
        del rows[n:]
        last = full
        while last and not fits(f"{last}…"):
            last = last[:-1]
        sp = last.rfind(" ")
        if len(full) > len(last) and full[len(last)] != " " and sp > len(last) * 0.6:
            last = last[:sp]
        rows[n - 1] = f"{last.rstrip()}…"
    return rows


def ellipsize(s: str, w: float, f: Any) -> str:
    s = str(s)
    if text_w(s, f) <= w:
        return s
    lo, hi = 0, len(s)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if text_w(s[:mid].rstrip() + "…", f) <= w:
            lo = mid
        else:
            hi = mid - 1
    return s[:lo].rstrip() + "…"


# --- the canvas --------------------------------------------------------------------------------
_DRAWS = ("text", "line", "rectangle", "rounded_rectangle", "ellipse", "polygon", "arc",
          "pieslice", "chord", "point", "multiline_text", "regular_polygon")


class _Rec:
    """An ImageDraw that also notes where each mark lands, in drawing order, so a window can
    draw the card out live (marks appearing one after another, as Roamies' canvas does)."""

    def __init__(self, draw: ImageDraw.ImageDraw, ops: list[list[float]]) -> None:
        self._d, self._ops = draw, ops

    def __getattr__(self, name: str) -> Any:
        fn = getattr(self._d, name)
        if name not in _DRAWS:
            return fn

        def drawn(*a: Any, **k: Any) -> Any:
            try:
                if name in ("text", "multiline_text"):
                    kw = {x: k[x] for x in ("font", "anchor") if x in k}
                    box = list(self._d.textbbox(a[0], a[1] if len(a) > 1 else k.get("text", ""),
                                                **kw))
                else:
                    xy = a[0] if a else k.get("xy")
                    nums: list[float] = []
                    for v in (xy if isinstance(xy, (list, tuple)) else []):
                        nums.extend(v if isinstance(v, (list, tuple)) else [v])
                    xs, ys = nums[0::2], nums[1::2]
                    w = float(k.get("width") or 1)
                    box = [min(xs) - w, min(ys) - w, max(xs) + w, max(ys) + w]
                self._ops.append([float(v) for v in box])
            except (TypeError, ValueError, IndexError):
                pass
            return fn(*a, **k)
        return drawn


def strokes_of(ops: list[list[float]], size: tuple[int, int], cap: int = 90) -> list[list[float]]:
    """The marks as boxes (0-1 of the picture), in drawing order; a mark drawn again on the same
    spot (a pen's edge, glow and colour) counts once, and very many are merged in pairs."""
    W, H = size
    out: list[list[float]] = []
    for x0, y0, x1, y1 in ops:
        b = [max(0.0, x0 / W), max(0.0, y0 / H), min(1.0, x1 / W), min(1.0, y1 / H)]
        if b[2] <= b[0] or b[3] <= b[1] or (b[2] - b[0]) * (b[3] - b[1]) > 0.6:
            continue   # nothing, or a whole-card fill (that's the glass, already shown)
        if out and all(abs(u - v) < 0.012 for u, v in zip(out[-1], b, strict=True)):
            continue
        out.append(b)
    while len(out) > cap:
        out = [[min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
               for a, b in zip(out[0::2], out[1::2] + [out[-1]], strict=False)]
    return [[round(v, 4) for v in b] for b in out]


class Ink:
    """A card's inside, drawn at SS times in card points (0, 0 = the card's top left)."""

    def __init__(self, w: float, h: float) -> None:
        self.w, self.h = w, h
        size = (round((w + 2 * MARGIN) * SS), round((h + 2 * MARGIN) * SS))
        self.img = Image.new("RGB", size, GLASS)
        self.glow = Image.new("RGB", size, (0, 0, 0))
        self.ops: list[list[float]] = []
        self.d: Any = _Rec(ImageDraw.Draw(self.img, "RGBA"), self.ops)
        self.g = ImageDraw.Draw(self.glow, "RGBA")

    @staticmethod
    def p(v: float) -> float:
        return (v + MARGIN) * SS

    def pt(self, x: float, y: float) -> tuple[float, float]:
        return self.p(x), self.p(y)

    def box(self, x: float, y: float, w: float, h: float) -> list[float]:
        return [self.p(x), self.p(y), self.p(x + w), self.p(y + h)]

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: Any = None,
        radius: float = RADIUS,
        outline: Any = None,
        width: float = 1,
    ) -> None:
        if w <= 0 or h <= 0:
            return
        r = min(radius, w / 2, h / 2) * SS
        self.d.rounded_rectangle(
            self.box(x, y, w, h),
            radius=r,
            fill=fill,
            outline=outline,
            width=max(1, round(width * SS)) if outline else 0,
        )

    def poly(
        self,
        pts: list[tuple[float, float]],
        fill: Any = None,
        outline: Any = None,
        width: float = 1,
    ) -> None:
        self.d.polygon(
            [self.pt(x, y) for x, y in pts],
            fill=fill,
            outline=outline,
            width=max(1, round(width * SS)),
        )

    def dot(self, x: float, y: float, r: float, color: Any) -> None:
        self.d.ellipse([self.p(x - r), self.p(y - r), self.p(x + r), self.p(y + r)], fill=color)

    def ring(self, x: float, y: float, r: float, color: Any, width: float = 2) -> None:
        self.d.ellipse(
            [self.p(x - r), self.p(y - r), self.p(x + r), self.p(y + r)],
            outline=color,
            width=max(1, round(width * SS)),
        )
        self.g.ellipse(
            [self.p(x - r), self.p(y - r), self.p(x + r), self.p(y + r)],
            outline=rgba(color, 0.7) if isinstance(color, str) else color,
            width=max(1, round(width * SS)),
        )

    def text(self, s: str, x: float, y: float, f: Any, color: Any, anchor: str = "start") -> float:
        """Text centred on y (as the canvas's middle baseline); anchor start, middle or end."""
        a = {"start": "lm", "middle": "mm", "end": "rm"}[anchor]
        self.d.text(self.pt(x, y), str(s), font=f, fill=color, anchor=a)
        return text_w(s, f)

    def rows(
        self,
        rows: list[str],
        x: float,
        y: float,
        lh: float,
        f: Any,
        color: Any,
        anchor: str = "start",
    ) -> None:
        for i, r in enumerate(rows):
            self.text(r, x, y + i * lh, f, color, anchor)

    def pen(self, pts: list[tuple[float, float]], color: str, w: float = 2.2) -> None:
        """The pen's stroke: a dark edge, then the colour with a soft glow."""
        if len(pts) < 2:
            return
        xy = [self.pt(x, y) for x, y in pts]
        for draw, col, width in (
            (self.d, EDGE, w + 2),
            (self.g, rgba(color, 0.7), w + 1),
            (self.d, color, w),
        ):
            px = max(1, round(width * SS))
            draw.line(xy, fill=col, width=px, joint="curve")
            for cx, cy in (xy[0], xy[-1]):  # round ends
                draw.ellipse([cx - px / 2, cy - px / 2, cx + px / 2, cy + px / 2], fill=col)

    def header(self, title: str) -> None:
        """The bar along the top: the card's name and a line under it."""
        self.d.rectangle(self.box(10, 26, self.w - 20, 1 / SS * 4), fill=DEEP)
        f = font(500, 11)
        self.text(ellipsize(title, self.w - 40, f), 14, 13, f, TEXT)

    def finish(self, edge: str = BORDER) -> tuple[bytes, float, float]:
        """The card as a PNG at OUT times: shadow, glass, the drawing and its glow.

        Returns (png, w, h)
        with w and h in points, margin included."""
        W, H = self.img.size
        glow = self.glow.filter(ImageFilter.GaussianBlur(3 * SS))
        from PIL import ImageChops

        inside = ImageChops.screen(self.img, glow)
        # the border on top of everything, so glow never covers it
        bd = ImageDraw.Draw(inside)
        bd.rounded_rectangle(
            self.box(0, 0, self.w, self.h), radius=RADIUS * SS, outline=edge, width=SS
        )
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            self.box(0, 0, self.w, self.h), radius=RADIUS * SS, fill=round(255 * GLASS_ALPHA)
        )
        # shadow: small, blurred, under the card (shadowBlur 12, offset 4, black at .26)
        small = (max(1, W // SS), max(1, H // SS))
        sh = Image.new("L", small, 0)
        ImageDraw.Draw(sh).rounded_rectangle(
            [MARGIN, MARGIN + 4, MARGIN + self.w, MARGIN + 4 + self.h],
            radius=RADIUS,
            fill=round(255 * 0.26),
        )
        sh = sh.filter(ImageFilter.GaussianBlur(6)).resize((W, H), Image.Resampling.BILINEAR)
        out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        out.putalpha(sh)
        card = inside.convert("RGBA")
        card.putalpha(mask)
        out = Image.alpha_composite(out, card)
        w2, h2 = round((self.w + 2 * MARGIN) * OUT), round((self.h + 2 * MARGIN) * OUT)
        out = out.resize((w2, h2), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        out.save(buf, "PNG", optimize=True)
        return buf.getvalue(), self.w + 2 * MARGIN, self.h + 2 * MARGIN


def bezier(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
    n: int = 16,
) -> list[tuple[float, float]]:
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append(
            (
                u**3 * a[0] + 3 * u * u * t * b[0] + 3 * u * t * t * c[0] + t**3 * d[0],
                u**3 * a[1] + 3 * u * u * t * b[1] + 3 * u * t * t * c[1] + t**3 * d[1],
            )
        )
    return out


def _overlap(a: list[float], b: list[float]) -> float:
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0


def _inside(r: list[float], x: float, y: float) -> bool:
    return r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]


def _grow(r: list[float], k: float) -> list[float]:
    return [r[0] - k, r[1] - k, r[2] + 2 * k, r[3] + 2 * k]


# --- the cards (ink.js) ------------------------------------------------------------------------
@dataclass
class Card:
    w: float
    h: float
    title: str | None  # None: no header bar
    paint: Callable[[Ink, float], None]  # ink, y of the content's top
    edge: str = BORDER


def _sources_rows(srcs: list[dict[str, str]], w: float) -> list[list[tuple[float, str]]]:
    f = SMALL()
    rows: list[list[tuple[float, str]]] = [[]]
    cx = text_w("Sources", f) + 14
    for s in srcs:
        name = ellipsize(s["name"], w - 60, f)
        nw = text_w(name, f) + 36
        if cx + nw > w and rows[-1]:
            rows.append([])
            cx = text_w("Sources", f) + 14
        rows[-1].append((cx, name))
        cx += nw
    return rows


def _paint_sources(ink: Ink, rows: list[list[tuple[float, str]]], x: float, y: float) -> None:
    f = SMALL()
    ink.text("Sources", x, y - 4, f, DIM)
    for k, row in enumerate(rows):
        yy = y + k * 30
        for cx, name in row:
            nw = text_w(name, f) + 36
            ink.rect(x + cx - 6, yy - 16, nw - 8, 24, fill=rgba(ACC, 0.08))
            ink.dot(x + cx + 6, yy - 4, 3, MID)
            ink.text(name, x + cx + 16, yy - 4, f, ACC)


def card_card(m: dict[str, Any]) -> Card:
    head_f, body = font(600, 20), BODY()
    srcs = m.get("sources") or []

    def lay(w: float) -> dict[str, Any]:
        heads = wrap_rows(m["heading"], w - 40, head_f) if m.get("heading") else []
        head = len(heads) * 26 + 14 if heads else 0
        rows = wrap_rows(m["text"], w - 40, body) if m.get("text") else []
        items = [wrap_rows(it, w - 64, body) for it in m.get("items") or []]
        src = _sources_rows(srcs, w - 40) if srcs else []
        h = (
            26
            + 18
            + head
            + len(rows) * 19
            + (10 if rows and items else 0)
            + sum(len(r) * 19 + 6 for r in items)
            + (len(src) * 30 if srcs else 0)
            + 14
        )
        return {
            "w": w,
            "heads": heads,
            "head": head,
            "rows": rows,
            "items": items,
            "src": src,
            "h": h,
        }

    L = lay(340)
    for wide in (440, 560):
        if L["h"] > MAX_H:
            L = lay(wide)
    col = tone(m.get("tone"))

    def paint(ink: Ink, y: float) -> None:
        yy = y + 18
        for i, r in enumerate(L["heads"]):
            ink.text(r, 20, yy + 18 + i * 26, head_f, TEXT)
        yy += L["head"]
        ink.rows(L["rows"], 20, yy + 6, 19, body, TEXT)
        yy += len(L["rows"]) * 19 + (10 if L["rows"] and L["items"] else 0)
        for r in L["items"]:
            ink.dot(27, yy + 1, 3, col)
            ink.rows(r, 40, yy + 6, 19, body, TEXT)
            yy += len(r) * 19 + 6
        if L["src"]:
            _paint_sources(ink, L["src"], 20, y + L["h"] - 26 - 18 - (len(L["src"]) - 1) * 30)

    return Card(L["w"], L["h"], m.get("title") or "answer", paint)


def card_note(m: dict[str, Any]) -> Card:
    f = font(500, 13)
    narrow = wrap_rows(m["text"], 210 - 28, f)
    w = 320 if len(narrow) > 12 else 210
    rows = narrow if w == 210 else wrap_rows(m["text"], w - 28, f)
    col = tone(m.get("tone"))

    def paint(ink: Ink, y: float) -> None:
        ink.rect(14, y + 10, 32, 3, fill=col, radius=1.5)
        ink.rows(rows, 14, y + 32, 19, f, TEXT)

    return Card(w, 40 + len(rows) * 19, None, paint, edge=col)


def card_list(m: dict[str, Any]) -> Card:
    tf, body = font(600, 18), BODY()

    def lay(w: float) -> dict[str, Any]:
        title = wrap_rows(m.get("title") or "list", w - 36, tf)
        items = [wrap_rows(it, w - 58, body) for it in m["items"]]
        tops, yy = [], 50 + (len(title) - 1) * 24
        for r in items:
            tops.append(yy)
            yy += len(r) * 19 + 11
        return {"w": w, "title": title, "items": items, "tops": tops, "h": 26 + yy + 10}

    L = lay(280)
    for wide in (360, 440):
        if L["h"] > MAX_H or any(len(r) > 3 for r in L["items"]):
            L = lay(wide)
    col = tone(m.get("tone"))

    def paint(ink: Ink, y: float) -> None:
        ink.rows(L["title"], 18, y + 30, 24, tf, TEXT)
        for r, top in zip(L["items"], L["tops"], strict=True):
            ink.ring(24, y + top + 6, 6, col, 2.4)
            ink.rows(r, 40, y + top + 11, 19, body, TEXT)

    return Card(L["w"], L["h"], "list", paint)


def card_clip(m: dict[str, Any]) -> Card:
    tf, cf = font(700, 18), font(400, 12)

    def lay(w: float) -> dict[str, Any]:
        title = wrap_rows(m["title"], w - 36, tf)
        rows = wrap_rows(m["text"], w - 36, cf)
        return {
            "w": w,
            "title": title,
            "rows": rows,
            "h": 26 + 62 + (len(title) - 1) * 22 + len(rows) * 18,
        }

    L = lay(320)
    if L["h"] > MAX_H or len(L["rows"]) > 14:
        L = lay(420)
    top = 56 + (len(L["title"]) - 1) * 22

    def paint(ink: Ink, y: float) -> None:
        ink.rect(9, y + top - 10, 2, 14 + (len(L["rows"]) - 1) * 18, fill=BORDER, radius=1)
        ink.rows(L["title"], 18, y + 30, 22, tf, TEXT)
        ink.rows(L["rows"], 18, y + top, 18, cf, DIM)

    return Card(L["w"], L["h"], m.get("label") or "clipping", paint)


def card_sources(m: dict[str, Any]) -> Card:
    w = 360
    rows = _sources_rows(m["sources"], w - 36)

    def paint(ink: Ink, y: float) -> None:
        _paint_sources(ink, rows, 18, y + 25)

    return Card(w, 26 + 40 + (len(rows) - 1) * 30, "sources", paint)


def card_legend(m: dict[str, Any]) -> Card:
    f, max_w = SMALL(), 420
    at, cx, row, widest = [], 18.0, 0, 0.0
    for k in m["keys"]:
        t = ellipsize(k["text"], max_w - 54, f)
        kw = text_w(t, f) + 32
        if cx > 18 and cx + kw > max_w - 4:
            row += 1
            cx = 18
        at.append((cx, row, t))
        cx += kw
        widest = max(widest, cx)
    w = min(max_w, widest + 4)

    def paint(ink: Ink, y: float) -> None:
        for k, (kx, r, t) in zip(m["keys"], at, strict=True):
            ky = y + 20 + r * 22
            ink.dot(kx + 4, ky, 4, tone(k["tone"]))
            ink.text(t, kx + 14, ky, f, TEXT)

    return Card(w, 18 + (row + 1) * 22, None, paint)


def card_timeline(m: dict[str, Any]) -> Card:
    ev, f = m["events"], SMALL()
    n = len(ev)
    w = min(620, max(320, n * 82))
    xs = [30 + (w - 60) * i / max(1, n - 1) for i in range(n)]
    cols = [
        (
            (xs[i - 2] + px) / 2 + 4 if i >= 2 else 10,
            (px + xs[i + 2]) / 2 - 4 if i + 2 < n else w - 10,
        )
        for i, px in enumerate(xs)
    ]
    words = [wrap_rows(e["text"], cols[i][1] - cols[i][0], f) for i, e in enumerate(ev)]
    up_n = max([1] + [len(r) for i, r in enumerate(words) if i % 2 == 0])
    down_n = max([1] + [len(r) for i, r in enumerate(words) if i % 2])
    ty = 58 + (up_n - 1) * 13
    h = 26 + ty + 62 + (down_n - 1) * 13
    col = tone(m.get("tone"))
    wf = font(700, 15)

    def paint(ink: Ink, y: float) -> None:
        ink.rect(16, y + ty - 1, w - 32, 2, fill=BORDER, radius=1)
        for i, e in enumerate(ev):
            px, up = xs[i], i % 2 == 0
            ink.dot(px, y + ty, 7, PANEL)
            ink.dot(px, y + ty, 4, col)

            def in_card(s: str, fnt: Any, px: float = px) -> float:
                tw = text_w(s, fnt)
                return min(max(px, 10 + tw / 2), w - 10 - tw / 2)

            def in_col(s: str, i: int = i, px: float = px) -> float:
                tw = text_w(s, f)
                return min(max(px, cols[i][0] + tw / 2), cols[i][1] - tw / 2)

            ink.text(
                e["when"], in_card(e["when"], wf), y + ty + (-18 if up else 34), wf, TEXT, "middle"
            )
            rows = words[i]
            for k, r in enumerate(rows):
                yy = y + ty + (-36 - (len(rows) - 1 - k) * 13 if up else 50 + k * 13)
                ink.text(r, in_col(r), yy, f, DIM, "middle")

    return Card(w, h, m.get("title") or "timeline", paint)


def _fmt(v: float) -> str:
    a = abs(v)
    if a >= 1e9:
        return f"{v / 1e9:.2f}".rstrip("0").rstrip(".") + "B"
    if a >= 1e6:
        return f"{v / 1e6:.2f}".rstrip("0").rstrip(".") + "M"
    digits = 2 if a < 100 else 1
    s = f"{v:,.{digits}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def card_bars(m: dict[str, Any]) -> Card:
    bars, td, td1 = m["bars"], font(400, 12), font(600, 12)
    unit = f" {m['unit']}" if m.get("unit") else ""
    top = max(b["value"] for b in bars) or 1
    lh, bh = 16, 9
    vals = [f"{_fmt(b['value'])}{unit}" for b in bars]
    val_w = math.ceil(max(text_w(v, td1) for v in vals))
    lab_w = min(150, math.ceil(max(text_w(b["label"], td) for b in bars)))
    names = [wrap_rows(b["label"], lab_w, td) for b in bars]
    w = min(460, max(300, 16 + lab_w + 12 + 150 + 8 + val_w + 16))
    x0 = 16 + lab_w + 12
    track = w - x0 - 8 - val_w - 16
    row_h = [max(32, len(r) * lh + 12) for r in names]
    tops, yy = [], 12
    for rh in row_h:
        tops.append(yy)
        yy += rh

    def paint(ink: Ink, y: float) -> None:
        ink.rect(x0 - 6, y + 8, 1, yy - 4, fill=BORDER, radius=0)
        for i, b in enumerate(bars):
            mid = y + tops[i] + row_h[i] / 2
            rows = names[i]
            for k, r in enumerate(rows):
                ink.text(r, 16 + lab_w, mid - ((len(rows) - 1) * lh) / 2 + k * lh, td, TEXT, "end")
            ink.rect(x0, mid - bh / 2, track, bh, fill=rgba(ACC, 0.08))
            if b["value"] > 0:
                ink.rect(
                    x0, mid - bh / 2, max(2, b["value"] / top * track), bh, fill=tone(b.get("tone"))
                )
            ink.text(vals[i], w - 16, mid, td1, TEXT, "end")

    return Card(w, 26 + yy + 12, m.get("title") or "bars", paint)


def card_table(m: dict[str, Any]) -> Card:
    cols, n = m["columns"], len(m["columns"])
    th, td, td1 = font(600, 11), font(400, 12), font(600, 12)
    px_, lh, edge_x = 12, 17, 10

    def fnt(ci: int) -> Any:
        return td1 if ci == 0 else td

    def yn(v: str) -> int:
        k = str(v).strip().lower()
        return 1 if k == "yes" else -1 if k == "no" else 0

    natural = [
        math.ceil(
            max(
                [28, text_w(h.upper(), th)]
                + [14 if yn(r[ci]) else text_w(r[ci], fnt(ci)) for r in m["rows"]]
            )
        )
        for ci, h in enumerate(cols)
    ]

    def lay(max_w: float) -> dict[str, Any]:
        room = max_w - 2 * edge_x - n * 2 * px_
        cap = max(natural)
        while cap > 56 and sum(min(v, cap) for v in natural) > room:
            cap -= 4
        ws = [min(v, cap) for v in natural]
        xs, cx = [], edge_x + px_
        for cw in ws:
            xs.append(cx)
            cx += cw + 2 * px_
        heads = [wrap_rows(h.upper(), ws[ci], th) for ci, h in enumerate(cols)]
        head_h = max(len(r) for r in heads) * 13 + 14
        rows: list[list[dict[str, Any]]] = [
            [
                {"yn": yn(v), "rows": [""]}
                if yn(v)
                else {"yn": 0, "rows": wrap_rows(v, ws[ci], fnt(ci))}
                for ci, v in enumerate(r)
            ]
            for r in m["rows"]
        ]
        row_h = [max(len(c["rows"]) for c in r) * lh + 12 for r in rows]
        deep = max(len(c["rows"]) for r in rows for c in r)
        return {
            "w": max(200, cx - px_ + edge_x),
            "xs": xs,
            "heads": heads,
            "head_h": head_h,
            "rows": rows,
            "row_h": row_h,
            "h": 26 + 6 + head_h + sum(row_h) + 8,
            "deep": deep,
        }

    L = lay(500)
    for wide in (600, 760):
        if L["h"] > MAX_H or L["deep"] > 3:
            L = lay(wide)
    w = L["w"]

    def paint(ink: Ink, y: float) -> None:
        yy = y + 6
        ink.rect(edge_x, yy, w - 2 * edge_x, L["head_h"], fill=rgba(ACC, 0.06))
        for ci, r in enumerate(L["heads"]):
            ink.rows(r, L["xs"][ci], yy + 15, 13, th, DIM)
        yy += L["head_h"]
        for ri, cells in enumerate(L["rows"]):
            for ci, c in enumerate(cells):
                cx, cy = L["xs"][ci], yy + L["row_h"][ri] / 2
                if (
                    c["yn"] > 0
                ):  # yes and no as a tick and a cross: told apart by shape, not only colour
                    ink.pen([(cx + 1, cy), (cx + 5, cy + 4), (cx + 12, cy - 5)], tone("lime"), 2.6)
                elif c["yn"] < 0:
                    ink.pen([(cx + 1, cy - 5), (cx + 11, cy + 5)], tone("coral"), 2.6)
                    ink.pen([(cx + 11, cy - 5), (cx + 1, cy + 5)], tone("coral"), 2.6)
                else:
                    ink.rows(c["rows"], cx, yy + 18, lh, fnt(ci), TEXT)
            yy += L["row_h"][ri]
            if ri < len(L["rows"]) - 1:
                ink.d.rectangle(ink.box(edge_x, yy - 1, w - 2 * edge_x, 1 / SS * 4), fill=DEEP)

    return Card(w, L["h"], m.get("title") or "table", paint)


def card_graph(m: dict[str, Any]) -> Card:
    f = SMALL()
    plots = m.get("plots") or []
    x_r, y_r = m.get("x_range"), m.get("y_range")
    dots = [
        d
        for d in m.get("dots") or []
        if (not x_r or min(x_r) <= d["x"] <= max(x_r))
        and (not y_r or min(y_r) <= d["y"] <= max(y_r))
    ]
    pts = [p for pl in plots for p in pl["points"]] + [
        [d["x"], d["y"]] for d in m.get("dots") or []
    ]
    xr = x_r or [min(p[0] for p in pts), max(p[0] for p in pts)]
    ys = [p[1] for p in pts]
    yr = y_r or [min([0.0, *ys]), max(ys)]
    if not y_r and min(ys) > 0 and max(ys) - min(ys) < 0.25 * max(ys):
        # prices and the like, far from zero: their own range (Roamies always starts at 0)
        pad = (max(ys) - min(ys)) * 0.1 or 1.0
        yr = [min(ys) - pad, max(ys) + pad]

    def ticks(r: list[float]) -> dict[str, Any]:
        lo, hi = r
        if lo == hi:
            lo, hi = lo - 1, hi + 1
        step = (hi - lo) / 4
        values = [lo + k * step for k in range(5)]
        digits = min(10, max(0, 2 - math.floor(math.log10(abs(step)))))
        labels = [f"{round(v, digits):g}" for v in values]
        return {
            "min": lo,
            "step": step,
            "labels": labels if len(set(labels)) == 5 else [f"{v:g}" for v in values],
        }

    X, Y = ticks(list(xr)), ticks(list(yr))
    gx0 = math.ceil(max(text_w(s, f) for s in Y["labels"]) + 24)
    gy0, gh = 24, 168
    gw = math.ceil(max(280, 4 * (max(text_w(s, f) for s in X["labels"]) + 12)))
    w = math.ceil(gx0 + gw + text_w(X["labels"][-1], f) / 2 + 16)

    def sx(v: float) -> float:
        return gx0 + (v - X["min"]) / X["step"] * gw / 4

    def sy(v: float) -> float:
        return gy0 + gh - (v - Y["min"]) / Y["step"] * gh / 4

    lines = [
        {
            "tone": p.get("tone"),
            "label": p.get("label"),
            "pts": [(sx(a), sy(b)) for a, b in sorted(p["points"], key=lambda q: q[0])],
        }
        for p in plots
    ]
    ink_pts = [q for ln in lines for q in ln["pts"]]
    taken = [[sx(d["x"]) - 7, sy(d["y"]) - 7, 14, 14] for d in dots]
    callouts: list[tuple[str, float, float] | None] = []
    for d in dots:
        if not d.get("label"):
            callouts.append(None)
            continue
        px, py = sx(d["x"]), sy(d["y"])
        label = ellipsize(d["label"], gw - 16, f)
        tw = text_w(label, f)
        spots = [(9, -18), (-tw - 9, -18), (9, 5), (-tw - 9, 5), (-tw / 2, -25), (-tw / 2, 10)]
        boxes = [
            [min(max(px + dx, gx0), w - tw - 8), min(max(py + dy, 4), gy0 + gh - 15), tw, 14]
            for dx, dy in spots
        ]

        def cost(r: list[float]) -> float:
            return sum(_overlap(r, q) for q in taken) + sum(_inside(r, x, y) for x, y in ink_pts)

        best = min(boxes, key=cost)
        taken.append(best)
        callouts.append((label, best[0], best[1] + 7))
    keys = [(ln["tone"], ln["label"]) for ln in lines if ln["label"]]
    k_at, kx, kr = [], float(gx0), 0
    for _, words in keys:
        kw = text_w(words, f) + 30
        if kx > gx0 and kx + kw - 16 > w - 10:
            kr += 1
            kx = gx0
        k_at.append((kx, kr))
        kx += kw
    h = 26 + 250 + max(0, (k_at[-1][1] if k_at else 0) * 18)

    def paint(ink: Ink, y: float) -> None:
        for k in range(5):
            yy = y + gy0 + gh - gh * k / 4
            ink.d.rectangle(ink.box(gx0, yy, gw, 1 / SS * 4), fill=DEEP)
            ink.text(X["labels"][k], gx0 + gw * k / 4, y + gy0 + gh + 17, f, DIM, "middle")
            ink.text(Y["labels"][k], gx0 - 10, yy, f, DIM, "end")
        ink.pen([(gx0, y + gy0), (gx0, y + gy0 + gh), (gx0 + gw, y + gy0 + gh)], BORDER, 1.6)
        for ln in lines:
            ink.pen([(px, y + py) for px, py in ln["pts"]], tone(ln["tone"]), 2)
        for d, c in zip(dots, callouts, strict=True):
            ink.dot(sx(d["x"]), y + sy(d["y"]), 6, PANEL)
            ink.dot(sx(d["x"]), y + sy(d["y"]), 4, HOT)
            if c:
                ink.text(c[0], c[1], y + c[2], f, TEXT)
        for (tn, words), (kx2, kr2) in zip(keys, k_at, strict=True):
            ky = y + gy0 + gh + 38 + kr2 * 18
            ink.dot(kx2 + 4, ky, 4, tone(tn))
            ink.text(words, kx2 + 14, ky, f, DIM)

    return Card(w, h, m.get("title") or "graph", paint)


def card_mindmap(m: dict[str, Any]) -> Card:
    """The topic on the left, its branches beside it, each branch's points beside that."""
    root_f, body, small = font(700, 16), font(400, 13), SMALL()
    rw, bw, lw, gap, px_ = 150, 160, 180, 36, 16
    qs = (m.get("branches") or [])[:8]

    def widest(texts: list[str], f: Any) -> float:  # its longest word, so none is split
        return max([text_w(w, f) for t in texts for w in t.split()] or [0])

    rw = int(min(240, max(rw, widest([m.get("title") or "topic"], root_f) + 24)))
    bw = int(min(240, max(bw, widest([q["text"] for q in qs], body) + 44)))
    points = [i for q in qs for i in (q.get("items") or [])[:6]]
    lw = int(min(260, max(lw, widest(points, small) + 24)))
    root_rows = wrap_rows(m.get("title") or "topic", rw - 20, root_f)
    root_h = len(root_rows) * 20 + 18
    branches = []
    for q in qs:
        rows = wrap_rows(q["text"], bw - 40, body)
        leaves = [wrap_rows(it, lw - 20, small) for it in (q.get("items") or [])[:6]]
        branches.append(
            {
                "rows": rows,
                "h": len(rows) * 17 + 14,
                "leaves": [(r, len(r) * 14 + 12) for r in leaves],
                "tone": q.get("tone"),
            }
        )

    def leaf_h(q: dict[str, Any]) -> float:
        return sum(h + 6 for _, h in q["leaves"]) - 6

    def slot(q: dict[str, Any]) -> float:
        return max(q["h"], leaf_h(q) if q["leaves"] else 0) + 12

    any_leaves = any(q["leaves"] for q in branches)
    w = px_ * 2 + rw + gap + bw + (gap + lw if any_leaves else 0)
    ch = max(root_h + 20, sum(slot(q) for q in branches) + 16)
    col0 = tone(m.get("tone"))

    def curve(ink: Ink, x0: float, y0: float, x1: float, y1: float, col: Any) -> None:
        mx = (x0 + x1) / 2
        pts = bezier((x0, y0), (mx, y0), (mx, y1), (x1, y1))
        ink.d.line([ink.pt(x, y) for x, y in pts], fill=col, width=SS, joint="curve")

    def paint(ink: Ink, y: float) -> None:
        ry = y + ch / 2
        ink.rect(px_, ry - root_h / 2, rw, root_h, fill=rgba(ACC, 0.08), outline=ACC)
        for k, r in enumerate(root_rows):
            ink.text(r, px_ + rw / 2, ry - root_h / 2 + 19 + k * 20, root_f, TEXT, "middle")
        total = sum(slot(q) for q in branches)
        yy = y + (ch - total) / 2
        bx, lx = px_ + rw + gap, px_ + rw + gap + bw + gap
        for q in branches:
            sh = slot(q)
            cy = yy + sh / 2
            col = tone(q["tone"], col0)
            curve(ink, px_ + rw, ry, bx, cy, rgba(col, 0.7))
            ink.rect(bx, cy - q["h"] / 2, bw, q["h"], fill=rgba(col, 0.06), outline=col)
            for k, r in enumerate(q["rows"]):
                ink.text(r, bx + 12, cy - q["h"] / 2 + 15 + k * 17, body, TEXT)
            ly = cy - leaf_h(q) / 2
            for rows, h in q["leaves"]:
                lc = ly + h / 2
                curve(ink, bx + bw, cy, lx, lc, rgba(col, 0.45))
                ink.rect(lx, ly, lw, h, fill=rgba(col, 0.04), outline=rgba(col, 0.5))
                for k, r in enumerate(rows):
                    ink.text(r, lx + 10, ly + 12 + k * 14, small, TEXT)
                ly += h + 6
            yy += sh

    return Card(w, 26 + ch, m.get("title") or "mind map", paint)


# --- flow diagrams -----------------------------------------------------------------------------
def _layout_flow(
    m: dict[str, Any], lay: dict[str, Any], right: bool, wrap_w: float
) -> dict[str, Any]:
    nodef, small = font(500, 12), SMALL()
    layers, via, back = lay["layers"], lay["via"], lay["back"]
    by_id = {n["id"]: n for n in m["nodes"]}
    box: dict[str, dict[str, Any]] = {}
    rank: dict[str, int] = {}
    for r, ids in enumerate(layers):
        for i in ids:
            rank[i] = r
            n = by_id.get(i)
            if not n:
                box[i] = {"id": i, "w": 8, "h": 8, "lane": True}
                continue
            rows = wrap_rows(n["text"], wrap_w, nodef)
            tw = max(text_w(q, nodef) for q in rows)
            box[i] = {
                "id": i,
                "n": n,
                "rows": rows,
                "layer": r,
                "lane": False,
                "w": max(56, math.ceil(tw) + (44 if n.get("shape") == "diamond" else 24)),
                "h": len(rows) * 15 + 15,
            }

    def main(q: dict[str, Any]) -> float:
        return q["w"] if right else q["h"]

    def cross(q: dict[str, Any]) -> float:
        return q["h"] if right else q["w"]

    gap_x = 20 if right else 26
    chains = []
    for k, ln in enumerate(m["links"]):
        up = k in back
        ids = [ln["to"] if up else ln["from"], *via.get(k, []), ln["from"] if up else ln["to"]]
        if ln["from"] == ln["to"] or not all(i in box for i in ids):
            continue
        chains.append(
            {
                "k": k,
                "l": ln,
                "up": up,
                "ids": ids,
                "words": wrap_rows(ln["label"], 104, small) if ln.get("label") else None,
            }
        )
    segs = [(q["ids"][j], q["ids"][j + 1]) for q in chains for j in range(len(q["ids"]) - 1)]
    single = all(len(ids) == 1 for ids in layers)
    gaps = [46 if right else (26 if single else 38) for _ in layers]
    for q in chains:
        if not q["words"]:
            continue
        g = rank[q["ids"][-1]] - 1 if q["up"] else rank[q["ids"][0]]
        need = (
            max(text_w(r, small) for r in q["words"]) + 30 if right else len(q["words"]) * 13 + 30
        )
        gaps[g] = max(gaps[g], int(math.ceil(need)))
    at, thick, u = [], [max(main(box[i]) for i in ids) for ids in layers], 14.0
    for r in range(len(layers)):
        at.append(u)
        u += thick[r] + (gaps[r] if r < len(layers) - 1 else 0)
    mid: dict[str, float] = {}

    def pack(ids: list[str], want: Callable[[str], float]) -> None:
        xs: list[float] = []
        for j, i in enumerate(ids):
            lo = (
                xs[j - 1] + (cross(box[ids[j - 1]]) + cross(box[i])) / 2 + gap_x if j else -math.inf
            )
            xs.append(max(want(i), lo))
        off = sum(xs[j] - want(i) for j, i in enumerate(ids)) / len(ids)
        for j, i in enumerate(ids):
            mid[i] = xs[j] - off

    for ids in layers:
        pack(ids, lambda _i: 0.0)
    for sweep in range(6):
        down = sweep % 2 == 0
        order = range(1, len(layers)) if down else range(len(layers) - 2, -1, -1)
        for r in order:

            def want(i: str, down: bool = down) -> float:
                ns = [mid[a if down else b] for a, b in segs if (b if down else a) == i]
                return sum(ns) / len(ns) if ns else mid[i]

            pack(layers[r], want)
    lo = min(mid[q["id"]] - cross(q) / 2 for q in box.values())
    for q in box.values():
        c = mid[q["id"]] - lo + 14
        r = rank[q["id"]]
        a = at[r] + (thick[r] - main(q)) / 2
        if right:
            q["x"], q["y"] = a, c - q["h"] / 2
        else:
            q["x"], q["y"] = c - q["w"] / 2, a
    spot: dict[tuple[int, int], tuple[float, float]] = {}
    for side in (0, 1):
        for q in box.values():
            mine = sorted(
                [(sg, i) for i, sg in enumerate(segs) if sg[side] == q["id"]],
                key=lambda e: mid[e[0][1 - side]],
            )
            span = min(max(0, cross(q) - 22), (len(mine) - 1) * 18) if mine else 0
            for j, (_, i) in enumerate(mine):
                off = -span / 2 + span * j / (len(mine) - 1) if len(mine) > 1 else 0
                cx, cy, e = q["x"] + q["w"] / 2, q["y"] + q["h"] / 2, 0 if q["lane"] else 3
                if q["lane"]:
                    off = 0
                spot[(i, side)] = (
                    (q["x"] - e if side else q["x"] + q["w"] + e, cy + off)
                    if right
                    else (cx + off, q["y"] - e if side else q["y"] + q["h"] + e)
                )
    si = 0
    links = []
    for q in chains:
        pts: list[tuple[float, float]] = []
        run: list[tuple[float, float]] = []
        n = len(q["ids"]) - 1
        for j in range(n):
            A, B = spot[(si, 0)], spot[(si, 1)]
            d = (B[0] - A[0] if right else B[1] - A[1]) * 0.5
            piece = bezier(
                A,
                (A[0] + d, A[1]) if right else (A[0], A[1] + d),
                (B[0] - d, B[1]) if right else (B[0], B[1] - d),
                B,
            )
            if j == (n - 1 if q["up"] else 0):
                run = piece
            pts.extend(piece)
            si += 1
        if q["up"]:
            pts.reverse()
            run = list(reversed(run))
        end, prev = pts[-1], pts[max(0, len(pts) - 6)]
        ang = math.atan2(end[1] - prev[1], end[0] - prev[0])
        head = [
            (end[0] + math.cos(ang + 2.6) * 9, end[1] + math.sin(ang + 2.6) * 9),
            end,
            (end[0] + math.cos(ang - 2.6) * 9, end[1] + math.sin(ang - 2.6) * 9),
        ]
        links.append(
            {
                "pts": pts,
                "head": head,
                "run": run,
                "words": q["words"],
                "flow": bool(q["l"].get("flow") or m.get("animate")),
                "label": None,
            }
        )
    nodes = [q for q in box.values() if not q["lane"]]
    ink_pts = [p for q in links for p in q["pts"]]
    put: list[list[float]] = []
    x1 = y1 = 0.0
    for q in links:
        if not q["words"]:
            continue
        lw = max(text_w(r, small) for r in q["words"])
        lh = len(q["words"]) * 13
        best: tuple[float, list[float]] | None = None
        for k in (7, 4, 10, 12, 2):
            for s in (1, -1):
                px, py = q["run"][k]
                rc: list[float] = (
                    [px - lw / 2, py - 8 - lh if s > 0 else py + 8, lw, lh]
                    if right
                    else [px + 9 if s > 0 else px - 9 - lw, py - lh / 2, lw, lh]
                )
                gr = _grow(rc, 3)
                cost = (
                    sum(1 for o in put if _overlap(gr, o) > 0) * 800
                    + (500 if rc[0] < 4 else 0)
                    + (500 if rc[1] < 4 else 0)
                    + sum(
                        1 for nd in nodes if _overlap(gr, [nd["x"], nd["y"], nd["w"], nd["h"]]) > 0
                    )
                    * 400
                    + sum(1 for ix, iy in ink_pts if _inside(gr, ix, iy))
                )
                if best is None or cost < best[0]:
                    best = (cost, rc)
        assert best is not None
        put.append(best[1])
        q["label"] = {"rows": q["words"], "x": best[1][0], "y": best[1][1] + 6}
        x1, y1 = max(x1, best[1][0] + lw), max(y1, best[1][1] + lh)
    for q in nodes:
        x1, y1 = max(x1, q["x"] + q["w"]), max(y1, q["y"] + q["h"])
    return {"W": math.ceil(x1 + 14), "H": math.ceil(y1 + 14), "nodes": nodes, "links": links}


def card_flow(m: dict[str, Any]) -> Card:
    lay = D.flow_layers(m["nodes"], m["links"])
    first = m.get("dir") == "right"
    vertical = 196 if all(len(ids) == 1 for ids in lay["layers"]) else 124
    tries = [
        _layout_flow(m, lay, r, ww)
        for r, ww in (
            (first, 124 if first else vertical),
            (not first, vertical if first else 124),
            (first, 92),
            (not first, 92),
        )
    ]
    max_w, max_h = 860, MAX_H - 26
    L = (
        next((q for q in tries if q["W"] <= max_w and q["H"] <= max_h), None)
        or next((q for q in tries if q["W"] <= max_w), None)
        or min(tries, key=lambda q: q["W"])
    )
    w = max(220, L["W"])
    ox = round((w - L["W"]) / 2)
    nodef, small = font(500, 12), SMALL()

    def paint(ink: Ink, y: float) -> None:
        for q in L["links"]:
            ink.pen([(ox + x, y + yy) for x, yy in q["pts"]], MID, 2.4)
            ink.pen([(ox + x, y + yy) for x, yy in q["head"]], MID, 2.4)
            if q["label"]:
                ink.rows(
                    q["label"]["rows"], ox + q["label"]["x"], y + q["label"]["y"], 13, small, DIM
                )
            if q["flow"]:  # what flows along it: bright points from its start to its end
                seg = [math.dist(q["pts"][i], q["pts"][i + 1]) for i in range(len(q["pts"]) - 1)]
                total = sum(seg)
                gap = total / max(1, round(total / 46))
                d, acc, i = gap / 2, 0.0, 0
                while d < total and i < len(seg):
                    while i < len(seg) and acc + seg[i] < d:
                        acc += seg[i]
                        i += 1
                    if i >= len(seg):
                        break
                    t = (d - acc) / seg[i] if seg[i] else 0
                    a, b = q["pts"][i], q["pts"][i + 1]
                    ink.dot(ox + a[0] + (b[0] - a[0]) * t, y + a[1] + (b[1] - a[1]) * t, 2, HOT)
                    d += gap
        for nd in L["nodes"]:
            x, yy, nw, nh = ox + nd["x"], y + nd["y"], nd["w"], nd["h"]
            col = tone(nd["n"].get("tone"))
            if nd["n"].get("shape") == "diamond":  # a decision: pointed at both ends
                ink.poly(
                    [
                        (x + 11, yy),
                        (x + nw - 11, yy),
                        (x + nw, yy + nh / 2),
                        (x + nw - 11, yy + nh),
                        (x + 11, yy + nh),
                        (x, yy + nh / 2),
                    ],
                    fill=rgba(col, 0.08),
                    outline=col,
                )
            else:
                ink.rect(
                    x,
                    yy,
                    nw,
                    nh,
                    fill=rgba(col, 0.08),
                    outline=col,
                    radius=nh / 2 if nd["n"].get("shape") == "round" else 12,
                )
            rows = nd["rows"]
            for k, r in enumerate(rows):
                ink.text(
                    r,
                    x + nw / 2,
                    yy + nh / 2 - (len(rows) - 1) * 7.5 + k * 15,
                    nodef,
                    TEXT,
                    "middle",
                )

    return Card(w, 26 + L["H"], m.get("title") or "flow", paint)


KINDS: dict[str, Callable[[dict[str, Any]], Card]] = {
    "card": card_card,
    "note": card_note,
    "list": card_list,
    "clip": card_clip,
    "sources": card_sources,
    "legend": card_legend,
    "timeline": card_timeline,
    "bars": card_bars,
    "table": card_table,
    "graph": card_graph,
    "mindmap": card_mindmap,
    "flow": card_flow,
}


@dataclass
class Picture:
    kind: str
    title: str
    png: bytes
    w: float  # points, shadow margin included (the PNG is OUT times this)
    h: float
    base: bytes = b""   # the empty glass card, for drawing the marks onto live
    strokes: list[list[float]] = field(default_factory=list)   # where each mark lands, in order

    def data_url(self) -> str:
        return "data:image/png;base64," + base64.b64encode(self.png).decode()


def render(mark: dict[str, Any]) -> Picture:
    """One checked card mark as a picture."""
    c = KINDS[mark["kind"]](mark)
    ink = Ink(c.w, c.h)
    if c.title is not None:
        ink.header(c.title)
        c.paint(ink, 26)
    else:
        c.paint(ink, 0)
    strokes = strokes_of(ink.ops, ink.img.size)
    png, w, h = ink.finish(c.edge)
    base, _, _ = Ink(c.w, c.h).finish(c.edge)
    return Picture(mark["kind"], c.title or mark.get("title") or mark["kind"], png, w, h,
                   base, strokes)

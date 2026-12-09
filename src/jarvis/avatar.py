"""JARVIS's face picture: turns any image into the talking avatar.

    python -m jarvis.avatar picture.png --crop 416,0,1256,830 \
        --eyes 338,270,508,270 --mouth 420,425,120 --chest 420,780,45

Crops the picture, fades its edges to transparent, and saves `face.png` plus `face.json` (where
the eyes, mouth and chest light are, as 0..1 fractions) in `<data>/avatar/`. The apps then draw
it with live eye glow, a mouth that opens with his real voice, breathing and hologram scanlines.
The picture stays in your data folder: it is never put in the installer or the git repo.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

MAX_SIDE = 1400   # bigger pictures are scaled down (smaller file, same look on screen)
MAX_BYTES = 30 * 1024 * 1024


def _ints(text: str, n: int) -> list[int]:
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != n or not all(p.lstrip("-").isdigit() for p in parts):
        raise ValueError(f"expected {n} whole numbers separated by commas, got {text!r}")
    return [int(p) for p in parts]


def prepare(src: Path, out_dir: Path, crop: list[int] | None, eyes: list[int],
            mouth: list[int], chest: list[int] | None) -> dict[str, Any]:
    """Writes face.png and face.json into out_dir. Coordinates are pixels in the cropped image."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    if not src.is_file() or src.stat().st_size > MAX_BYTES:
        raise ValueError("the picture is missing or bigger than 30 MB")
    im: Image.Image = Image.open(src)
    im.load()
    im = im.convert("RGB")
    if crop:
        x0, y0, x1, y1 = crop
        if not (0 <= x0 < x1 <= im.width and 0 <= y0 < y1 <= im.height):
            raise ValueError(f"crop {crop} is outside the {im.width}x{im.height} picture")
        im = im.crop((x0, y0, x1, y1))
    w, h = im.size
    for x, y in [(eyes[0], eyes[1]), (eyes[2], eyes[3]), (mouth[0], mouth[1])] + (
            [(chest[0], chest[1])] if chest else []):
        if not (0 <= x < w and 0 <= y < h):
            raise ValueError(f"point ({x}, {y}) is outside the cropped {w}x{h} picture")

    # soft edges: an ellipse fading out, plus a longer fade at the bottom
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).ellipse((w * 0.06, h * 0.02, w * 0.94, h * 1.25), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(min(w, h) * 0.05))
    bottom = Image.linear_gradient("L").resize((w, h))      # 0 at the top .. 255 at the bottom
    bottom = bottom.point(lambda v: 255 if v < 232 else max(0, 255 - (v - 232) * 11))
    im.putalpha(ImageChops.multiply(mask, bottom))

    scale = min(1.0, MAX_SIDE / max(w, h))
    if scale < 1:
        im = im.resize((round(w * scale), round(h * scale)), Image.Resampling.LANCZOS)
    out_dir.mkdir(parents=True, exist_ok=True)
    im.save(out_dir / "face.png", optimize=True)
    info = {
        "eyes": [[eyes[0] / w, eyes[1] / h], [eyes[2] / w, eyes[3] / h]],
        "mouth": {"x": mouth[0] / w, "y": mouth[1] / h, "w": mouth[2] / w},
        "chest": {"x": chest[0] / w, "y": chest[1] / h, "r": chest[2] / w} if chest else None,
        "aspect": w / h,
    }
    (out_dir / "face.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def load(data_dir: Path) -> dict[str, Any] | None:
    """The prepared face (for the apps), or None when there is none / it is damaged."""
    folder = data_dir / "avatar"
    png, meta = folder / "face.png", folder / "face.json"
    if not (png.is_file() and meta.is_file()):
        return None
    try:
        info = json.loads(meta.read_text(encoding="utf-8"))
        eyes = [[float(v) for v in e] for e in info["eyes"]]
        mouth = {k: float(info["mouth"][k]) for k in ("x", "y", "w")}
        chest = {k: float(info["chest"][k]) for k in ("x", "y", "r")} if info.get("chest") else None
        aspect = float(info.get("aspect", 1.0))
    except (ValueError, KeyError, TypeError, IndexError):
        return None
    ok = all(0 <= v <= 1 for e in eyes for v in e) and 0 <= mouth["x"] <= 1 and 0 <= mouth["y"] <= 1
    if not ok or len(eyes) != 2 or not 0.2 < aspect < 5:
        return None
    return {"path": str(png), "version": int(png.stat().st_mtime), "eyes": eyes, "mouth": mouth,
            "chest": chest, "aspect": aspect}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m jarvis.avatar",
                                 description="Make a picture JARVIS's talking face.")
    ap.add_argument("image", type=Path)
    ap.add_argument("--crop", help="x0,y0,x1,y1 in the original picture")
    ap.add_argument("--eyes", required=True, help="lx,ly,rx,ry in the cropped picture")
    ap.add_argument("--mouth", required=True, help="x,y,width in the cropped picture")
    ap.add_argument("--chest", help="x,y,radius of a chest light (optional)")
    ap.add_argument("--data", type=Path, help="data folder (default: this JARVIS's)")
    a = ap.parse_args(argv)
    try:
        if a.data is None:
            from jarvis.config.settings import load_settings

            a.data = load_settings().data_dir
        info = prepare(a.image, a.data / "avatar", _ints(a.crop, 4) if a.crop else None,
                       _ints(a.eyes, 4), _ints(a.mouth, 3),
                       _ints(a.chest, 3) if a.chest else None)
    except (ValueError, OSError) as exc:
        print(f"Not done: {exc}", file=sys.stderr)
        return 1
    print(f"Saved the face in {a.data / 'avatar'} ({json.dumps(info)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

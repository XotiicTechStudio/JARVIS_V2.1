"""JARVIS's face picture: turns any image into the talking avatar.

    python -m jarvis.avatar picture.png --crop 416,0,1256,830 \
        --eyes 338,270,508,270 --mouth 420,425,120 --chest 420,780,45

Crops the picture, fades its edges to transparent, and saves `face.png` plus `face.json` (where
the eyes, mouth and chest light are, as 0..1 fractions) in `<data>/avatar/`. The apps then draw
it with live eye glow, a mouth that opens with his real voice, breathing and hologram scanlines.
The user's own hologram face also ships with the app (jarvis/assets/avatar, the user's choice
on 2026-12-12): a PC with no face of its own gets it on first start, so every install shows
the blue hologram instead of the wireframe.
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
    from PIL import Image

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

    pts = {"eyes": [[eyes[0] / w, eyes[1] / h], [eyes[2] / w, eyes[3] / h]],
           "mouth": {"x": mouth[0] / w, "y": mouth[1] / h, "w": mouth[2] / w}}
    im = cutout(im, pts)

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


def cutout(im: Any, pts: dict[str, Any]) -> Any:
    """Removes the picture's background so only the hologram figure is left: a silhouette of
    head, neck and shoulders (shaped from the eyes and mouth), and inside it the dark parts go
    see-through (glowing lines stay, like a real hologram). No AI model needed."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter

    im = im.convert("RGBA")
    w, h = im.size
    (lx, ly), (rx, ry) = pts["eyes"]
    ex, ey = (lx + rx) / 2 * w, (ly + ry) / 2 * h
    d = max(8.0, float(np.hypot((rx - lx) * w, (ry - ly) * h)))
    my = pts["mouth"]["y"] * h
    sil = Image.new("L", (w, h), 0)
    g = ImageDraw.Draw(sil)
    g.ellipse((ex - 1.32 * d, ey - 1.62 * d, ex + 1.32 * d, ey + 1.38 * d), fill=255)  # head
    chin = my + 0.55 * d
    shoulder = chin + 0.55 * d
    g.polygon([(ex - 0.78 * d, ey + 0.6 * d), (ex + 0.78 * d, ey + 0.6 * d),           # neck
               (ex + 0.86 * d, shoulder), (ex + 2.9 * d, shoulder + 0.9 * d),         # shoulders
               (ex + 3.4 * d, h), (ex - 3.4 * d, h), (ex - 2.9 * d, shoulder + 0.9 * d),
               (ex - 0.86 * d, shoulder)], fill=255)
    sil = sil.filter(ImageFilter.GaussianBlur(d * 0.09))

    px = np.asarray(im, dtype=np.float32) / 255.0
    bright = px[..., :3].max(axis=2)
    k = np.clip((bright - 0.06) / (0.40 - 0.06), 0.0, 1.0)
    glow = k * k * (3 - 2 * k)                       # dark -> clear, lit -> solid
    fade = np.clip((h - np.arange(h, dtype=np.float32)) / (0.08 * h), 0.0, 1.0)[:, None]
    alpha = px[..., 3] * (np.asarray(sil, dtype=np.float32) / 255.0) * glow * fade
    out = (px * 255).astype(np.uint8)
    out[..., 3] = (alpha * 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def recut(data_dir: Path) -> Path:
    """Cuts the background out of the face already prepared (keeps face.orig.png first)."""
    from PIL import Image

    folder = data_dir / "avatar"
    info = load(data_dir)
    if info is None:
        raise ValueError("there is no prepared face to cut out")
    png, backup = folder / "face.png", folder / "face.orig.png"
    if not backup.exists():
        backup.write_bytes(png.read_bytes())
    with Image.open(backup) as src:
        cutout(src, info).save(png, optimize=True)
    return png


def install(data_dir: Path, png: bytes, meta: str) -> dict[str, Any]:
    """Puts a face made on another PC (face.png + face.json) into this PC's data folder, after
    checking both: a real PNG of sane size, and marks that make sense."""
    import io
    import os
    import tempfile

    from PIL import Image

    if not 0 < len(png) <= MAX_BYTES or not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("face.png isn't a PNG picture (or is over 30 MB)")
    if len(meta) > 20_000:
        raise ValueError("face.json is too big")
    try:
        with Image.open(io.BytesIO(png)) as im:
            im.verify()
        with Image.open(io.BytesIO(png)) as im:
            if max(im.size) > 6000 or min(im.size) < 32:
                raise ValueError("the face picture is an odd size")
    except (OSError, SyntaxError) as e:
        raise ValueError("face.png is damaged") from e
    with tempfile.TemporaryDirectory() as tmp:  # check the pair before replacing anything
        (Path(tmp) / "avatar").mkdir()
        (Path(tmp) / "avatar" / "face.png").write_bytes(png)
        (Path(tmp) / "avatar" / "face.json").write_text(meta, encoding="utf-8")
        if load(Path(tmp)) is None:
            raise ValueError("face.json doesn't describe this face (eyes, mouth)")
    folder = data_dir / "avatar"
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in (("face.json", meta.encode("utf-8")), ("face.png", png)):
        part = folder / (name + ".part")
        part.write_bytes(data)
        os.replace(part, folder / name)
    (folder / "face.orig.png").unlink(missing_ok=True)  # belonged to the old face
    info = load(data_dir)
    assert info is not None
    return info


def files(data_dir: Path) -> tuple[bytes, str] | None:
    """This PC's face (png bytes, json text), to hand to a linked PC."""
    if load(data_dir) is None:
        return None
    folder = data_dir / "avatar"
    return (folder / "face.png").read_bytes(), (folder / "face.json").read_text(encoding="utf-8")


DEFAULT_DIR = Path(__file__).parent / "assets" / "avatar"


def ensure_default(data_dir: Path, default_dir: Path | None = None) -> bool:
    """Copies the built-in face into a data folder that has none. True when it did."""
    default_dir = DEFAULT_DIR if default_dir is None else default_dir
    folder = data_dir / "avatar"
    if (folder / "face.png").exists() or not (default_dir / "face.png").is_file():
        return False
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for name in ("face.json", "face.png"):  # the picture last: it marks a finished copy
            (folder / name).write_bytes((default_dir / name).read_bytes())
    except OSError:
        return False
    return True


def load(data_dir: Path) -> dict[str, Any] | None:
    """The prepared face (for the apps), or None when there is none / it is damaged."""
    folder = data_dir / "avatar"
    png, meta = folder / "face.png", folder / "face.json"
    if not png.exists():
        ensure_default(data_dir)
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
    ap.add_argument("image", type=Path, nargs="?")
    ap.add_argument("--recut", action="store_true",
                    help="cut the background out of the face already prepared")
    ap.add_argument("--crop", help="x0,y0,x1,y1 in the original picture")
    ap.add_argument("--eyes", help="lx,ly,rx,ry in the cropped picture")
    ap.add_argument("--mouth", help="x,y,width in the cropped picture")
    ap.add_argument("--chest", help="x,y,radius of a chest light (optional)")
    ap.add_argument("--data", type=Path, help="data folder (default: this JARVIS's)")
    a = ap.parse_args(argv)
    try:
        if a.data is None:
            from jarvis.config.settings import load_settings

            a.data = load_settings().data_dir
        if a.recut:
            print(f"Cut out the background: {recut(a.data)}")
            return 0
        if a.image is None or not a.eyes or not a.mouth:
            raise ValueError("give the picture, --eyes and --mouth (or --recut)")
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

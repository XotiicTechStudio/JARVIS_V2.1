"""Makes every app icon from one picture (the user's icon.ico or a PNG):
packaging/jarvis.ico (installer + exe), desktop Assets/jarvis.ico (Windows app),
packaging/jarvis.icns (Mac app) and packaging/jarvis-icon.png (Linux).

    python packaging/make_icon_from_file.py "D:/CODE/JARVIS AI/icon.ico"
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def square(src: Path, size: int = 1024) -> Image.Image:
    im = Image.open(src)
    if "sizes" in im.info:  # an .ico: take its biggest picture
        im.size = max(im.info["sizes"])
        im.load()
    im = im.convert("RGBA")
    box = im.getbbox() or (0, 0, im.width, im.height)
    im = im.crop(box)
    side = max(im.width, im.height)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(im, ((side - im.width) // 2, (side - im.height) // 2), im)
    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def main(src: str) -> None:
    big = square(Path(src))
    sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]
    for out in (ROOT / "packaging" / "jarvis.ico",
                ROOT / "desktop" / "Jarvis.Desktop" / "Assets" / "jarvis.ico"):
        big.save(out, format="ICO", sizes=sizes)
    big.resize((512, 512), Image.Resampling.LANCZOS).save(ROOT / "packaging" / "jarvis-icon.png")
    big.save(ROOT / "packaging" / "jarvis.icns", format="ICNS")
    print("icons written")


if __name__ == "__main__":
    main(sys.argv[1])

"""The talking-face picture: prepared from any image, validated when loaded, served only with
the launch key."""

from __future__ import annotations

import json
from pathlib import Path

import aiohttp
import pytest
from PIL import Image

from jarvis import avatar
from jarvis.web.server import WebServer


def _picture(tmp_path: Path) -> Path:
    p = tmp_path / "in.png"
    Image.new("RGB", (400, 300), (20, 60, 120)).save(p)
    return p


def test_prepare_and_load(tmp_path: Path) -> None:
    info = avatar.prepare(_picture(tmp_path), tmp_path / "data" / "avatar", [50, 0, 350, 300],
                          [100, 120, 200, 120], [150, 200, 60], [150, 280, 20])
    assert info["eyes"][0] == [pytest.approx(1 / 3), pytest.approx(0.4)]
    got = avatar.load(tmp_path / "data")
    assert got is not None and got["mouth"]["x"] == 0.5 and got["chest"] is not None
    with Image.open(got["path"]) as im:
        assert im.mode == "RGBA" and im.size == (300, 300)
        assert im.getpixel((0, 0))[3] == 0 and im.getpixel((150, 120))[3] == 255  # soft edges


def test_bad_input_is_refused(tmp_path: Path) -> None:
    pic = _picture(tmp_path)
    with pytest.raises(ValueError):
        avatar.prepare(pic, tmp_path / "a", [0, 0, 999, 300], [1, 1, 2, 2], [3, 3, 3], None)
    with pytest.raises(ValueError):  # an eye outside the picture
        avatar.prepare(pic, tmp_path / "a", None, [500, 1, 2, 2], [3, 3, 3], None)
    with pytest.raises(ValueError):
        avatar._ints("1,2,x", 3)


def test_damaged_face_file_is_ignored(tmp_path: Path) -> None:
    folder = tmp_path / "avatar"
    folder.mkdir()
    Image.new("RGBA", (10, 10)).save(folder / "face.png")
    (folder / "face.json").write_text(json.dumps({"eyes": [[5, 5]], "mouth": {}}), "utf-8")
    assert avatar.load(tmp_path) is None
    assert avatar.load(tmp_path / "nothing") is None


async def test_face_route_needs_the_key(tmp_path: Path) -> None:
    avatar.prepare(_picture(tmp_path), tmp_path / "avatar", None, [100, 100, 300, 100],
                   [200, 200, 80], None)
    srv = WebServer()
    await srv.start(with_engine=False)
    srv.data_dir = tmp_path
    try:
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as s:
            r = await s.get(srv.origin + "/avatar/face.png")
            assert r.status == 403
            await s.get(srv.launch_url)
            r = await s.get(srv.origin + "/avatar/face.png")
            assert r.status == 200 and r.headers["Content-Type"] == "image/png"
    finally:
        await srv.stop()


def test_builtin_face_is_given_to_a_pc_without_one(tmp_path: Path) -> None:
    from jarvis import avatar

    builtin = Path(avatar.__file__).parent / "assets" / "avatar"
    assert (builtin / "face.png").is_file() and (builtin / "face.json").is_file()
    assert avatar.ensure_default(tmp_path, builtin)
    assert avatar.load(tmp_path) is not None
    assert not avatar.ensure_default(tmp_path, builtin)  # never replaces a face that's there

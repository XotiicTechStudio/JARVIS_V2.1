"""Full PC control tools with a fake desktop: nothing is typed or clicked for real."""

from __future__ import annotations

import struct
import zlib

import pytest

from jarvis.tools import control
from jarvis.tools.base import ToolBox


class FakeDesk(control.Desktop):
    def __init__(self) -> None:
        self.did: list[tuple] = []
        self.corner = False

    def screen_size(self) -> tuple[int, int]:
        return 1920, 1080

    def check_abort(self) -> None:
        if self.corner:
            raise control.Aborted("stopped: the mouse is in the top-left corner")

    def type_text(self, text: str) -> None:
        self.check_abort()
        self.did.append(("type", text))

    def keys(self, vks: list[int]) -> None:
        self.check_abort()
        self.did.append(("keys", tuple(vks)))

    def click(self, x: int, y: int, button: str, double: bool) -> None:
        self.did.append(("click", x, y, button, double))

    def scroll(self, amount: int) -> None:
        self.did.append(("scroll", amount))

    def screenshot(self) -> tuple[int, int, bytes]:
        return 2, 1, bytes([0, 0, 255, 255, 255, 0, 0, 255])  # red, blue (BGRA)

    def focus(self, words: str) -> str | None:
        self.did.append(("focus", words))
        return "Discord" if words == "Discord" else None

    def start(self, target: str) -> None:
        self.did.append(("start", target))


@pytest.fixture
async def setup(services, tmp_path, monkeypatch):
    monkeypatch.setattr(control.asyncio, "sleep", _no_sleep)
    state = {"on": True}

    async def enabled() -> bool:
        return state["on"]

    desk = FakeDesk()
    box = ToolBox(services.permissions)
    control.install(box, enabled, tmp_path, desk)
    return box, desk, state, tmp_path


async def _no_sleep(_s: float) -> None:
    return None


def test_keys_and_png() -> None:
    assert control.parse_keys("ctrl+shift+s") == [0x11, 0x10, ord("S")]
    for bad in ("ctrl+banana", "", "a+b+c+d+e"):
        with pytest.raises(ValueError):
            control.parse_keys(bad)
    png = control.png_bytes(2, 1, bytes([0, 0, 255, 255, 255, 0, 0, 255]))
    assert png.startswith(b"\x89PNG")
    idat = png[png.index(b"IDAT") + 4:]
    raw = zlib.decompress(idat[:struct.unpack(">I", png[png.index(b"IDAT") - 4:
                                                       png.index(b"IDAT")])[0]])
    assert raw == bytes([0, 255, 0, 0, 0, 0, 255])  # filter byte, red, blue


async def test_off_means_nothing_happens(setup) -> None:
    box, desk, state, _ = setup
    state["on"] = False
    r = await box.call("type_text", {"text": "hello"})
    assert "full PC control is off" in r and desk.did == []


async def test_keyboard_mouse_and_abort(setup) -> None:
    box, desk, _, _ = setup
    assert "Typed 5" in await box.call("type_text", {"text": "hello"})
    assert await box.call("press_keys", {"keys": "ctrl+s"}) == "Pressed ctrl+s."
    assert "Error" in await box.call("press_keys", {"keys": "ctrl+nope"}) or \
        "Failed" in await box.call("press_keys", {"keys": "ctrl+nope"})
    assert "Clicked left at (10, 20)" in await box.call("mouse_click", {"x": 10, "y": 20})
    assert "off the screen" in await box.call("mouse_click", {"x": 5000, "y": 20})
    desk.corner = True
    assert "top-left corner" in await box.call("type_text", {"text": "x"})


async def test_screenshot_and_notes(setup) -> None:
    box, desk, _, home = setup
    r = await box.call("screenshot", {})
    shots = list((home / "Screenshots").glob("*.png"))
    assert len(shots) == 1 and shots[0].read_bytes().startswith(b"\x89PNG") and "2x1" in r
    await box.call("write_note", {"title": "Shopping / list?", "text": "milk"})
    await box.call("write_note", {"title": "Shopping / list?", "text": "eggs", "open": 1})
    note = home / "Notes" / "Shopping  list.txt"
    assert "milk" in note.read_text() and "eggs" in note.read_text()
    assert ("start", str(note)) in desk.did


async def test_discord_uses_the_quick_switcher(setup) -> None:
    box, desk, _, _ = setup
    r = await box.call("discord_message", {"kind": "channel", "target": "general",
                                           "server": "Gamers", "message": "gg"})
    assert "#general in Gamers" in r
    typed = [d[1] for d in desk.did if d[0] == "type"]
    assert typed == ["*Gamers", "#general", "gg"]
    desk.did.clear()
    await box.call("discord_message", {"target": "Sam", "message": "hi"})
    assert [d[1] for d in desk.did if d[0] == "type"] == ["@Sam", "hi"]


def test_find_app() -> None:
    apps = {"google chrome": "a.lnk", "obs studio": "b.lnk", "adobe photoshop 2025": "c.lnk"}
    assert control.find_app("photoshop", apps) == ("adobe photoshop 2025", "c.lnk")
    assert control.find_app("obs", apps) == ("obs studio", "b.lnk")
    assert control.find_app("zzz", apps) is None


async def test_look_at_screen_uses_the_vision_model(services, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(control.asyncio, "sleep", _no_sleep)
    seen: list[tuple[bytes, str]] = []

    async def describe(png: bytes, q: str) -> str:
        seen.append((png, q))
        return "A red window."

    async def on() -> bool:
        return True

    box = ToolBox(services.permissions)
    control.install(box, on, tmp_path, FakeDesk(), describe=describe)
    r = await box.call("look_at_screen", {"question": "what colour?"})
    assert "A red window." in r and seen[0][0].startswith(b"\x89PNG")
    assert seen[0][1] == "what colour?"
    assert "look_at_screen" not in box.guest_names()  # people in a call never see your screen


def test_shrink() -> None:
    w, h, raw = control.shrink(3200, 2, bytes(3200 * 2 * 4))
    assert (w, h, len(raw)) == (1600, 1, 1600 * 4)

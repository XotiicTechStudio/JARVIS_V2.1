"""macOS/Linux PC control with the system tools faked: checks the exact commands we'd run."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from jarvis.tools import control, desk_unix


class Recorder:
    def __init__(self, replies: dict[str, str] | None = None) -> None:
        self.calls: list[list[str]] = []
        self.replies = replies or {}

    def __call__(self, args: list[str], timeout: float = 10) -> str:
        self.calls.append(list(args))
        for key, out in self.replies.items():
            if key in args:
                if out == "FAIL":
                    raise subprocess.CalledProcessError(1, args)
                return out
        return ""


@pytest.fixture
def linux(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    rec = Recorder({"getmouselocation": "X=500\nY=400\nSCREEN=0\nWINDOW=1\n",
                    "getdisplaygeometry": "1920 1080\n"})
    monkeypatch.setattr(desk_unix, "_out", rec)
    monkeypatch.setattr(desk_unix.shutil, "which", lambda c: "/usr/bin/" + c)
    monkeypatch.setenv("DISPLAY", ":0")
    return rec


def test_linux_keys_and_typing(linux: Recorder) -> None:
    d = desk_unix.LinuxDesktop()
    d.keys(control.parse_keys("ctrl+shift+s"))
    assert linux.calls[-1] == ["xdotool", "key", "--clearmodifiers", "ctrl+shift+s"]
    d.keys(control.parse_keys("win+pagedown"))
    assert linux.calls[-1][-1] == "super+Next"
    linux.calls.clear()
    d.type_text("hi; rm -rf /\nok")  # text is one argument, never a shell line
    typed = [c for c in linux.calls if c[1] == "type"]
    assert typed[0] == ["xdotool", "type", "--delay", "4", "--", "hi; rm -rf /"]
    assert typed[1][-1] == "ok"
    assert ["xdotool", "key", "--clearmodifiers", "Return"] in linux.calls


def test_linux_mouse(linux: Recorder) -> None:
    d = desk_unix.LinuxDesktop()
    assert d.screen_size() == (1920, 1080)
    d.click(10, 20, "right", True)
    assert linux.calls[-2] == ["xdotool", "mousemove", "10", "20"]
    assert linux.calls[-1] == ["xdotool", "click", "--repeat", "2", "3"]
    d.scroll(-3)
    assert linux.calls[-1] == ["xdotool", "click", "--repeat", "3", "5"]


def test_linux_emergency_corner(monkeypatch: pytest.MonkeyPatch, linux: Recorder) -> None:
    linux.replies["getmouselocation"] = "X=0\nY=1\n"
    with pytest.raises(desk_unix.Aborted):
        desk_unix.LinuxDesktop().type_text("x")
    assert not [c for c in linux.calls if "type" in c]


def test_linux_needs_xdotool_and_x11(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(desk_unix.shutil, "which", lambda c: None)
    with pytest.raises(desk_unix.Aborted, match="xdotool"):
        desk_unix.LinuxDesktop().screen_size()
    monkeypatch.setattr(desk_unix.shutil, "which", lambda c: "/usr/bin/" + c)
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.delenv("DISPLAY", raising=False)
    with pytest.raises(desk_unix.Aborted, match="Wayland"):
        desk_unix.LinuxDesktop().screen_size()


def test_linux_focus(linux: Recorder) -> None:
    linux.replies.update({"search": "11\n12\n"})
    names = {"11": "J.A.R.V.I.S command center", "12": "Notes - Text Editor"}

    def out(args: list[str], timeout: float = 10) -> str:
        linux.calls.append(list(args))
        if args[1] == "getwindowname":
            return names[args[2]]
        if args[1] == "search":
            return "11\n12\n"
        return ""

    desk_unix._out = out  # type: ignore[assignment]  # monkeypatch restores the original
    assert desk_unix.LinuxDesktop().focus("text editor") == "Notes - Text Editor"
    assert linux.calls[-1] == ["xdotool", "windowactivate", "--sync", "12"]


def test_desktop_files(tmp_path: Path) -> None:
    good = tmp_path / "org.gimp.desktop"
    good.write_text("[Desktop Entry]\nType=Application\nName=GIMP\nExec=gimp %U\n")
    hidden = tmp_path / "helper.desktop"
    hidden.write_text("[Desktop Entry]\nType=Application\nName=Helper\nNoDisplay=true\n")
    link = tmp_path / "site.desktop"
    link.write_text("[Desktop Entry]\nType=Link\nName=Site\nURL=http://x\n")
    assert desk_unix.read_desktop_file(good) == "gimp"
    assert desk_unix.read_desktop_file(hidden) is None
    assert desk_unix.read_desktop_file(link) is None
    with pytest.raises(ValueError):
        desk_unix.launch_desktop_file(tmp_path / "evil.sh")


def test_linux_fullscreen(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(desk_unix.shutil, "which", lambda c: "/usr/bin/" + c)
    monkeypatch.setenv("DISPLAY", ":0")
    replies = {"getactivewindow": "77\n",
               "xprop": "_NET_WM_STATE(ATOM) = _NET_WM_STATE_FULLSCREEN\n"
                        "_NET_WM_PID(CARDINAL) = 4242\n"}
    monkeypatch.setattr(desk_unix, "_out",
                        lambda a, timeout=10: replies["xprop" if a[0] == "xprop" else a[1]])
    assert desk_unix.linux_fullscreen_app(frozenset({4242})) is None  # our own window
    assert desk_unix.linux_fullscreen_app() is not None
    replies["xprop"] = "_NET_WM_STATE(ATOM) = \n_NET_WM_PID(CARDINAL) = 4242\n"
    assert desk_unix.linux_fullscreen_app() is None


def test_screenshot_fits_mouse_space(tmp_path: Path) -> None:
    from PIL import Image

    p = tmp_path / "s.png"
    Image.new("RGB", (8, 4), (255, 0, 0)).save(p)
    w, h, raw = desk_unix.load_png(p)
    assert (w, h) == (8, 4) and raw[:4] == b"\x00\x00\xff\xff"  # BGRA
    w, h, raw = desk_unix.fit(w, h, raw, (4, 2))  # a 2x (Retina) capture
    assert (w, h, len(raw)) == (4, 2, 32)


class FakeCG:
    """Stands in for CoreGraphics: records events instead of posting them."""

    def __init__(self) -> None:
        self.events: list[tuple[str, Any]] = []
        self.where = desk_unix.CGPoint(300.0, 300.0)

    def __getattr__(self, name: str) -> Any:
        def fn(*a: Any) -> Any:
            if name == "CGEventGetLocation":
                return self.where
            if name in ("CGDisplayPixelsWide", "CGDisplayPixelsHigh"):
                return 1440 if name.endswith("Wide") else 900
            self.events.append((name, a))
            return len(self.events)
        return fn


def test_mac_keys_and_click(monkeypatch: pytest.MonkeyPatch) -> None:
    d = desk_unix.MacDesktop()
    cg = FakeCG()
    d._cg = cg
    monkeypatch.setattr(d, "_trusted", lambda: None)
    assert d.screen_size() == (1440, 900)
    d.keys(control.parse_keys("win+k"))  # Command+K on a Mac
    downs = [a for n, a in cg.events if n == "CGEventCreateKeyboardEvent" and a[2]]
    assert [a[1] for a in downs] == [55, 40]
    flags = [a[1] for n, a in cg.events if n == "CGEventSetFlags"]
    assert flags[:2] == [0x100000, 0x100000]
    cg.events.clear()
    d.click(10, 20, "left", False)
    kinds = [a[1] for n, a in cg.events if n == "CGEventCreateMouseEvent"]
    assert kinds == [5, 1, 2]  # move, down, up
    cg.where = desk_unix.CGPoint(0.0, 0.0)
    with pytest.raises(desk_unix.Aborted):
        d.type_text("x")


def test_mac_apps_and_focus_args(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    rec = Recorder({"osascript": "Notes"})
    monkeypatch.setattr(desk_unix, "_out", rec)
    assert desk_unix.MacDesktop().focus('evil" & do shell script "x') == "Notes"
    args = rec.calls[0]
    assert args[:2] == ["osascript", "-e"] and args[3] == 'evil" & do shell script "x'
    assert "evil" not in args[2]  # the words are an argument, never part of the script


def test_platform_choice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(control.sys, "platform", "darwin")
    assert isinstance(control.make_desktop(), desk_unix.MacDesktop)
    monkeypatch.setattr(control.sys, "platform", "linux")
    assert isinstance(control.make_desktop(), desk_unix.LinuxDesktop)

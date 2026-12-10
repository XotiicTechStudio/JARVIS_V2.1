"""Full PC control on macOS and Linux with each system's own tools, the same actions as the
Windows Desktop in tools/control.py: keyboard, mouse, screenshots, focusing windows, starting
apps and the list of installed apps.

macOS: CoreGraphics events (built in; needs Accessibility permission), `screencapture` (needs
Screen Recording permission) and AppleScript (System Events) for windows.
Linux: `xdotool` (X11 sessions), a screenshot tool that is installed (grim, gnome-screenshot,
spectacle, scrot or ImageMagick `import`) and the .desktop files of installed apps.

Every command is a fixed argument list; user text only ever goes in as one argument (never
through a shell, never inside a script)."""

from __future__ import annotations

import ctypes
import glob
import os
import re
import shutil
import subprocess  # noqa: S404 (fixed argument lists only)
import tempfile
import time
from configparser import ConfigParser
from pathlib import Path
from typing import Any

from jarvis.system import desktop

# Windows virtual-key codes (what control.parse_keys gives) -> each system's key names
_VK_NAMES = {0x11: "ctrl", 0x10: "shift", 0x12: "alt", 0x5B: "super", 0x0D: "enter",
             0x09: "tab", 0x1B: "esc", 0x20: "space", 0x08: "backspace", 0x2E: "delete",
             0x24: "home", 0x23: "end", 0x21: "pageup", 0x22: "pagedown", 0x26: "up",
             0x28: "down", 0x25: "left", 0x27: "right", 0x2D: "insert", 0x2C: "printscreen",
             0x14: "capslock", **{0x6F + i: f"f{i}" for i in range(1, 13)}}


class Aborted(Exception):
    pass


def _name(vk: int) -> str:
    if vk in _VK_NAMES:
        return _VK_NAMES[vk]
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk).lower()
    raise ValueError(f"unknown key code {vk}")


def _out(args: list[str], timeout: float = 10) -> str:
    """Runs a fixed argument list and returns what it printed (errors raise)."""
    r = subprocess.run(args, capture_output=True, text=True, timeout=timeout,  # noqa: S603
                       check=True)
    return r.stdout


def load_png(path: Path) -> tuple[int, int, bytes]:
    """A PNG/BMP/PPM file -> (width, height, BGRA top-down rows)."""
    from PIL import Image

    with Image.open(path) as im:
        rgba = im.convert("RGBA")
        r, g, b, a = rgba.split()
        bgra = Image.merge("RGBA", (b, g, r, a))
        return bgra.width, bgra.height, bgra.tobytes()


def fit(width: int, height: int, bgra: bytes, size: tuple[int, int]) -> tuple[int, int, bytes]:
    """Scales a screenshot to the mouse's coordinate space (a Retina/HiDPI capture has 2x the
    pixels), so a position seen on the screenshot is the position a click goes to."""
    if (width, height) == size or size[0] <= 0 or size[1] <= 0:
        return width, height, bgra
    from PIL import Image

    im = Image.frombytes("RGBA", (width, height), bgra).resize(size, Image.Resampling.BILINEAR)
    return size[0], size[1], im.tobytes()


# --- macOS ---------------------------------------------------------------------------------
MAC_KEYS = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11,
    "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21,
    "6": 22, "5": 23, "9": 25, "7": 26, "8": 28, "0": 29, "o": 31, "u": 32, "i": 34, "p": 35,
    "l": 37, "j": 38, "k": 40, "n": 45, "m": 46, "enter": 36, "tab": 48, "space": 49,
    "backspace": 51, "esc": 53, "super": 55, "shift": 56, "capslock": 57, "alt": 58,
    "ctrl": 59, "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98,
    "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111, "insert": 114, "home": 115,
    "pageup": 116, "delete": 117, "end": 119, "pagedown": 121, "left": 123, "right": 124,
    "down": 125, "up": 126, "printscreen": 105,  # F13
}
MAC_FLAGS = {"shift": 0x20000, "ctrl": 0x40000, "alt": 0x80000, "super": 0x100000}

_FOCUS_SCRIPT = """on run argv
    set wanted to item 1 of argv
    tell application "System Events"
        repeat with p in (every process whose background only is false)
            if name of p does not contain "JARVIS" then
                repeat with w in (every window of p)
                    set t to ""
                    try
                        set t to name of w as text
                    end try
                    if t contains wanted then
                        set frontmost of p to true
                        try
                            perform action "AXRaise" of w
                        end try
                        return t
                    end if
                end repeat
            end if
        end repeat
        repeat with p in (every process whose background only is false)
            if name of p contains wanted and name of p does not contain "JARVIS" then
                set frontmost of p to true
                return name of p as text
            end if
        end repeat
    end tell
    return ""
end run"""


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class MacDesktop:
    """Keyboard and mouse through CoreGraphics events, screenshots through screencapture."""

    CG = "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
    CF = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
    AX = "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"

    def __init__(self) -> None:
        self._cg: Any = None

    @property
    def cg(self) -> Any:
        if self._cg is None:
            cg: Any = ctypes.CDLL(self.CG)
            vp, u32, i32 = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int32
            cg.CGMainDisplayID.restype = u32
            cg.CGDisplayPixelsWide.restype = ctypes.c_size_t
            cg.CGDisplayPixelsWide.argtypes = [u32]
            cg.CGDisplayPixelsHigh.restype = ctypes.c_size_t
            cg.CGDisplayPixelsHigh.argtypes = [u32]
            cg.CGEventCreate.restype, cg.CGEventCreate.argtypes = vp, [vp]
            cg.CGEventGetLocation.restype, cg.CGEventGetLocation.argtypes = CGPoint, [vp]
            cg.CGEventCreateKeyboardEvent.restype = vp
            cg.CGEventCreateKeyboardEvent.argtypes = [vp, ctypes.c_uint16, ctypes.c_bool]
            cg.CGEventKeyboardSetUnicodeString.argtypes = [vp, ctypes.c_ulong,
                                                           ctypes.POINTER(ctypes.c_uint16)]
            cg.CGEventSetFlags.argtypes = [vp, ctypes.c_uint64]
            cg.CGEventPost.argtypes = [u32, vp]
            cg.CGEventCreateMouseEvent.restype = vp
            cg.CGEventCreateMouseEvent.argtypes = [vp, u32, CGPoint, u32]
            cg.CGEventSetIntegerValueField.argtypes = [vp, u32, ctypes.c_int64]
            cg.CGEventCreateScrollWheelEvent2.restype = vp  # the non-variadic one (10.13+)
            cg.CGEventCreateScrollWheelEvent2.argtypes = [vp, u32, u32, i32, i32, i32]
            cf = ctypes.CDLL(self.CF)
            cf.CFRelease.argtypes = [vp]
            cg.release = cf.CFRelease
            self._cg = cg
        return self._cg

    def _trusted(self) -> None:
        """Posting keys/clicks silently does nothing without Accessibility permission."""
        try:
            ax = ctypes.CDLL(self.AX)
            ax.AXIsProcessTrusted.restype = ctypes.c_bool
            ok = bool(ax.AXIsProcessTrusted())
        except (OSError, AttributeError):
            return
        if not ok:
            raise Aborted("macOS hasn't allowed JARVIS to control the keyboard and mouse yet: "
                          "System Settings > Privacy & Security > Accessibility, turn JARVIS on")

    def _post(self, ev: Any) -> None:
        self.cg.CGEventPost(0, ev)  # kCGHIDEventTap
        self.cg.release(ev)

    def screen_size(self) -> tuple[int, int]:
        d = self.cg.CGMainDisplayID()
        return int(self.cg.CGDisplayPixelsWide(d)), int(self.cg.CGDisplayPixelsHigh(d))

    def _where(self) -> CGPoint:
        ev = self.cg.CGEventCreate(None)
        p: CGPoint = self.cg.CGEventGetLocation(ev)
        self.cg.release(ev)
        return p

    def check_abort(self) -> None:
        p = self._where()
        if p.x <= 2 and p.y <= 2:
            raise Aborted("stopped: the mouse is in the top-left corner (the emergency stop)")

    def type_text(self, text: str) -> None:
        self._trusted()
        for ch in text:
            self.check_abort()
            if ch == "\n":
                self.keys([0x0D])
                continue
            units = ch.encode("utf-16-le")
            buf = (ctypes.c_uint16 * (len(units) // 2)).from_buffer_copy(units)
            for down in (True, False):
                ev = self.cg.CGEventCreateKeyboardEvent(None, 0, down)
                self.cg.CGEventKeyboardSetUnicodeString(ev, len(buf), buf)
                self._post(ev)
            time.sleep(0.004)

    def keys(self, vks: list[int]) -> None:
        self._trusted()
        self.check_abort()
        names = [_name(v) for v in vks]
        flags = 0
        for n in names:
            flags |= MAC_FLAGS.get(n, 0)
        for down, order in ((True, names), (False, list(reversed(names)))):
            for n in order:
                ev = self.cg.CGEventCreateKeyboardEvent(None, MAC_KEYS[n], down)
                self.cg.CGEventSetFlags(ev, flags if down else 0)
                self._post(ev)
                time.sleep(0.02)

    def click(self, x: int, y: int, button: str, double: bool) -> None:
        self._trusted()
        self.check_abort()
        self.move(x, y)
        time.sleep(0.05)
        down, up, btn = {"left": (1, 2, 0), "right": (3, 4, 1), "middle": (25, 26, 2)}[button]
        pt = CGPoint(float(x), float(y))
        for n in range(1, (2 if double else 1) + 1):
            for kind in (down, up):
                ev = self.cg.CGEventCreateMouseEvent(None, kind, pt, btn)
                self.cg.CGEventSetIntegerValueField(ev, 1, n)  # kCGMouseEventClickState
                self._post(ev)
            time.sleep(0.08)

    def move(self, x: int, y: int) -> None:
        self.check_abort()
        ev = self.cg.CGEventCreateMouseEvent(None, 5, CGPoint(float(x), float(y)), 0)
        self._post(ev)

    def scroll(self, amount: int) -> None:
        self._trusted()
        self.check_abort()
        ev = self.cg.CGEventCreateScrollWheelEvent2(None, 1, 1, int(amount) * 3, 0, 0)  # lines
        self._post(ev)

    def screenshot(self) -> tuple[int, int, bytes]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "screen.png"
            subprocess.run(["screencapture", "-x", "-m", "-t", "png", str(path)],  # noqa: S603,S607
                           check=True, timeout=20, capture_output=True)
            if not path.exists():
                raise Aborted("macOS didn't take the screenshot: allow JARVIS in System "
                              "Settings > Privacy & Security > Screen Recording")
            shot = load_png(path)
        return fit(*shot, self.screen_size())

    def focus(self, words: str) -> str | None:
        title = _out(["osascript", "-e", _FOCUS_SCRIPT, words], timeout=15).strip()
        return title or None

    def start(self, target: str) -> None:
        desktop.start_app(target)


def mac_installed_apps() -> dict[str, str]:
    """Apps in the Applications folders: lowercase name -> the .app path."""
    apps: dict[str, str] = {}
    roots = ["/Applications", "/Applications/Utilities", str(Path.home() / "Applications"),
             "/System/Applications", "/System/Applications/Utilities"]
    for root in roots:
        for p in sorted(glob.glob(os.path.join(root, "*.app"))
                        + glob.glob(os.path.join(root, "*", "*.app"))):
            name = Path(p).stem.lower()
            if "uninstall" not in name and name not in apps:
                apps[name] = p
    return apps


# --- Linux ---------------------------------------------------------------------------------
X_KEYS = {"ctrl": "ctrl", "shift": "shift", "alt": "alt", "super": "super", "enter": "Return",
          "tab": "Tab", "esc": "Escape", "space": "space", "backspace": "BackSpace",
          "delete": "Delete", "home": "Home", "end": "End", "pageup": "Prior",
          "pagedown": "Next", "up": "Up", "down": "Down", "left": "Left", "right": "Right",
          "insert": "Insert", "printscreen": "Print", "capslock": "Caps_Lock",
          **{f"f{i}": f"F{i}" for i in range(1, 13)}}

SHOT_TOOLS: list[tuple[str, list[str]]] = [  # {out} = the file to write
    ("grim", ["grim", "{out}"]),
    ("gnome-screenshot", ["gnome-screenshot", "-f", "{out}"]),
    ("spectacle", ["spectacle", "-b", "-n", "-f", "-o", "{out}"]),
    ("scrot", ["scrot", "-o", "{out}"]),
    ("import", ["import", "-window", "root", "{out}"]),
]


def wayland_only() -> bool:
    return os.environ.get("XDG_SESSION_TYPE") == "wayland" and not os.environ.get("DISPLAY")


class LinuxDesktop:
    """Keyboard, mouse and windows through xdotool; screenshots through the installed tool."""

    def _xdo(self, *args: str) -> str:
        if shutil.which("xdotool") is None:
            raise Aborted("keyboard and mouse control on Linux needs xdotool "
                          "(for example: sudo apt install xdotool)")
        if wayland_only():
            raise Aborted("this is a Wayland session without X11, so apps can't be controlled; "
                          "log in with an 'Xorg'/'X11' session for full PC control")
        return _out(["xdotool", *args])

    def screen_size(self) -> tuple[int, int]:
        w, h = self._xdo("getdisplaygeometry").split()[:2]
        return int(w), int(h)

    def check_abort(self) -> None:
        loc = dict(part.split("=", 1) for part in self._xdo("getmouselocation", "--shell").split()
                   if "=" in part)
        if int(loc.get("X", 99)) <= 2 and int(loc.get("Y", 99)) <= 2:
            raise Aborted("stopped: the mouse is in the top-left corner (the emergency stop)")

    def type_text(self, text: str) -> None:
        for i, line in enumerate(text.split("\n")):
            if i:
                self.keys([0x0D])
            for start in range(0, len(line), 24):  # small pieces, checking the stop corner
                self.check_abort()
                self._xdo("type", "--delay", "4", "--", line[start:start + 24])

    def keys(self, vks: list[int]) -> None:
        self.check_abort()
        combo = "+".join(X_KEYS.get(n, n) for n in (_name(v) for v in vks))
        self._xdo("key", "--clearmodifiers", combo)

    def click(self, x: int, y: int, button: str, double: bool) -> None:
        self.check_abort()
        self._xdo("mousemove", str(int(x)), str(int(y)))
        time.sleep(0.05)
        btn = {"left": "1", "middle": "2", "right": "3"}[button]
        self._xdo("click", "--repeat", "2" if double else "1", btn)

    def move(self, x: int, y: int) -> None:
        self.check_abort()
        self._xdo("mousemove", str(int(x)), str(int(y)))

    def scroll(self, amount: int) -> None:
        self.check_abort()
        if amount:
            self._xdo("click", "--repeat", str(abs(int(amount))), "4" if amount > 0 else "5")

    def screenshot(self) -> tuple[int, int, bytes]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "screen.png"
            for tool, args in SHOT_TOOLS:
                if shutil.which(tool) is None:
                    continue
                cmd = [a.replace("{out}", str(path)) for a in args]
                try:
                    subprocess.run(cmd, check=True, timeout=20, capture_output=True)  # noqa: S603
                except (subprocess.SubprocessError, OSError):
                    continue
                if path.exists() and path.stat().st_size:
                    shot = load_png(path)
                    try:
                        size = self.screen_size()
                    except (Aborted, subprocess.SubprocessError, OSError, ValueError):
                        return shot
                    return fit(*shot, size)
        raise Aborted("no screenshot tool worked; install one of: grim (Wayland), "
                      "gnome-screenshot, spectacle, scrot or imagemagick")

    def focus(self, words: str) -> str | None:
        try:
            ids = self._xdo("search", "--onlyvisible", "--name", re.escape(words)).split()
        except subprocess.CalledProcessError:
            return None  # xdotool search exits 1 when nothing matches
        for wid in ids:
            try:
                title = self._xdo("getwindowname", wid).strip()
            except subprocess.CalledProcessError:
                continue
            if "J.A.R.V.I.S" in title or words.lower() not in title.lower():
                continue
            self._xdo("windowactivate", "--sync", wid)
            return title
        return None

    def start(self, target: str) -> None:
        if target.startswith("desktop:"):
            launch_desktop_file(Path(target[8:]))
        else:
            desktop.start_app(target)


DESKTOP_DIRS = ["/usr/share/applications", "/usr/local/share/applications",
                "/var/lib/flatpak/exports/share/applications",
                "/var/lib/snapd/desktop/applications"]


def linux_installed_apps() -> dict[str, str]:
    """Apps from the .desktop files menus use: lowercase name -> 'desktop:<file>'."""
    home = Path.home()
    dirs = [str(home / ".local/share/applications"),
            str(home / ".local/share/flatpak/exports/share/applications"), *DESKTOP_DIRS]
    apps: dict[str, str] = {}
    for d in dirs:
        for p in sorted(glob.glob(os.path.join(d, "*.desktop"))):
            entry = read_desktop_file(Path(p))
            if entry and entry not in apps:
                apps[entry] = "desktop:" + p
    return apps


def read_desktop_file(path: Path) -> str | None:
    """The app's lowercase name, or None for hidden entries and non-apps."""
    cp = ConfigParser(interpolation=None, strict=False)
    try:
        cp.read(path, encoding="utf-8")
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    if not cp.has_section("Desktop Entry"):
        return None
    e = cp["Desktop Entry"]
    if e.get("Type", "Application") != "Application":
        return None
    if e.get("NoDisplay", "false").lower() == "true" or e.get("Hidden", "false").lower() == "true":
        return None
    name = e.get("Name", "").strip().lower()
    return name if name and "uninstall" not in name else None


def launch_desktop_file(path: Path) -> None:
    """Starts an app the way the menu would (the desktop's launcher reads the file)."""
    if not path.is_file() or path.suffix != ".desktop":
        raise ValueError("not an app entry")
    if shutil.which("gio"):
        desktop.run(["gio", "launch", str(path)])
    elif shutil.which("gtk-launch"):
        desktop.run(["gtk-launch", path.stem])
    elif shutil.which("kioclient"):
        desktop.run(["kioclient", "exec", str(path)])
    elif shutil.which("dex"):
        desktop.run(["dex", str(path)])
    else:
        raise desktop.NotSupported("no app launcher found (gio, gtk-launch, kioclient or dex)")


# --- game mode probes ----------------------------------------------------------------------
def linux_fullscreen_app(ignore_pids: frozenset[int] = frozenset()) -> str | None:
    """Name of the process whose window is full screen (X11 via xdotool + xprop), or None."""
    if wayland_only() or not (shutil.which("xdotool") and shutil.which("xprop")):
        return None
    try:
        wid = _out(["xdotool", "getactivewindow"], timeout=3).strip()
        state = _out(["xprop", "-id", wid, "_NET_WM_STATE", "_NET_WM_PID"], timeout=3)
    except (subprocess.SubprocessError, OSError):
        return None
    if "_NET_WM_STATE_FULLSCREEN" not in state:
        return None
    m = re.search(r"_NET_WM_PID\(CARDINAL\) = (\d+)", state)
    pid = int(m.group(1)) if m else 0
    if pid in ignore_pids:
        return None
    try:
        import psutil
        return str(psutil.Process(pid).name()) if pid else "a full-screen app"
    except Exception:
        return "a full-screen app"


_MAC_FULLSCREEN = """tell application "System Events"
    set p to first process whose frontmost is true
    set n to name of p
    try
        if value of attribute "AXFullScreen" of window 1 of p is true then return n
    end try
end tell
return \"\""""


def mac_fullscreen_app(ignore_pids: frozenset[int] = frozenset()) -> str | None:
    """Name of the front app when its window is in full screen, or None (needs Accessibility;
    without it macOS just answers nothing)."""
    try:
        name = _out(["osascript", "-e", _MAC_FULLSCREEN], timeout=5).strip()
    except (subprocess.SubprocessError, OSError):
        return None
    if not name or "jarvis" in name.lower():
        return None
    return name

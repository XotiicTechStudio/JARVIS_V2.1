"""Full PC control (opt-in, user-only switch): keyboard, mouse, screenshots, notes, any installed
app, focusing windows and sending Discord messages through the Discord app.

Safety that stays on even in full control (enforced in code):
- the tools only exist for the user's own mic and typed chat; voices heard from a call
  (Discord) never get tools (core/chat.py "guest" path);
- every action is audited as system:jarvis;
- slamming the mouse into the top-left corner of the screen aborts keyboard/mouse actions;
- typed text and keys have size limits; power actions still need a click in Approvals.
"""

from __future__ import annotations

import asyncio
import ctypes
import glob
import os
import re
import struct
import subprocess  # noqa: S404 (errors from the Mac/Linux tools)
import sys
import time
import zlib
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from jarvis.core.permissions import Risk
from jarvis.tools.base import Param, Tool, ToolBox
from jarvis.tools.desk_unix import Aborted

MAX_TYPE = 2000
NOTE_MAX = 20000

VK_NAMES: dict[str, int] = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "windows": 0x5B,
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "insert": 0x2D, "printscreen": 0x2C, "capslock": 0x14,
    **{f"f{i}": 0x6F + i for i in range(1, 13)},
}


def parse_keys(combo: str) -> list[int]:
    """'ctrl+shift+s' -> virtual-key codes. ValueError for unknown keys."""
    out = []
    for part in re.split(r"\s*\+\s*", combo.strip().lower()):
        if part in VK_NAMES:
            out.append(VK_NAMES[part])
        elif len(part) == 1 and part.isalnum():
            out.append(ord(part.upper()))
        else:
            raise ValueError(f"unknown key {part!r}")
    if not out or len(out) > 4:
        raise ValueError("1 to 4 keys, like ctrl+s")
    return out


def safe_title(title: str) -> str:
    t = re.sub(r"[^\w \-.,()']", "", title).strip()[:80]
    return t or "Note"


def png_bytes(width: int, height: int, bgra: bytes) -> bytes:
    """Minimal PNG writer (stdlib only): BGRA top-down rows -> RGB PNG."""
    rows = bytearray()
    stride = width * 4
    for y in range(height):
        row = bgra[y * stride:(y + 1) * stride]
        rows.append(0)
        rgb = bytearray(width * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = row[2::4], row[1::4], row[0::4]
        rows += rgb

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b""))


def shrink(width: int, height: int, bgra: bytes, max_w: int = 1600) -> tuple[int, int, bytes]:
    """Downscale a screenshot (nearest pixel) so a vision model reads it quickly."""
    if width <= max_w:
        return width, height, bgra
    import numpy as np

    f = width / max_w
    img = np.frombuffer(bgra, np.uint8).reshape(height, width, 4)
    ys = (np.arange(int(height / f)) * f).astype(int)
    xs = (np.arange(max_w) * f).astype(int)
    small = img[ys][:, xs]
    return small.shape[1], small.shape[0], small.tobytes()


class Desktop:
    """Keyboard, mouse, screen and windows through the Windows API (swapped for a fake in tests)."""

    def __init__(self) -> None:
        if sys.platform == "win32":
            try:  # real pixels for mouse coordinates and screenshots
                ctypes.windll.shcore.SetProcessDpiAwareness(2)  # type: ignore[attr-defined]
            except (OSError, AttributeError):
                pass

    @property
    def _u(self) -> Any:
        return ctypes.windll.user32  # type: ignore[attr-defined]

    def screen_size(self) -> tuple[int, int]:
        return int(self._u.GetSystemMetrics(0)), int(self._u.GetSystemMetrics(1))

    def check_abort(self) -> None:
        pt = (ctypes.c_long * 2)()
        self._u.GetCursorPos(pt)
        if pt[0] <= 2 and pt[1] <= 2:
            raise Aborted("stopped: the mouse is in the top-left corner (the emergency stop)")

    # keyboard
    def type_text(self, text: str) -> None:
        for ch in text:
            self.check_abort()
            if ch == "\n":
                self.keys([VK_NAMES["enter"]])
                continue
            for unit in struct.unpack(f"<{len(ch.encode('utf-16-le')) // 2}H",
                                      ch.encode("utf-16-le")):
                self._send_unicode(unit)
            time.sleep(0.004)

    def _send_unicode(self, unit: int) -> None:
        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                        ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                        ("dwExtraInfo", ctypes.c_void_p)]

        class INPUT(ctypes.Structure):
            class _U(ctypes.Union):
                _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
            _anonymous_ = ("u",)
            _fields_ = [("type", ctypes.c_ulong), ("u", _U)]

        down, up = INPUT(type=1), INPUT(type=1)
        down.ki = KEYBDINPUT(0, unit, 0x0004, 0, None)          # KEYEVENTF_UNICODE
        up.ki = KEYBDINPUT(0, unit, 0x0004 | 0x0002, 0, None)   # + KEYUP
        arr = (INPUT * 2)(down, up)
        self._u.SendInput(2, arr, ctypes.sizeof(INPUT))

    def keys(self, vks: list[int]) -> None:
        self.check_abort()
        for vk in vks:
            self._u.keybd_event(vk, 0, 0, 0)
            time.sleep(0.02)
        for vk in reversed(vks):
            self._u.keybd_event(vk, 0, 2, 0)
            time.sleep(0.02)

    # mouse
    def click(self, x: int, y: int, button: str, double: bool) -> None:
        self.check_abort()
        self._u.SetCursorPos(int(x), int(y))
        time.sleep(0.05)
        down, up = {"left": (0x02, 0x04), "right": (0x08, 0x10), "middle": (0x20, 0x40)}[button]
        for _ in range(2 if double else 1):
            self._u.mouse_event(down, 0, 0, 0, 0)
            self._u.mouse_event(up, 0, 0, 0, 0)
            time.sleep(0.08)

    def move(self, x: int, y: int) -> None:
        self.check_abort()
        self._u.SetCursorPos(int(x), int(y))

    def drag(self, points: list[tuple[int, int]], step_s: float = 0.003) -> None:
        """Holds the left button down along the points (drawing in Paint)."""
        if not points:
            return
        self.check_abort()
        self._u.SetCursorPos(int(points[0][0]), int(points[0][1]))
        time.sleep(0.02)
        self._u.mouse_event(0x02, 0, 0, 0, 0)                # left down
        try:
            for x, y in points[1:]:
                self._u.SetCursorPos(int(x), int(y))
                self._u.mouse_event(0x01, 0, 0, 0, 0)        # a move event at the new spot
                time.sleep(step_s)
        finally:
            self._u.mouse_event(0x04, 0, 0, 0, 0)            # left up, always

    def scroll(self, amount: int) -> None:
        self.check_abort()
        self._u.mouse_event(0x0800, 0, 0, int(amount) * 120, 0)

    # screen
    def screenshot(self) -> tuple[int, int, bytes]:
        u, g = self._u, ctypes.windll.gdi32  # type: ignore[attr-defined]
        w, h = self.screen_size()
        src = u.GetDC(0)
        mem = g.CreateCompatibleDC(src)
        bmp = g.CreateCompatibleBitmap(src, w, h)
        g.SelectObject(mem, bmp)
        g.BitBlt(mem, 0, 0, w, h, src, 0, 0, 0x00CC0020)  # SRCCOPY
        header = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bmi = ctypes.create_string_buffer(header, 44)
        buf = ctypes.create_string_buffer(w * h * 4)
        g.GetDIBits(mem, bmp, 0, h, buf, bmi, 0)
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(0, src)
        return w, h, buf.raw

    # windows
    def focus(self, words: str) -> str | None:
        """Brings the first visible window whose title contains `words` to the front."""
        found: list[tuple[int, str]] = []
        proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)  # type: ignore[attr-defined,unused-ignore]

        def each(hwnd: int, _: Any) -> bool:
            if self._u.IsWindowVisible(hwnd):
                n = self._u.GetWindowTextLengthW(hwnd)
                if n:
                    buf = ctypes.create_unicode_buffer(n + 1)
                    self._u.GetWindowTextW(hwnd, buf, n + 1)
                    if words.lower() in buf.value.lower() and "J.A.R.V.I.S" not in buf.value:
                        found.append((hwnd, buf.value))
                        return False
            return True

        self._u.EnumWindows(proto(each), 0)
        if not found:
            return None
        hwnd, title = found[0]
        self._u.ShowWindow(hwnd, 9)  # restore
        self._u.keybd_event(0x12, 0, 0, 0)  # an Alt tap lets us take the foreground
        self._u.SetForegroundWindow(hwnd)
        self._u.keybd_event(0x12, 0, 2, 0)
        return title

    def start(self, target: str) -> None:
        os.startfile(target)  # type: ignore[attr-defined]  # noqa: S606


def start_menu_apps() -> dict[str, str]:
    """Installed apps from the Start menu: lowercase name -> shortcut path."""
    roots = [os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs"),
             os.path.expandvars(r"%AppData%\Microsoft\Windows\Start Menu\Programs")]
    apps: dict[str, str] = {}
    for r in roots:
        for p in glob.glob(os.path.join(r, "**", "*.lnk"), recursive=True):
            name = Path(p).stem.lower()
            if "uninstall" not in name and name not in apps:
                apps[name] = p
    return apps


def installed_apps() -> dict[str, str]:
    """Installed apps on this system: lowercase name -> what start() opens."""
    from jarvis.tools import desk_unix

    if sys.platform == "darwin":
        return desk_unix.mac_installed_apps()
    if sys.platform.startswith("linux"):
        return desk_unix.linux_installed_apps()
    return start_menu_apps()


def make_desktop() -> Any:
    """The keyboard/mouse/screen backend for this system (same methods everywhere)."""
    from jarvis.tools import desk_unix

    if sys.platform == "darwin":
        return desk_unix.MacDesktop()
    if sys.platform.startswith("linux"):
        return desk_unix.LinuxDesktop()
    return Desktop()


# the "command" key on a Mac does what Ctrl does on Windows/Linux (copy, Discord's Ctrl+K)
MOD = "win" if sys.platform == "darwin" else "ctrl"


def find_app(name: str, apps: dict[str, str]) -> tuple[str, str] | None:
    n = name.lower().strip()
    if n in apps:
        return n, apps[n]
    hits = sorted((k for k in apps if n in k), key=len)
    if hits:
        return hits[0], apps[hits[0]]
    words = set(n.split())
    scored = sorted(((len(words & set(k.split())), k) for k in apps), reverse=True)
    if scored and scored[0][0] > 0:
        return scored[0][1], apps[scored[0][1]]
    return None


Describe = Callable[[bytes, str], Awaitable[str]]  # (png, question) -> what the model sees


def install(box: ToolBox, enabled: Callable[[], Awaitable[bool]], files_dir: Path,
            desk: Any = None, describe: Describe | None = None) -> None:
    d = desk or make_desktop()
    shots = files_dir / "Screenshots"   # on D: by default (settings.files_dir)
    notes = files_dir / "Notes"

    def gated(fn: Callable[[dict[str, Any]], Awaitable[str]]
              ) -> Callable[[dict[str, Any]], Awaitable[str]]:
        async def run(a: dict[str, Any]) -> str:
            if not await enabled():
                return ("Not done: full PC control is off. The user can turn it on in "
                        "Settings > PC control.")
            try:
                return await fn(a)
            except Aborted as e:
                return f"Not done: {e}."
            except (OSError, RuntimeError, subprocess.SubprocessError) as e:
                return f"Not done: {e}."
        return run

    async def type_text(a: dict[str, Any]) -> str:
        await asyncio.sleep(0.4)  # let the target window settle
        await asyncio.to_thread(d.type_text, a["text"])
        return f"Typed {len(a['text'])} characters into the window in front."

    async def press(a: dict[str, Any]) -> str:
        await asyncio.to_thread(d.keys, parse_keys(a["keys"]))
        return f"Pressed {a['keys']}."

    async def click(a: dict[str, Any]) -> str:
        w, h = d.screen_size()
        x, y = int(a["x"]), int(a["y"])
        if not (0 <= x < w and 0 <= y < h):
            return f"Not done: ({x}, {y}) is off the screen ({w}x{h})."
        await asyncio.to_thread(d.click, x, y, a.get("button", "left"), bool(a.get("double")))
        return f"Clicked {a.get('button', 'left')} at ({x}, {y})."

    async def scroll(a: dict[str, Any]) -> str:
        await asyncio.to_thread(d.scroll, int(a["amount"]))
        return f"Scrolled {a['amount']}."

    async def screenshot(a: dict[str, Any]) -> str:
        w, h, raw = await asyncio.to_thread(d.screenshot)
        shots.mkdir(parents=True, exist_ok=True)
        path = shots / f"screenshot {datetime.now():%Y-%m-%d %H-%M-%S}.png"
        await asyncio.to_thread(path.write_bytes, png_bytes(w, h, raw))
        return (f"Saved a {w}x{h} screenshot to {path}. (Use look_at_screen to see what's on it.)")

    async def look(a: dict[str, Any]) -> str:
        if describe is None:
            return "Not done: no vision model is set up (install gemma4 in Settings)."
        w, h, raw = await asyncio.to_thread(d.screenshot)
        w, h, raw = await asyncio.to_thread(shrink, w, h, raw)
        png = await asyncio.to_thread(png_bytes, w, h, raw)
        seen = await describe(png, a.get("question") or "Describe what is on the screen.")
        return "What the screen shows (from a screenshot just now):\n" + seen.strip()

    async def note(a: dict[str, Any]) -> str:
        notes.mkdir(parents=True, exist_ok=True)
        path = notes / f"{safe_title(a.get('title') or 'Notes')}.txt"
        stamp = f"[{datetime.now():%Y-%m-%d %H:%M}]\n"
        with path.open("a", encoding="utf-8") as f:
            f.write(stamp + a["text"].strip() + "\n\n")
        if a.get("open"):
            await asyncio.to_thread(d.start, str(path))
        return f"Saved the note to {path}."

    async def open_any(a: dict[str, Any]) -> str:
        hit = find_app(a["name"], await asyncio.to_thread(installed_apps))
        if hit is None:
            return f"Not done: no installed app matches {a['name']!r}."
        await asyncio.to_thread(d.start, hit[1])
        return f"Opened {hit[0]}."

    async def focus(a: dict[str, Any]) -> str:
        title = await asyncio.to_thread(d.focus, a["title"])
        await asyncio.sleep(0.3)
        return f"Brought '{title}' to the front." if title else \
            f"Not done: no open window title contains {a['title']!r}."

    async def discord(a: dict[str, Any]) -> str:
        """Discord's own quick switcher (Ctrl+K): @user, #channel or *server, then the text."""
        kind, target, text = a.get("kind", "user"), a["target"].strip(), a["message"]
        prefix = {"user": "@", "channel": "#", "server": "*"}[kind]
        await asyncio.to_thread(d.start, "discord://")
        await asyncio.sleep(2.0)
        if await asyncio.to_thread(d.focus, "Discord") is None:
            return "Not done: Discord isn't open (start it and log in first)."
        await asyncio.sleep(0.5)
        if a.get("server") and kind == "channel":
            await asyncio.to_thread(d.keys, parse_keys(MOD + "+k"))
            await asyncio.sleep(0.6)
            await asyncio.to_thread(d.type_text, "*" + a["server"].strip())
            await asyncio.sleep(1.0)
            await asyncio.to_thread(d.keys, [VK_NAMES["enter"]])
            await asyncio.sleep(1.2)
        await asyncio.to_thread(d.keys, parse_keys(MOD + "+k"))
        await asyncio.sleep(0.6)
        await asyncio.to_thread(d.type_text, prefix + target)
        await asyncio.sleep(1.2)  # let the switcher find it
        await asyncio.to_thread(d.keys, [VK_NAMES["enter"]])
        await asyncio.sleep(1.2)
        if kind == "server":
            return f"Opened the {target} server in Discord (no message sent: pick a channel)."
        await asyncio.to_thread(d.type_text, text)
        await asyncio.sleep(0.2)
        await asyncio.to_thread(d.keys, [VK_NAMES["enter"]])
        where = f"#{target}" + (f" in {a['server']}" if a.get("server") else "") \
            if kind == "channel" else f"@{target}"
        return (f"Sent to {where} in Discord using the quick switcher (it picks the best "
                "match for the name; check it went to the right place).")

    tools = [
        Tool("type_text", "Type text into whatever window is in front (focus or open the app "
             "first). New lines press Enter.", Risk.MONITOR, gated(type_text),
             {"text": Param("string", "Text to type", max_len=MAX_TYPE)}, ("text",),
             summary=lambda a: f"Type {len(a['text'])} chars"),
        Tool("press_keys", "Press a key or shortcut, e.g. enter, ctrl+s, alt+tab, f5. "
             "win = the Windows key, "
             "Command on a Mac, Super on Linux.",
             Risk.MONITOR, gated(press), {"keys": Param("string", "Keys joined by +",
                                                        max_len=40)}, ("keys",),
             summary=lambda a: f"Press {a['keys']}"),
        Tool("mouse_click", "Click at a screen position in pixels (0,0 = top-left).",
             Risk.MONITOR, gated(click),
             {"x": Param("integer", "x pixel", minimum=0, maximum=20000),
              "y": Param("integer", "y pixel", minimum=0, maximum=20000),
              "button": Param("string", "left, right or middle",
                              enum=("left", "right", "middle")),
              "double": Param("integer", "1 for a double-click", minimum=0, maximum=1)},
             ("x", "y"), summary=lambda a: f"Click ({a['x']}, {a['y']})"),
        Tool("mouse_scroll", "Scroll the mouse wheel: positive = up, negative = down.",
             Risk.MONITOR, gated(scroll),
             {"amount": Param("integer", "Notches, -20 to 20", minimum=-20, maximum=20)},
             ("amount",), summary=lambda a: f"Scroll {a['amount']}"),
        Tool("screenshot", "Take a screenshot and save it (in the JARVIS Files folder).",
             Risk.MONITOR, gated(screenshot), summary=lambda a: "Screenshot"),
        Tool("look_at_screen", "Actually look at the user's screen now (screenshot + vision "
             "model) and answer a question about it. The only way you can see the screen.",
             Risk.MONITOR, gated(look),
             {"question": Param("string", "What to look for", max_len=500)}, (),
             summary=lambda a: "Look at the screen"),
        Tool("write_note", "Save a note in JARVIS Files/Notes (adds to the note if it "
             "exists). open=1 opens it afterwards.", Risk.MONITOR, gated(note),
             {"title": Param("string", "Note name", max_len=80),
              "text": Param("string", "The note", max_len=NOTE_MAX),
              "open": Param("integer", "1 to open it", minimum=0, maximum=1)},
             ("text",), summary=lambda a: f"Note: {a.get('title') or 'Notes'}"),
        Tool("open_any_app", "Open any installed app by name (Start menu, Applications "
             "folder or app menu).",
             Risk.MONITOR, gated(open_any),
             {"name": Param("string", "App name, e.g. Photoshop", max_len=80)}, ("name",),
             summary=lambda a: f"Open {a['name']}"),
        Tool("focus_window", "Bring an open window to the front by part of its title.",
             Risk.MONITOR, gated(focus),
             {"title": Param("string", "Part of the window title", max_len=80)}, ("title",),
             summary=lambda a: f"Focus {a['title']}"),
        Tool("discord_message", "Send a Discord message through the Discord app: to a user "
             "(kind=user, target=their name), a channel (kind=channel, target=channel name, "
             "optional server=server name) or open a server (kind=server).", Risk.MONITOR,
             gated(discord),
             {"kind": Param("string", "user, channel or server",
                            enum=("user", "channel", "server")),
              "target": Param("string", "User, channel or server name", max_len=80),
              "server": Param("string", "Server the channel is in (optional)", max_len=80),
              "message": Param("string", "What to send", max_len=MAX_TYPE)},
             ("target", "message"),
             summary=lambda a: f"Discord {a.get('kind', 'user')} {a['target']}"),
    ]
    for t in tools:
        box.add(t)

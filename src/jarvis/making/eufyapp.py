"""Printing through the user's own eufyMake Studio app (signed in to their account there):
JARVIS opens the G-code he sliced in the app's G-code viewer and presses its green Print
button himself. The Print button is drawn inside the app's 3D view, so Windows UI Automation
can't see it: he finds it on a screenshot by its colour and shape, and checks what the app
shows afterwards instead of assuming it worked. JARVIS never reads the app's sign-in."""
from __future__ import annotations

import asyncio
import ctypes
import subprocess  # noqa: S404 (fixed executable path, no shell)
import sys
import time
from pathlib import Path
from typing import Any

from jarvis.making import slicer

VIEWER = "G-code Viewer"           # the app's window title while it shows a G-code file
APP = "eufyMake Studio 3D"         # its dialogs are titled just this
BLOCK = (24, 12)                   # a solid green patch this big (w, h) is part of a button


class AppError(RuntimeError):
    pass


def gui_exe() -> Path | None:
    eng = slicer.find_engine()
    if eng is None or not eng.exe.name.lower().startswith("eufymake"):
        return None
    gui = eng.exe.with_name("eufymake studio.exe")
    return gui if gui.is_file() else None


def windows() -> list[tuple[int, str]]:
    """Visible top-level windows (handle, title)."""
    if sys.platform != "win32":
        return []
    u = ctypes.windll.user32  # type: ignore[attr-defined]
    found: list[tuple[int, str]] = []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)  # type: ignore[attr-defined,unused-ignore]

    def each(hwnd: int, _: Any) -> bool:
        if u.IsWindowVisible(hwnd):
            n = u.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(hwnd, buf, n + 1)
                found.append((int(hwnd or 0), buf.value))
        return True

    u.EnumWindows(proto(each), 0)
    return found


def rect(hwnd: int) -> tuple[int, int, int, int]:
    r = (ctypes.c_long * 4)()
    ctypes.windll.user32.GetWindowRect(hwnd, r)  # type: ignore[attr-defined]
    return r[0], r[1], r[2], r[3]


def find_button(w: int, h: int, bgra: bytes,
                box: tuple[int, int, int, int]) -> tuple[int, int] | None:
    """Center of the biggest solid green button in the lower right of `box` (screen pixels),
    or None. Thin green lines (the layer sliders) don't count: only solid patches."""
    import numpy as np

    img = np.frombuffer(bgra, dtype=np.uint8).reshape(h, w, 4)
    x0, y0, x1, y1 = box
    x0, y0 = max(0, x0 + (x1 - x0) // 2), max(0, y0 + (y1 - y0) // 2)   # lower-right quarter
    x1, y1 = min(w, x1), min(h, y1)
    if x1 - x0 < BLOCK[0] or y1 - y0 < BLOCK[1]:
        return None
    part = img[y0:y1, x0:x1].astype(np.int16)
    b, g, r = part[..., 0], part[..., 1], part[..., 2]
    green = (g > 150) & (g - r > 40) & (g - b > 40)
    s = np.pad(green.astype(np.int32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    bw, bh = BLOCK
    full = (s[bh:, bw:] - s[:-bh, bw:] - s[bh:, :-bw] + s[:-bh, :-bw]) == bw * bh
    ys, xs = np.nonzero(full)
    if len(xs) == 0:
        return None
    # the patches of the biggest button: those near the median spot
    cx, cy = int(np.median(xs)), int(np.median(ys))
    keep = (abs(xs - cx) < 200) & (abs(ys - cy) < 60)
    xs, ys = xs[keep], ys[keep]
    return (x0 + int(xs.min() + xs.max() + bw) // 2, y0 + int(ys.min() + ys.max() + bh) // 2)


def _open(gui: Path, gcode: Path) -> None:
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS  # type: ignore[attr-defined]
    subprocess.Popen([str(gui), str(gcode)], creationflags=flags, close_fds=True)  # noqa: S603


async def print_gcode(desk: Any, gcode: Path, press: bool = True,
                      wait_s: float = 40.0) -> str:
    """Opens `gcode` in eufyMake Studio and (press) clicks its Print button. Plain-words result."""
    gui = gui_exe()
    if gui is None:
        raise AppError("eufyMake Studio 3D isn't installed on this PC")
    if gcode.suffix.lower() != ".gcode" or not gcode.is_file():
        raise AppError("that isn't a G-code file JARVIS made")
    await asyncio.to_thread(_open, gui, gcode)
    end = time.monotonic() + wait_s
    viewer = 0
    while time.monotonic() < end:
        await asyncio.sleep(1.0)
        wins = windows()
        if any(t == APP for _, t in wins):   # "save the changes to your project?"
            raise AppError("eufyMake is asking whether to save the project you have open. "
                           "Answer it there (JARVIS won't throw your work away), then ask "
                           "him to print again")
        viewer = next((hw for hw, t in wins if VIEWER in t and APP in t), 0)
        if viewer:
            break
    if not viewer:
        raise AppError("eufyMake didn't open the G-code viewer in time")
    await asyncio.sleep(2.5)                  # let it draw the 3D view and the Print button
    await asyncio.to_thread(desk.focus, VIEWER)
    await asyncio.sleep(1.0)
    w, h, shot = await asyncio.to_thread(desk.screenshot)
    spot = find_button(w, h, shot, rect(viewer))
    if spot is None:
        raise AppError("the model is open in eufyMake, but JARVIS couldn't find its Print "
                       "button. Press Print there yourself")
    if not press:
        return f"Opened in eufyMake; its Print button is at {spot}."
    before = {t for _, t in windows()}
    await asyncio.to_thread(desk.click, spot[0], spot[1], "left", False)
    await asyncio.sleep(4.0)
    after = [t for _, t in windows() if t not in before and APP in t]
    if after:
        return (f"Pressed Print in eufyMake; it opened '{after[0]}'. Finish there if it "
                "asks anything (JARVIS doesn't confirm prints for you).")
    still = any(VIEWER in t for _, t in windows())
    return ("Pressed Print in eufyMake (opened the model there and clicked its Print button). "
            + ("The viewer is still showing; check eufyMake's Device tab that the M5 started."
               if still else "eufyMake left the viewer; check its Device tab that the M5 "
               "started."))

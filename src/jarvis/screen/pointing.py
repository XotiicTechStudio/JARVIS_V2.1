"""Pointing on the real screen (after Roamies' pointing.mjs, AGPL-3.0, see THIRD_PARTY_NOTICES.md).

How JARVIS finds what to point at, best first:
1. Windows UI Automation: the window in front lists its real controls (name, kind and rectangle in
   physical screen pixels). A name match there is exact, so nothing is guessed.
2. The vision model: it marks a box on a screenshot on a 0-1000 grid; the box is mapped to screen
   pixels and snapped to the real control it overlaps most, when there is one.

A mark is published as a ScreenMarked event; the Windows app draws it on a click-through overlay.
While a mark is up the control is looked up again every second and the mark follows it when the
window moves. A guide marks one step at a time and moves on when the user clicks inside the mark.
Nothing here clicks or types: it only reads the screen and draws.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jarvis.core.events import ScreenCleared, ScreenMarked

Rect = tuple[int, int, int, int]          # x, y, w, h in physical screen pixels
Publish = Callable[[Any], Awaitable[None]]
SCRIPT = Path(__file__).with_name("uia.ps1")

# kinds a user clicks or reads; a name match on one of these beats a match on a big pane
ACTIVE = {"Button", "MenuItem", "Hyperlink", "TabItem", "CheckBox", "RadioButton", "ComboBox",
          "Edit", "ListItem", "TreeItem", "SplitButton", "MenuBarItem", "Text", "Image"}
STOP = {"the", "a", "an", "button", "icon", "menu", "tab", "link", "field", "box", "on", "in",
        "of", "to", "my", "that", "this", "where", "is", "it", "thing"}


@dataclass(frozen=True)
class Control:
    name: str
    kind: str
    aid: str
    rect: Rect


def parse_controls(raw: str) -> tuple[str, list[Control]]:
    """The UI Automation script's JSON -> (window title, controls). Bad entries are skipped."""
    d = json.loads(raw or "{}")
    items = d.get("controls") or []
    if isinstance(items, dict):            # PowerShell gives one item without the list
        items = [items]
    out: list[Control] = []
    for c in items:
        r = c.get("r")
        if not (isinstance(r, list) and len(r) == 4):
            continue
        try:
            rect = (int(r[0]), int(r[1]), int(r[2]), int(r[3]))
        except (TypeError, ValueError):
            continue
        if rect[2] > 1 and rect[3] > 1:
            out.append(Control(str(c.get("n") or ""), str(c.get("t") or ""),
                               str(c.get("a") or ""), rect))
    return str(d.get("title") or ""), out


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


def find(controls: list[Control], what: str) -> Control | None:
    """The control whose name best matches `what` (all its words, else most of them). Clickable
    kinds and smaller rectangles win ties, so "Save" is the button, not the whole toolbar."""
    want = _words(what)
    if not want:
        return None
    best: Control | None = None
    best_score = 0.0
    for c in controls:
        name = c.name.strip().lower()
        if not name:
            continue
        have = set(_words(name))
        hits = sum(1 for w in want if w in have or any(h.startswith(w) for h in have))
        if not hits:
            continue
        score = hits / len(want)
        if name == what.strip().lower():
            score += 1.0
        score -= 0.15 * max(0, len(have) - len(want)) / max(1, len(have))   # extra words
        score += 0.2 if c.kind in ACTIVE else 0.0
        score -= min(0.3, (c.rect[2] * c.rect[3]) / 4_000_000)                # huge panes
        if score > best_score:
            best, best_score = c, score
    return best if best is not None and best_score >= 0.6 else None


# --- vision fallback: image grid -> screen pixels ------------------------------------------------
def grid_to_screen(box: list[float], screen: tuple[int, int]) -> Rect | None:
    """A box the vision model gave on a 0-1000 grid over the whole screenshot -> screen pixels."""
    if len(box) != 4:
        return None
    x, y, w, h = (float(v) for v in box)
    if not (0 <= x <= 1000 and 0 <= y <= 1000 and 0 < w <= 1000 and 0 < h <= 1000):
        return None
    sx, sy = screen[0] / 1000, screen[1] / 1000
    return round(x * sx), round(y * sy), max(4, round(w * sx)), max(4, round(h * sy))


def snap(rect: Rect, controls: list[Control]) -> Rect:
    """The real control a guessed box was meant for: the one it overlaps most, if they overlap
    well and are about the same size (Roamies' snapRect). Else the box as given."""
    x, y, w, h = rect
    area = w * h
    best, fit_best = rect, 0.35
    for c in controls:
        bx, by, bw, bh = c.rect
        ratio = (bw * bh) / area if area else 0
        if ratio < 0.4 or ratio > 2.5:
            continue
        ix = max(0, min(x + w, bx + bw) - max(x, bx))
        iy = max(0, min(y + h, by + bh) - max(y, by))
        fit = (ix * iy) / (area + bw * bh - ix * iy)
        if fit > fit_best:
            best, fit_best = c.rect, fit
    return best


def parse_box(text: str) -> list[float] | None:
    """The vision model's reply -> [x, y, w, h], from JSON or four numbers in a row."""
    m = re.search(r"\{.*?\}", text, re.S)
    if m:
        try:
            d = json.loads(m.group(0))
            return [float(d[k]) for k in ("x", "y", "w", "h")]
        except (ValueError, KeyError, TypeError):
            pass
    nums = re.findall(r"-?\d+(?:\.\d+)?", text)
    return [float(n) for n in nums[:4]] if len(nums) >= 4 else None


# --- the screen side (Windows) -------------------------------------------------------------------
async def read_window(timeout: float = 8.0) -> tuple[str, list[Control]]:
    """The controls of the window in front, through UI Automation (read-only)."""
    if sys.platform != "win32":
        raise RuntimeError("reading window controls needs Windows")
    proc = await asyncio.create_subprocess_exec(
        "powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-File", str(SCRIPT), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        creationflags=0x08000000)   # no console window
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except TimeoutError:
        proc.kill()
        raise RuntimeError("the window took too long to answer") from None
    return parse_controls(out.decode("utf-8", "replace"))


def cursor_and_button() -> tuple[int, int, bool]:
    """Where the mouse is (physical pixels) and whether the left button is down."""
    import ctypes

    u = ctypes.windll.user32  # type: ignore[attr-defined]
    pt = (ctypes.c_long * 2)()
    u.GetCursorPos(pt)
    return int(pt[0]), int(pt[1]), bool(u.GetAsyncKeyState(0x01) & 0x8000)


Reader = Callable[[], Awaitable[tuple[str, list[Control]]]]
Locate = Callable[[str], Awaitable[Rect | None]]


class Pointer:
    """Puts marks on the screen and keeps them on their control while they're up."""

    def __init__(self, publish: Publish, reader: Reader = read_window,
                 mouse: Callable[[], tuple[int, int, bool]] = cursor_and_button,
                 track_every: float = 1.0) -> None:
        self.publish, self.reader, self.mouse = publish, reader, mouse
        self.track_every = track_every
        self.tracking: dict[str, asyncio.Task[None]] = {}

    async def locate(self, what: str, vision: Locate | None = None) -> tuple[Rect, str] | None:
        """(rect, how it was found) or None."""
        controls: list[Control] = []
        try:
            _, controls = await self.reader()
        except (RuntimeError, OSError, ValueError):
            controls = []
        c = find(controls, what)
        if c is not None:
            return c.rect, f"the {c.kind.lower() or 'control'} '{c.name}'"
        if vision is not None:
            guess = await vision(what)
            if guess is not None:
                return snap(guess, controls), "what the screen looks like (vision model)"
        return None

    async def mark(self, rect: Rect, label: str, shape: str = "ring", secs: int = 12,
                   follow: str = "", step: int = 0, steps: int = 0) -> str:
        mid = uuid.uuid4().hex[:10]
        await self._send(mid, rect, label, shape, secs, step, steps)
        if follow:
            self.tracking[mid] = asyncio.ensure_future(
                self._follow(mid, rect, follow, label, shape, secs, step, steps))
        return mid

    async def _send(self, mid: str, rect: Rect, label: str, shape: str, secs: int, step: int,
                    steps: int) -> None:
        await self.publish(ScreenMarked(id=mid, x=rect[0], y=rect[1], w=rect[2], h=rect[3],
                                        label=label, shape=shape, secs=secs, step=step,
                                        steps=steps))

    async def _follow(self, mid: str, rect: Rect, what: str, label: str, shape: str, secs: int,
                      step: int, steps: int) -> None:
        """The control is looked up again every second; when it moved, the mark moves with it."""
        left = float(secs)
        try:
            while left > 0:
                await asyncio.sleep(self.track_every)
                left -= self.track_every
                try:
                    _, controls = await self.reader()
                except (RuntimeError, OSError, ValueError):
                    continue
                c = find(controls, what)
                if c is not None and any(abs(a - b) > 2 for a, b in zip(c.rect, rect,
                                                                         strict=True)):
                    rect = c.rect
                    await self._send(mid, rect, label, shape, max(1, round(left)), step, steps)
        except asyncio.CancelledError:
            pass
        finally:
            self.tracking.pop(mid, None)

    async def clear(self, mid: str = "") -> None:
        for k, t in list(self.tracking.items()):
            if not mid or k == mid:
                t.cancel()
                self.tracking.pop(k, None)
        await self.publish(ScreenCleared(id=mid))

    async def wait_click(self, rect: Rect, timeout: float, every: float = 0.05) -> bool:
        """True once the user clicks inside rect (a little margin), False after timeout."""
        x, y, w, h = rect
        pad = 6
        waited, was_down = 0.0, True      # a button already held doesn't count
        while waited < timeout:
            mx, my, down = self.mouse()
            inside = x - pad <= mx <= x + w + pad and y - pad <= my <= y + h + pad
            if down and not was_down and inside:
                return True
            was_down = down
            await asyncio.sleep(every)
            waited += every
        return False

    async def guide(self, steps: list[dict[str, str]], vision: Locate | None = None,
                    per_step: float = 60.0) -> list[str]:
        """One step at a time: ring it, wait for the click inside it, then the next. A step
        that can't be found or isn't clicked in time ends the guide and says so."""
        done: list[str] = []
        n = len(steps)
        for i, s in enumerate(steps, 1):
            what = s.get("target", "").strip()
            found = await self.locate(what, vision)
            if found is None:
                done.append(f"step {i} ({what}): couldn't find it on screen, stopped there")
                break
            rect, how = found
            mid = await self.mark(rect, s.get("label") or what, "ring", int(per_step) + 2,
                                  follow=what, step=i, steps=n)
            clicked = await self.wait_click(rect, per_step)
            await self.clear(mid)
            if not clicked:
                done.append(f"step {i} ({what}): shown ({how}) but not clicked in "
                            f"{int(per_step)} s, stopped there")
                break
            done.append(f"step {i} ({what}): clicked")
        return done

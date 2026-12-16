"""Using the PC for the user: look -> decide -> act -> check, one step at a time, until done.

Behind the same switch as the other PC-control tools (Settings > PC control, off by default).

- Look: the window in front and its controls (Windows UI Automation, read-only), plus the
  vision model when JARVIS asks to look.
- Decide: the main brain picks ONE next step as JSON from a fixed list of actions. Nothing it
  writes is run as code.
- Act: click a control by its number (a ring shows on it first), type, press keys, scroll,
  open or focus an app.
- Check: the next look shows whether it worked; the history goes back to the brain.

Safety (in code): at most MAX_STEPS steps; Esc or the mouse in the top-left corner stops it;
a step that sends, deletes, buys, installs, signs in or out, posts or confirms waits for the
user's OK in Approvals; no password fields are typed into.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from jarvis.core.permissions import Risk
from jarvis.screen.pointing import Control, Rect
from jarvis.tools.base import JARVIS, Param, Tool, ToolBox

PREFIX = "pc_do"
TOPIC = re.compile(r"\b(open|click|type|go to|use (my|the) (pc|computer)|on my (pc|computer)|"
                   r"in (the )?app|window|for me|settings|install|download|save|fill|"
                   r"browser|notepad|explorer|steam|spotify|discord|chrome|edge)\b", re.I)
MAX_STEPS = 25
DEFAULT_STEPS = 12
MAX_CONTROLS = 90
STEP_TOOL = "pc_do_step"      # the approval for a risky step (not offered to the model)
ACTIONS = ("click", "double_click", "right_click", "type", "keys", "scroll", "open_app",
           "focus", "look", "wait", "done", "fail")
KINDS = {"Button", "Edit", "MenuItem", "ListItem", "TabItem", "CheckBox", "Hyperlink",
         "ComboBox", "TreeItem", "RadioButton", "Document", "SplitButton", "MenuBar",
         "DataItem", "Slider", "Spinner"}
RISKY = re.compile(
    r"\b(send|delete|remove|erase|format|buy|purchase|pay|checkout|check out|place order|"
    r"order now|subscribe|submit|post|publish|tweet|upload|share|install|uninstall|update now|"
    r"sign (in|out)|log ?(in|out)|password|transfer|confirm|accept|agree|allow|empty|"
    r"shut ?down|restart|reset|discard|overwrite|replace all)\b", re.I)
RISKY_KEYS = re.compile(r"(^|\+)(delete|del)$|shift\+delete|alt\+f4|ctrl\+enter", re.I)

Think = Callable[[str, str], Awaitable[str]]
Describe = Callable[[bytes, str], Awaitable[str]]
Reader = Callable[[], Awaitable[tuple[str, list[Control]]]]
Approve = Callable[[str, dict[str, Any]], Awaitable[bool]]
Mark = Callable[[Rect, str], Awaitable[None]]

SYSTEM = (
    "You are JARVIS using the user's Windows PC for them, one step at a time. Each turn you "
    "get the goal, the window in front with its numbered controls, and what you did so far "
    "with the results. Answer with ONLY one JSON object for the next step:\n"
    '{"action": "click", "target": 12, "why": "..."}  (also double_click, right_click)\n'
    '{"action": "type", "text": "...", "target": 5}  (target optional: clicked first)\n'
    '{"action": "keys", "keys": "ctrl+s"}\n'
    '{"action": "scroll", "amount": -5}\n'
    '{"action": "open_app", "name": "Notepad"}\n'
    '{"action": "focus", "title": "part of a window title"}\n'
    '{"action": "look", "question": "what to check on the screen"}\n'
    '{"action": "wait", "seconds": 2}\n'
    '{"action": "done", "summary": "what was achieved"}\n'
    '{"action": "fail", "summary": "why it can\'t be done"}\n'
    "Rules: one step per answer, never the same step twice in a row. If the app you need is "
    "already the window in front, don't open it again: use it. To write text in an app, use "
    "type with the target of its text box (Edit or Document). Only use control numbers from "
    "the list. Prefer keyboard "
    "shortcuts when sure. After each step, check the new window state before going on; if a "
    "step didn't work, try another way, and after 3 failed tries answer fail. Never type "
    "passwords, card numbers or codes. Say done only when the new state shows the goal is met."
)


def listing(title: str, controls: list[Control]) -> tuple[str, dict[int, Control]]:
    """The controls the brain can pick from, numbered."""
    pick: dict[int, Control] = {}
    lines = [f"Window in front: {title or '(no title)'}"]
    for c in controls:
        if c.kind not in KINDS or not (c.name.strip() or c.kind in ("Edit", "Document")):
            continue
        n = len(pick) + 1
        pick[n] = c
        lines.append(f"{n}. {c.kind} '{c.name.strip()[:60]}'")
        if n >= MAX_CONTROLS:
            break
    if not pick:
        lines.append("(no controls could be read: use keys, open_app, focus or look)")
    return "\n".join(lines), pick


def parse_step(reply: str) -> dict[str, Any]:
    """The first JSON object in the brain's answer, checked. ValueError if it's no step."""
    m = re.search(r"\{.*\}", reply or "", re.S)
    if not m:
        raise ValueError("no JSON step in the answer")
    try:
        step = json.loads(m.group(0))
    except ValueError:
        step = json.loads(re.search(r"\{[^{}]*\}", m.group(0)).group(0))  # type: ignore[union-attr]
    if not isinstance(step, dict) or str(step.get("action", "")).lower() not in ACTIONS:
        raise ValueError(f"unknown action {step.get('action') if isinstance(step, dict) else ''!r}")
    step["action"] = str(step["action"]).lower()
    return step


def is_risky(step: dict[str, Any], target: Control | None) -> bool:
    words = " ".join(str(step.get(k) or "") for k in ("text", "name", "title"))
    if target is not None:
        words += " " + target.name
    if RISKY.search(words):
        return True
    return step["action"] == "keys" and bool(RISKY_KEYS.search(str(step.get("keys") or "")))


def secret_field(target: Control | None) -> bool:
    return target is not None and bool(re.search(r"pass(word|code)|pin\b|cvv|card number",
                                                 target.name, re.I))


def centre(r: Rect) -> tuple[int, int]:
    return r[0] + r[2] // 2, r[1] + r[3] // 2


@dataclass
class Autopilot:
    desk: Any
    think: Think
    reader: Reader
    approve: Approve
    mark: Mark | None = None
    describe: Describe | None = None
    stop_pressed: Callable[[], bool] = lambda: False
    apps: Callable[[str], Awaitable[str]] | None = None
    pause: float = 0.8
    history: list[str] = field(default_factory=list)

    async def run(self, goal: str, max_steps: int = DEFAULT_STEPS) -> str:
        self.history = []
        quick = simple_job(goal)
        if quick is not None:            # "open notepad and type hello": no AI needed
            done = await self.quick(*quick)
            if done:
                return self.report(goal, done)
        fails = 0
        last, same = "", 0
        for n in range(1, max(1, min(MAX_STEPS, max_steps)) + 1):
            if self.stop_pressed():
                return self.report(goal, "Stopped: you pressed Esc.")
            try:
                title, controls = await self.reader()
            except (RuntimeError, OSError, ValueError) as e:
                title, controls = f"(couldn't read the window: {e})", []
            text, pick = listing(title, controls)
            done = "\n".join(self.history[-12:]) or "(nothing yet)"
            try:
                step = parse_step(await self.think(
                    SYSTEM, f"Goal: {goal}\n\nSteps so far:\n{done}\n\n{text}\n\nNext step?"))
            except ValueError as e:
                fails += 1
                self.history.append(f"{n}. (answer wasn't a step: {e})")
                if fails >= 3:
                    return self.report(goal, "Stopped: the brain didn't give usable steps.")
                continue
            act = step["action"]
            key = json.dumps({k: v for k, v in step.items() if k != "why"}, sort_keys=True,
                             default=str)
            same = same + 1 if key == last and act not in ("wait", "look", "scroll") else 0
            last = key
            if same >= 2:
                return self.report(goal, "Stopped: stuck repeating the same step.")
            if same == 1:     # the small brain loves repeating itself: it isn't run twice
                self.history.append(
                    f"{n}. NOT DONE: {self.say(step, pick)} was the step just before. The "
                    f"window in front is now '{title}'. Do the NEXT part of the goal.")
                continue
            if act == "open_app" and _already_open(str(step.get("name") or ""), title):
                self.history.append(
                    f"{n}. NOT DONE: {step.get('name')} is already open and in front. Do the "
                    "next part of the goal (type, click or keys).")
                same = 1
                continue
            if act in ("done", "fail"):
                word = "Done" if act == "done" else "Couldn't finish"
                return self.report(goal, f"{word}: {str(step.get('summary') or '').strip()}")
            if self.stop_pressed():
                return self.report(goal, "Stopped: you pressed Esc.")
            try:
                result = await self.act(step, pick)
            except Stopped as e:
                return self.report(goal, f"Stopped: {e}.")
            except (ValueError, KeyError, TypeError) as e:
                result = f"not done: {e}"
            self.history.append(f"{n}. {self.say(step, pick)} -> {result}")
            await asyncio.sleep(self.pause)    # let the window react before looking again
        return self.report(goal, f"Stopped after {max_steps} steps without finishing.")

    async def quick(self, app: str, text: str) -> str | None:
        """Opens the app, waits until its window is in front, types. None = use the loop."""
        from jarvis.tools.desk_unix import Aborted

        if self.apps is None:
            return None
        try:
            got = await self.apps(app)
            self.history.append(f"1. open_app {app} -> {got}")
            if got.lower().startswith(("not done", "no installed")):
                return None
            front = None
            for _ in range(16):                  # up to 8 s for the window to appear
                await asyncio.sleep(0.5)
                if self.stop_pressed():
                    return "Stopped: you pressed Esc."
                front = await asyncio.to_thread(self.desk.focus, app)
                if front:
                    break
            if not front:
                self.history.append(f"2. waited for the {app} window -> it didn't appear")
                return None
            await asyncio.sleep(0.6)             # let it take the keyboard
            await asyncio.to_thread(self.desk.type_text, text)
            self.history.append(f"2. type {len(text)} chars in '{front}' -> typed")
            return f"Done: opened {app} and typed it."
        except Aborted as e:
            return f"Stopped: {e}."

    def say(self, step: dict[str, Any], pick: dict[int, Control]) -> str:
        act = step["action"]
        tgt = pick.get(_int(step.get("target")))
        on = f" '{tgt.name[:40]}'" if tgt else ""
        if act == "type":
            return f"type {len(str(step.get('text') or ''))} chars{on}"
        extra = {"keys": step.get("keys"), "scroll": step.get("amount"),
                 "open_app": step.get("name"), "focus": step.get("title"),
                 "look": step.get("question"), "wait": step.get("seconds")}.get(act)
        return f"{act}{on}" + (f" {str(extra)[:60]}" if extra is not None else "")

    async def act(self, step: dict[str, Any], pick: dict[int, Control]) -> str:
        from jarvis.tools.control import parse_keys
        from jarvis.tools.desk_unix import Aborted

        act = step["action"]
        tgt = pick.get(_int(step.get("target")))
        if act in ("click", "double_click", "right_click") and tgt is None:
            return "not done: pick a control number from the list"
        if act == "type" and secret_field(tgt):
            return "not done: JARVIS never types into password or card fields (the user does)"
        if is_risky(step, tgt):
            ok = await self.approve(f"PC: {self.say(step, pick)}", {"step": step})
            if not ok:
                raise Stopped("you didn't approve the step " + self.say(step, pick))
        try:
            if act in ("click", "double_click", "right_click") and tgt is not None:
                if self.mark is not None:
                    await self.mark(tgt.rect, tgt.name[:40] or tgt.kind)
                    await asyncio.sleep(0.6)
                x, y = centre(tgt.rect)
                btn = "right" if act == "right_click" else "left"
                await asyncio.to_thread(self.desk.click, x, y, btn, act == "double_click")
                return "clicked"
            if act == "type":
                text = str(step.get("text") or "")[:2000]
                if not text:
                    return "not done: no text"
                if tgt is not None:
                    cx, cy = centre(tgt.rect)
                    await asyncio.to_thread(self.desk.click, cx, cy, "left", False)
                    await asyncio.sleep(0.3)
                await asyncio.to_thread(self.desk.type_text, text)
                return "typed"
            if act == "keys":
                await asyncio.to_thread(self.desk.keys, parse_keys(str(step.get("keys") or "")))
                return "pressed"
            if act == "scroll":
                amount = max(-20, min(20, _int(step.get("amount")) or -3))
                await asyncio.to_thread(self.desk.scroll, amount)
                return "scrolled"
            if act == "open_app":
                if self.apps is None:
                    return "not done: can't open apps here"
                return await self.apps(str(step.get("name") or "")[:80])
            if act == "focus":
                got = await asyncio.to_thread(self.desk.focus, str(step.get("title") or "")[:80])
                return f"'{got}' is in front" if got else "no window with that title"
            if act == "look":
                return await self.look(str(step.get("question") or "")[:300])
            if act == "wait":
                await asyncio.sleep(max(0.5, min(5.0, float(step.get("seconds") or 1))))
                return "waited"
        except Aborted as e:
            raise Stopped(str(e)) from None
        return "not done: unknown action"

    async def look(self, question: str) -> str:
        if self.describe is None:
            return "not done: no vision model"
        from jarvis.tools.control import png_bytes, shrink

        w, h, raw = await asyncio.to_thread(self.desk.screenshot)
        sw, sh, small = await asyncio.to_thread(shrink, w, h, raw)
        png = await asyncio.to_thread(png_bytes, sw, sh, small)
        seen = await self.describe(png, question or "Describe the screen briefly.")
        return "sees: " + " ".join(seen.split())[:400]

    def report(self, goal: str, end: str) -> str:
        steps = "\n".join(self.history[-25:]) or "(no steps)"
        return f"PC task: {goal}\n{end}\nSteps:\n{steps}"


class Stopped(Exception):
    pass


_SIMPLE = re.compile(
    r"^\s*(?:hey\s+)?(?:jarvis[,\s]+)?(?:please\s+|can you\s+|could you\s+)?"
    r"(?:open|launch|start)\s+(?:up\s+)?(?:the\s+)?(?P<app>[\w .+-]{2,30}?)(?:\s+app)?"
    r"\s*(?:,|and|then|and then)?\s+(?:type|write)(?:\s+(?:in|out))?\s*:?\s+"
    r"(?P<text>.+?)\s*[.!]?\s*$", re.I | re.S)


def simple_job(goal: str) -> tuple[str, str] | None:
    """(app, text) for "open notepad and type hello" style jobs, else None."""
    m = _SIMPLE.match(goal)
    if not m:
        return None
    text = m.group("text").strip().strip("\"'“”")
    return (m.group("app").strip(), text) if text else None


def _already_open(name: str, title: str) -> bool:
    words = [w for w in re.findall(r"[a-z0-9]+", name.lower()) if len(w) > 2]
    return bool(words) and all(w in title.lower() for w in words)


def _int(v: Any) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def esc_down() -> bool:
    """Whether Esc is held or was pressed since the last check (Windows)."""
    if sys.platform != "win32":
        return False
    import ctypes

    return bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8001)  # type: ignore[attr-defined]


def install(box: ToolBox, enabled: Callable[[], Awaitable[bool]], desk: Any, think: Think,
            reader: Reader, mark: Mark | None = None, describe: Describe | None = None,
            approval_timeout: float = 120.0) -> None:
    step_tool = Tool(STEP_TOOL, "A risky step while using the PC (approval only).", Risk.ASK,
                     _never, {})
    if box.permissions.tool(STEP_TOOL) is None:      # not in box.tools: never offered to the AI
        box.permissions.register_tool(step_tool.spec)

    async def approve(summary: str, details: dict[str, Any]) -> bool:
        d = await box.permissions.authorize(JARVIS, STEP_TOOL, summary[:300], details,
                                            timeout=approval_timeout)
        return d.allowed

    async def apps(name: str) -> str:
        t = box.tools.get("open_any_app")
        return await t.run({"name": name}) if t else "not done: no app opener"

    async def run(a: dict[str, Any]) -> str:
        if not await enabled():
            return ("Not done: full PC control is off. The user can turn it on in "
                    "Settings > PC control.")
        esc_down()   # clear an old Esc press
        pilot = Autopilot(desk, think, reader, approve, mark, describe, esc_down, apps)
        return await pilot.run(str(a["goal"]), int(a.get("max_steps") or DEFAULT_STEPS))

    box.add(Tool(
        "pc_do", "Use the PC for the user to reach a goal with several steps (open apps, "
        "click, type, menus): JARVIS looks at the window, does one step, checks, and repeats. "
        "Esc stops it. Risky steps (send, delete, buy, install, sign in) wait for approval.",
        Risk.MONITOR, run,
        {"goal": Param("string", "What to get done, in plain words", max_len=500),
         "max_steps": Param("integer", f"Most steps (default {DEFAULT_STEPS})", minimum=1,
                            maximum=MAX_STEPS)},
        ("goal",), summary=lambda a: f"Use the PC: {str(a.get('goal'))[:80]}"))


async def _never(a: dict[str, Any]) -> str:
    return "This step is only approved, never run on its own."

"""PC tools: open apps (fixed list only), websites, web search, volume, media keys, timers,
time, system readings, lock, and sleep/restart/shutdown (those need the user's approval)."""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote_plus, urlparse

from jarvis.core.permissions import Risk, Tag
from jarvis.system import desktop
from jarvis.system.monitor import SystemMonitor
from jarvis.tools.base import Param, Tool, ToolBox

log = logging.getLogger(__name__)

VK = desktop.VK


_PC = r"(?:the |my |this |your )?(?:pc|computer|laptop|mac|machine|system|it|everything)"
POWER_ASKS = {  # the user's own words must name the action (enforced in core/chat.py)
    "shutdown": re.compile(r"\bshut\s*down\b|\bpower\s*(?:off|down)\b|"
                           rf"\b(?:turn|power|switch|shut)\s+(?:off|down)\s+{_PC}\b|"
                           rf"\b(?:turn|power|switch|shut)\s+{_PC}\s+(?:off|down)\b", re.I),
    "restart": re.compile(r"\b(?:restart|reboot)\b", re.I),
    "sleep": re.compile(r"\b(?:hibernate|suspend|sleep mode)\b|"
                        rf"\b(?:put|send)\s+{_PC}\s+to\s+sleep\b|\bsleep\s+{_PC}\b", re.I),
}


def asked_for_power(text: str, action: str) -> bool:
    """True only when the user's message itself asks for this power action. Stops the model
    turning "kill yourself", "shut up" or a joke into a shutdown request."""
    rx = POWER_ASKS.get(action)
    return bool(rx and rx.search(text or ""))


class System:
    """The only place that touches the OS (swapped for a fake in tests). Windows uses the
    Windows API; macOS and Linux go through jarvis.system.desktop."""

    windows = desktop.IS_WIN

    def start(self, target: str) -> None:
        desktop.start_app(target)  # an allow-listed app, or a checked http(s) address

    def run(self, args: list[str]) -> None:
        desktop.run(args)  # fixed argument lists only

    def key(self, vk: int, times: int = 1) -> None:
        desktop._vk(vk, times)  # noqa: SLF001

    def lock(self) -> None:
        desktop.lock_screen()

    def sleep(self) -> None:
        desktop.sleep_pc()

    def volume(self, action: str, steps: int) -> None:
        if self.windows:
            if action == "mute":
                self.key(VK["volume_mute"])
            else:
                self.key(VK["volume_" + action], steps)
        else:
            desktop.volume(action, steps)

    def media(self, action: str) -> None:
        if self.windows:
            self.key(VK[action])
        else:
            desktop.media(action)

    def power(self, action: str) -> str:
        if self.windows:
            self.run(["shutdown", {"shutdown": "/s", "restart": "/r"}[action], "/t", "60"])
            return "in 60 seconds"
        return desktop.power(action)

    def cancel_power(self) -> None:
        if self.windows:
            self.run(["shutdown", "/a"])
        else:
            desktop.cancel_power()


Windows = System  # the old name (tests and older code)

# name -> how to start it, for this system. Only these can be opened (no arbitrary programs).
APPS: dict[str, Callable[[], str | None]] = desktop.installed_apps()
ALIASES = {"google chrome": "chrome", "browser": "chrome", "microsoft edge": "edge",
           "calc": "calculator", "explorer": "file explorer", "files": "file explorer",
           "vscode": "vs code", "visual studio code": "vs code", "code": "vs code",
           "roblox": "roblox studio", "studio": "roblox studio", "obs studio": "obs",
           "github": "github desktop", "taskmgr": "task manager"}


def app_key(name: str) -> str | None:
    n = " ".join(name.lower().replace(".exe", "").split())
    n = ALIASES.get(n, n)
    return n if n in APPS else None


_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)
_HOST = re.compile(r"^(localhost|[a-z0-9-]+(\.[a-z0-9-]+)+)(:\d{1,5})?$", re.I)


def safe_url(url: str) -> str:
    """Only real web addresses: http(s) with a proper host name. Other schemes (file:,
    javascript:, ms-settings: ...) are refused, not "fixed"."""
    u = url.strip()
    if _SCHEME.match(u) and not u.lower().startswith(("http://", "https://")):
        if not re.match(r"^[a-z0-9.-]+:\d+(/|$)", u, re.I):  # "localhost:8080" is fine
            raise ValueError("only http and https web addresses can be opened")
    if "://" not in u:
        u = "https://" + u
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not _HOST.match(p.netloc) or " " in u:
        raise ValueError("only http and https web addresses can be opened")
    return u


class Timers:
    def __init__(self, done: Callable[[str], Awaitable[None]]) -> None:
        self.done = done
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self, seconds: float, label: str) -> None:
        async def wait() -> None:
            await asyncio.sleep(seconds)
            await self.done(label)

        t = asyncio.create_task(wait())
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    def cancel_all(self) -> None:
        for t in list(self._tasks):
            t.cancel()


async def _do(fn: Callable[..., Any], *args: Any) -> str | None:
    """Runs one OS action in a thread; a missing system tool becomes a plain "Not done"."""
    try:
        await asyncio.to_thread(fn, *args)
    except desktop.NotSupported as exc:
        return f"Not done: {exc}."
    except OSError as exc:
        return f"Not done: {exc}."
    return None


def install(box: ToolBox, monitor: SystemMonitor | None, timers: Timers,
            os_: System | None = None) -> None:
    w = os_ or System()

    async def open_app(a: dict[str, Any]) -> str:
        key = app_key(a["name"])
        if key is None:
            return f"Not done: I can only open these apps: {', '.join(APPS)}."
        target = APPS[key]()
        if not target:
            return f"Not done: {key} doesn't seem to be installed on this PC."
        return await _do(w.start, target) or f"Opened {key}."

    async def open_website(a: dict[str, Any]) -> str:
        url = safe_url(a["url"])
        return await _do(w.start, url) or f"Opened {url} in the default browser."

    async def web_search(a: dict[str, Any]) -> str:
        url = "https://www.google.com/search?q=" + quote_plus(a["query"])
        return (await _do(w.start, url)
                or f"Opened a Google search for: {a['query']}. (You can't read the results.)")

    async def volume(a: dict[str, Any]) -> str:
        action, steps = a["action"], int(a.get("steps", 5))
        if action in ("mute", "unmute"):  # one key toggles mute
            return await _do(w.volume, "mute", 1) or "Toggled mute."
        return await _do(w.volume, action, steps) or f"Volume {action} by about {steps * 2}%."

    async def media(a: dict[str, Any]) -> str:
        return (await _do(w.media, a["action"])
                or f"Sent media key: {a['action'].replace('_', '/')}.")

    async def timer(a: dict[str, Any]) -> str:
        minutes, label = float(a["minutes"]), a.get("label") or "timer"
        timers.start(minutes * 60, label)
        at = datetime.now() + timedelta(minutes=minutes)
        return f"Timer '{label}' set for {minutes:g} minutes (rings at {at:%H:%M})."

    async def now(a: dict[str, Any]) -> str:
        return datetime.now().strftime("It is %A %d %B %Y, %H:%M.")

    async def system(a: dict[str, Any]) -> str:
        s = monitor.latest if monitor else None
        if s is None:
            return "No readings yet."
        parts = [f"CPU {s.cpu_percent:.0f}%", f"RAM {s.ram_percent:.0f}%"]
        for g in s.gpus[:1]:
            if g.util_percent is not None:
                parts.append(f"GPU {g.util_percent:.0f}%")
            if g.temp_c is not None:
                parts.append(f"GPU temperature {g.temp_c:.0f}°C")
        return "Live readings: " + ", ".join(parts) + "."

    async def lock(a: dict[str, Any]) -> str:
        return await _do(w.lock) or "Locked the PC."

    async def power(a: dict[str, Any]) -> str:
        action = a["action"]
        if action == "sleep":
            return await _do(w.sleep) or "Putting the PC to sleep."
        try:
            when = await asyncio.to_thread(w.power, action)
        except (desktop.NotSupported, OSError) as exc:
            return f"Not done: {exc}."
        return f"{action.capitalize()} {when}. (Say 'cancel the shutdown' to stop it.)"

    async def cancel_power(a: dict[str, Any]) -> str:
        return (await _do(w.cancel_power)
                or "Cancelled the pending shutdown or restart (if there was one).")

    names = ", ".join(APPS)
    box.add(Tool("open_app", f"Open an app on this PC. Only these: {names}.", Risk.MONITOR,
                 open_app, {"name": Param("string", "App name, e.g. chrome", max_len=60)},
                 ("name",), summary=lambda a: f"Open {a['name']}"))
    box.add(Tool("open_website", "Open a web address in the default browser.", Risk.MONITOR,
                 open_website, {"url": Param("string", "Address, e.g. youtube.com", max_len=500)},
                 ("url",), summary=lambda a: f"Open {a['url']}"))
    box.add(Tool("browser_search", "Open a Google search in the user's browser (to show them).",
                 Risk.MONITOR, web_search, {"query": Param("string", "What to search for")},
                 ("query",), summary=lambda a: f"Search: {a['query']}"))
    box.add(Tool("set_volume", "Turn the PC volume up or down, or mute/unmute.", Risk.MONITOR,
                 volume, {"action": Param("string", "up, down, mute or unmute",
                                          enum=("up", "down", "mute", "unmute")),
                          "steps": Param("integer", "How much: 1-25 steps of 2% (default 5)",
                                         minimum=1, maximum=25)},
                 ("action",), summary=lambda a: f"Volume {a['action']}"))
    box.add(Tool("media_control", "Play/pause, next, previous or stop the current music/video.",
                 Risk.MONITOR, media, {"action": Param("string", "Which media key",
                                                        enum=("play_pause", "next", "previous",
                                                              "stop"))},
                 ("action",), summary=lambda a: f"Media {a['action']}"))
    box.add(Tool("set_timer", "Set a timer; JARVIS says when it is done.", Risk.MONITOR, timer,
                 {"minutes": Param("number", "Minutes (0.1 to 1440)", minimum=0.1, maximum=1440),
                  "label": Param("string", "What it is for", max_len=80)},
                 ("minutes",), summary=lambda a: f"Timer {a['minutes']:g} min"))
    box.add(Tool("get_time", "The current date and time.", Risk.SAFE, now))
    box.add(Tool("system_status", "Live CPU, RAM and GPU readings of this PC.", Risk.SAFE, system))
    if True:  # Windows, macOS and Linux (a missing system tool answers "Not done")
        box.add(Tool("lock_pc", "Lock the PC (sign-in screen).", Risk.MONITOR, lock,
                     summary=lambda a: "Lock the PC"))
        box.add(Tool("power", "Sleep, restart or shut down the PC (needs approval).", Risk.ASK,
                     power, {"action": Param("string", "sleep, restart or shutdown",
                                             enum=("sleep", "restart", "shutdown"))},
                     ("action",), tags=frozenset({Tag.DESTRUCTIVE}),
                     summary=lambda a: f"{a['action'].capitalize()} the PC"))
        box.add(Tool("cancel_shutdown", "Cancel a pending shutdown or restart.", Risk.MONITOR,
                     cancel_power, summary=lambda a: "Cancel shutdown"))


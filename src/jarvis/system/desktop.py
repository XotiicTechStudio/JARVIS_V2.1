"""The operating system, one place: open things, lock, sleep, power, volume and media keys on
Windows, macOS and Linux. Every command is a fixed argument list (no shell, no user text in a
command line); callers decide what may be opened (allow-listed apps, checked web addresses)."""

from __future__ import annotations

import glob
import os
import shutil
import subprocess  # noqa: S404 (fixed argument lists only)
import sys
from collections.abc import Callable
from pathlib import Path

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")
NAME = "Windows" if IS_WIN else "macOS" if IS_MAC else "Linux" if IS_LINUX else sys.platform

VK = {"volume_mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF, "next": 0xB0,
      "previous": 0xB1, "stop": 0xB2, "play_pause": 0xB3}


class NotSupported(RuntimeError):
    """This action has no safe equivalent on this system."""


def run(args: list[str], wait: bool = False) -> None:
    """Starts a program from a fixed argument list (never through a shell)."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WIN else 0
    if wait:
        subprocess.run(args, check=True, timeout=15, creationflags=flags,  # noqa: S603
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(args, close_fds=True, creationflags=flags,  # noqa: S603
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=not IS_WIN)


def _have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def open_target(target: str) -> None:
    """Opens a URL, a file, a folder or an app path with the system's default handler."""
    if IS_WIN:
        os.startfile(target)  # type: ignore[attr-defined]  # noqa: S606
    elif IS_MAC:
        run(["open", target])
    elif _have("xdg-open"):
        run(["xdg-open", target])
    elif _have("gio"):
        run(["gio", "open", target])
    else:
        raise NotSupported("no xdg-open on this system to open it with")


def reveal(path: Path) -> None:
    """Shows a file in the file manager."""
    if IS_WIN:
        run(["explorer", "/select,", str(path)])
    elif IS_MAC:
        run(["open", "-R", str(path)])
    else:
        open_target(str(path.parent))


def lock_screen() -> None:
    if IS_WIN:
        import ctypes

        ctypes.windll.user32.LockWorkStation()  # type: ignore[attr-defined]
    elif IS_MAC:
        run(["pmset", "displaysleepnow"])  # locks when "require password" is on (the default)
    elif _have("loginctl"):
        run(["loginctl", "lock-session"])
    elif _have("xdg-screensaver"):
        run(["xdg-screensaver", "lock"])
    else:
        raise NotSupported("no way to lock the screen here (loginctl or xdg-screensaver)")


def sleep_pc() -> None:
    if IS_WIN:
        import ctypes

        ctypes.windll.powrprof.SetSuspendState(0, 1, 0)  # type: ignore[attr-defined]
    elif IS_MAC:
        run(["pmset", "sleepnow"])
    elif _have("systemctl"):
        run(["systemctl", "suspend"])
    else:
        raise NotSupported("no systemctl to suspend with")


def power(action: str) -> str:
    """Restart or shut down. Returns what will happen (wording for JARVIS's reply)."""
    if action not in ("shutdown", "restart"):
        raise ValueError("action must be shutdown or restart")
    if IS_WIN:
        run(["shutdown", "/s" if action == "shutdown" else "/r", "/t", "60"])
        return "in 60 seconds"
    if IS_MAC:  # macOS asks to confirm and lets open apps save first
        verb = "shut down" if action == "shutdown" else "restart"
        run(["osascript", "-e", f'tell application "System Events" to {verb}'])
        return "after macOS confirms (open apps can save first)"
    if _have("shutdown"):
        run(["shutdown", "-h" if action == "shutdown" else "-r", "+1"])
        return "in 1 minute"
    raise NotSupported("no shutdown command here")


def cancel_power() -> None:
    if IS_WIN:
        run(["shutdown", "/a"])
    elif IS_LINUX and _have("shutdown"):
        run(["shutdown", "-c"])
    else:
        raise NotSupported("macOS asks before shutting down, so there is nothing to cancel")


def volume(action: str, steps: int = 5) -> None:
    """action: up, down, mute (toggle)."""
    steps = max(1, min(25, steps))
    if IS_WIN:
        _vk(VK["volume_mute"] if action == "mute" else VK["volume_" + action],
            1 if action == "mute" else steps)
    elif IS_MAC:
        if action == "mute":
            script = "set volume output muted not (output muted of (get volume settings))"
        else:
            delta = steps * 2 * (1 if action == "up" else -1)
            script = ("set volume output volume ((output volume of (get volume settings)) + "
                      f"{delta})")
        run(["osascript", "-e", script])
    elif _have("pactl"):
        if action == "mute":
            run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"])
        else:
            sign = "+" if action == "up" else "-"
            run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{sign}{steps * 2}%"])
    elif _have("amixer"):
        if action == "mute":
            run(["amixer", "-q", "set", "Master", "toggle"])
        else:
            run(["amixer", "-q", "set", "Master", f"{steps * 2}%{'+' if action == 'up' else '-'}"])
    else:
        raise NotSupported("no pactl or amixer to change the volume with")


def media(action: str) -> None:
    """action: play_pause, next, previous, stop."""
    if action not in ("play_pause", "next", "previous", "stop"):
        raise ValueError("unknown media action")
    if IS_WIN:
        _vk(VK[action])
    elif IS_LINUX and _have("playerctl"):
        run(["playerctl", {"play_pause": "play-pause"}.get(action, action)])
    elif IS_MAC:
        verb = {"play_pause": "playpause", "next": "next track", "previous": "previous track",
                "stop": "pause"}[action]
        # Music and Spotify are the players macOS can script; only one that's running is asked
        for app in ("Spotify", "Music"):
            script = (f'if application "{app}" is running then tell application "{app}" '
                      f"to {verb}")
            run(["osascript", "-e", script])
    else:
        raise NotSupported("install playerctl to control music and video")


def _vk(code: int, times: int = 1) -> None:
    import ctypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    for _ in range(times):
        user32.keybd_event(code, 0, 0, 0)
        user32.keybd_event(code, 0, 2, 0)


# --- apps JARVIS may open (a fixed list per system; nothing else can be started) -------------
def _env(name: str) -> str:
    return os.environ.get(name, "")


def _first(patterns: list[str]) -> str | None:
    for p in patterns:
        hits = sorted(glob.glob(p))
        if hits:
            return hits[-1]
    return None


def _mac_app(*names: str) -> Callable[[], str | None]:
    def find() -> str | None:
        for n in names:
            for root in ("/Applications", str(Path.home() / "Applications"),
                         "/System/Applications", "/System/Applications/Utilities"):
                p = Path(root) / f"{n}.app"
                if p.exists():
                    return str(p)
        return None
    return find


def _linux_cmd(*cmds: str) -> Callable[[], str | None]:
    def find() -> str | None:
        for c in cmds:
            path = shutil.which(c)
            if path:
                return "cmd:" + path
        return None
    return find


def windows_apps() -> dict[str, Callable[[], str | None]]:
    return {
        "chrome": lambda: _first([
            rf"{_env('ProgramFiles')}\Google\Chrome\Application\chrome.exe",
            rf"{_env('ProgramFiles(x86)')}\Google\Chrome\Application\chrome.exe",
            rf"{_env('LOCALAPPDATA')}\Google\Chrome\Application\chrome.exe"]),
        "edge": lambda: "microsoft-edge:",
        "firefox": lambda: _first([rf"{_env('ProgramFiles')}\Mozilla Firefox\firefox.exe"]),
        "notepad": lambda: "notepad.exe",
        "calculator": lambda: "calc.exe",
        "file explorer": lambda: "explorer.exe",
        "paint": lambda: "mspaint.exe",
        "task manager": lambda: "taskmgr.exe",
        "settings": lambda: "ms-settings:",
        "spotify": lambda: "spotify:",
        "discord": lambda: _first([rf"{_env('LOCALAPPDATA')}\Discord\app-*\Discord.exe"]),
        "steam": lambda: "steam://open/main",
        "vs code": lambda: _first([
            rf"{_env('LOCALAPPDATA')}\Programs\Microsoft VS Code\Code.exe",
            rf"{_env('ProgramFiles')}\Microsoft VS Code\Code.exe"]),
        "roblox studio": lambda: _first(
            [rf"{_env('LOCALAPPDATA')}\Roblox\Versions\*\RobloxStudioBeta.exe"]),
        "blender": lambda: _first(
            [rf"{_env('ProgramFiles')}\Blender Foundation\Blender *\blender.exe"]),
        "obs": lambda: _first([rf"{_env('ProgramFiles')}\obs-studio\bin\64bit\obs64.exe"]),
        "github desktop": lambda: _first(
            [rf"{_env('LOCALAPPDATA')}\GitHubDesktop\GitHubDesktop.exe"]),
    }


def mac_apps() -> dict[str, Callable[[], str | None]]:
    return {
        "chrome": _mac_app("Google Chrome"), "safari": _mac_app("Safari"),
        "firefox": _mac_app("Firefox"), "edge": _mac_app("Microsoft Edge"),
        "notes": _mac_app("Notes"), "calculator": _mac_app("Calculator"),
        "finder": _mac_app("Finder"), "file explorer": _mac_app("Finder"),
        "activity monitor": _mac_app("Activity Monitor"),
        "task manager": _mac_app("Activity Monitor"),
        "settings": _mac_app("System Settings", "System Preferences"),
        "terminal": _mac_app("Terminal"), "music": _mac_app("Music"),
        "spotify": _mac_app("Spotify"), "discord": _mac_app("Discord"), "steam": _mac_app("Steam"),
        "vs code": _mac_app("Visual Studio Code"), "roblox studio": _mac_app("RobloxStudio"),
        "blender": _mac_app("Blender"), "obs": _mac_app("OBS"),
        "github desktop": _mac_app("GitHub Desktop"), "logic pro": _mac_app("Logic Pro"),
        "garageband": _mac_app("GarageBand"),
    }


def linux_apps() -> dict[str, Callable[[], str | None]]:
    return {
        "chrome": _linux_cmd("google-chrome", "google-chrome-stable", "chromium",
                             "chromium-browser"),
        "firefox": _linux_cmd("firefox"), "edge": _linux_cmd("microsoft-edge"),
        "calculator": _linux_cmd("gnome-calculator", "kcalc", "galculator"),
        "file explorer": _linux_cmd("nautilus", "dolphin", "thunar", "nemo", "pcmanfm"),
        "text editor": _linux_cmd("gnome-text-editor", "gedit", "kate", "mousepad"),
        "terminal": _linux_cmd("gnome-terminal", "konsole", "xfce4-terminal", "xterm"),
        "task manager": _linux_cmd("gnome-system-monitor", "plasma-systemmonitor", "ksysguard"),
        "settings": _linux_cmd("gnome-control-center", "systemsettings"),
        "spotify": _linux_cmd("spotify"), "discord": _linux_cmd("discord"),
        "steam": _linux_cmd("steam"), "vs code": _linux_cmd("code", "codium"),
        "blender": _linux_cmd("blender"), "obs": _linux_cmd("obs"),
    }


def installed_apps() -> dict[str, Callable[[], str | None]]:
    if IS_MAC:
        return mac_apps()
    if IS_LINUX:
        return linux_apps()
    return windows_apps()


def start_app(target: str) -> None:
    """Starts a target from installed_apps() (an allow-listed path, scheme or command)."""
    if target.startswith("cmd:"):
        run([target[4:]])
    else:
        open_target(target)

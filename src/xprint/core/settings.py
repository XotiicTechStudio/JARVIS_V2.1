"""Where XPRINT keeps its data (always on D:) and the user's boot/sound/motion choices."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

BOOT_MODES = ("full", "fast", "skip")


def data_dir() -> Path:
    return Path(os.environ.get("XPRINT_DATA") or r"D:\JARVIS Files\XPRINT")


@dataclass
class Prefs:
    boot: str = "full"           # full / fast / skip
    silent: bool = False         # no sounds
    reduced_motion: bool | None = None  # None = follow Windows "show animations"

    def motion_reduced(self) -> bool:
        return windows_animations_off() if self.reduced_motion is None else self.reduced_motion


def prefs_path() -> Path:
    return data_dir() / "settings.json"


def load_prefs(path: Path | None = None) -> Prefs:
    p = path or prefs_path()
    try:
        raw = json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        return Prefs()
    out = Prefs()
    if not isinstance(raw, dict):
        return out
    if raw.get("boot") in BOOT_MODES:
        out.boot = raw["boot"]
    if isinstance(raw.get("silent"), bool):
        out.silent = raw["silent"]
    if raw.get("reduced_motion") is None or isinstance(raw.get("reduced_motion"), bool):
        out.reduced_motion = raw.get("reduced_motion")
    return out


def save_prefs(prefs: Prefs, path: Path | None = None) -> None:
    p = path or prefs_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(prefs), indent=2), "utf-8")
    tmp.replace(p)


def set_pref(prefs: Prefs, key: str, value: object) -> Prefs:
    """Validated change of one setting (from the UI)."""
    names = {f.name for f in fields(Prefs)}
    if key not in names:
        raise ValueError(f"unknown setting {key}")
    if key == "boot" and value not in BOOT_MODES:
        raise ValueError("boot must be full, fast or skip")
    if key == "silent" and not isinstance(value, bool):
        raise ValueError("silent must be true or false")
    if key == "reduced_motion" and value is not None and not isinstance(value, bool):
        raise ValueError("reduced_motion must be true, false or null")
    setattr(prefs, key, value)
    return prefs


def windows_animations_off() -> bool:
    """True when Windows' 'Animation effects' is turned off (Settings > Accessibility)."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        on = ctypes.c_int(1)
        ok = ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)
        return bool(ok) and not on.value
    except (OSError, AttributeError):
        return False

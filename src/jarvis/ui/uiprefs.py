"""Look-and-feel preferences kept in data/ui.json, so the boot screen can read them before
the database opens. Every value is validated; a broken file falls back to defaults."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path

SAFE_TEXT = re.compile(r"[A-Za-z0-9_+]{0,30}")
log = logging.getLogger(__name__)


@dataclass
class UiPrefs:
    boot_enabled: bool = True
    boot_sound: bool = True      # power-on swell
    step_sound: bool = False     # soft tick per finished step (off: can feel repetitive)
    ready_sound: bool = True     # chime when ready
    volume: int = 60             # 0-100
    reduced_motion: bool = False
    power_choice: str = "jarvis"  # see ui/sounds.py CHOICES
    tick_choice: str = "select"
    ready_choice: str = "warm"
    pet_enabled: bool = True      # the floating desktop JARVIS
    pet_on_top: bool = True
    pet_size: int = 150           # px, 90-260
    pet_x: int = -1               # -1 = not placed yet (bottom-right of the main screen)
    pet_y: int = -1
    voice_enabled: bool = True    # JARVIS speaks (welcome, voice replies)
    wake_enabled: bool = True     # always listening for "Jarvis" (on this PC only)
    speak_chat: bool = False      # also read typed chat replies aloud
    interrupt_enabled: bool = True  # saying "Jarvis" while he talks stops him and he listens
    hear_pc_audio: bool = False   # also listen to what the PC plays (Discord calls); opt-in
    pc_guest_tools: bool = False  # people in the call may use his PC tools (safe subset); opt-in
    voice_volume: int = 80        # 0-100
    voice_speed: int = 100        # 70-140 (% of normal)
    mic_gain: int = 0             # 0 = automatic boost, else a fixed 1-8x
    setup_done: bool = False      # first-run Setup Guide finished
    overview_widget: bool = True  # System Overview on the desktop (new UI)
    assistant_widget: bool = False
    overview_x: int = -1
    overview_y: int = -1
    assistant_x: int = -1
    assistant_y: int = -1
    game_mode: bool = True        # free the GPU while a full-screen game/app is in front
    hotkey: str = "Ctrl+Alt+J"    # opens the quick command bar from anywhere; "" = off

    def clamp(self) -> UiPrefs:
        self.volume = max(0, min(100, int(self.volume)))
        self.voice_volume = max(0, min(100, int(self.voice_volume)))
        self.voice_speed = max(70, min(140, int(self.voice_speed)))
        self.mic_gain = max(0, min(8, int(self.mic_gain)))
        self.pet_size = max(90, min(260, int(self.pet_size)))
        return self


def load(path: Path) -> UiPrefs:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return UiPrefs()
    except (OSError, ValueError):
        log.warning("ui prefs unreadable at %s; using defaults", path)
        return UiPrefs()
    prefs = UiPrefs()
    if isinstance(raw, dict):
        for f in fields(UiPrefs):
            value = raw.get(f.name)
            if isinstance(value, bool) and f.type in ("bool", bool):
                setattr(prefs, f.name, value)
            elif isinstance(value, int) and not isinstance(value, bool) and f.type in ("int", int):
                setattr(prefs, f.name, value)
            elif (isinstance(value, str) and f.type in ("str", str)
                  and SAFE_TEXT.fullmatch(value)):
                setattr(prefs, f.name, value)
    return prefs.clamp()


def save(path: Path, prefs: UiPrefs) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    # keep keys only the desktop app knows (window positions, open modules...)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        merged = raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        merged = {}
    merged.update(asdict(prefs.clamp()))
    tmp.write_text(json.dumps(merged, indent=2), encoding="utf-8")
    tmp.replace(path)

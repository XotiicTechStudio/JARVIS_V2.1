"""UI sounds: three slots (power-on, step tick, ready), each with a few choices. Built-in
"soft" sounds are synthesised by tools/make_sounds.py; the others are CC0 sounds by Kenney
(assets/sounds/kenney, licence files included). WAVs the user puts in data/sounds with the slot's
file name (power_on.wav, tick.wav, ready.wav) override everything."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "sounds"
SLOTS: dict[str, str] = {"power": "power_on", "tick": "tick", "ready": "ready"}
CHOICES: dict[str, dict[str, tuple[str, str]]] = {
    "power": {
        "jarvis": ("JARVIS boot (rise + energy + chirp)", "kenney/power_jarvis"),
        "forcefield": ("Energy field", "kenney/power_forcefield"),
        "rise": ("Quick rise", "kenney/power_rise"),
        "soft": ("Soft chord", "power_on"),
    },
    "tick": {
        "select": ("Select tap", "kenney/tick_select"),
        "toggle": ("Toggle", "kenney/tick_toggle"),
        "glass": ("Glass", "kenney/tick_glass"),
        "soft": ("Soft tap", "tick"),
    },
    "ready": {
        "warm": ("Warm confirm", "kenney/ready_warm"),
        "bright": ("Bright confirm", "kenney/ready_bright"),
        "double": ("Double chirp", "kenney/ready_double"),
        "soft": ("Soft bell", "ready"),
    },
}
DEFAULTS = {"power": "jarvis", "tick": "select", "ready": "warm"}


def path_for(slot: str, choice: str, custom_dir: Path | None = None) -> Path:
    if custom_dir is not None:
        mine = custom_dir / f"{SLOTS[slot]}.wav"
        if mine.is_file():
            return mine
    options = CHOICES[slot]
    _, rel = options.get(choice) or options[DEFAULTS[slot]]
    return ASSETS / f"{rel}.wav"


class Sound:
    """Plays one WAV via QtMultimedia if it is available; silently does nothing if not."""

    def __init__(self, path: Path, volume: float) -> None:
        self.effect = None
        try:
            from PySide6.QtMultimedia import QSoundEffect
        except ImportError:  # pragma: no cover - multimedia missing
            return
        if path.exists():
            self.effect = QSoundEffect()
            self.effect.setSource(QUrl.fromLocalFile(str(path)))
            self.effect.setVolume(max(0.0, min(1.0, volume)))

    def play(self) -> None:
        if self.effect is not None:
            self.effect.play()

"""Settings > Startup & sounds: boot screen on/off, reduced motion, each sound on/off with a
choice and a preview button, and the volume. Saved to data/ui.json at once."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from jarvis.ui import uiprefs
from jarvis.ui.sounds import CHOICES, Sound, path_for

if TYPE_CHECKING:
    from jarvis.services import Services

SLOT_ROWS = (
    ("power", "boot_sound", "power_choice", "Power-on", "Plays when JARVIS starts."),
    ("tick", "step_sound", "tick_choice", "Step tick",
     "A quiet tap as each start-up step finishes."),
    ("ready", "ready_sound", "ready_choice", "Ready chime", "Plays when JARVIS is ready."),
)


class StartupSettings(QWidget):
    def __init__(self, services: Services | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        base = services.settings.data_dir if services else Path("data")
        self.path = base / "ui.json"
        self.sounds_dir = base / "sounds"
        self.prefs = uiprefs.load(self.path)
        self._preview: Sound | None = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)

        self.boot = QCheckBox("Show the startup sequence", self)
        self.boot.setChecked(self.prefs.boot_enabled)
        self.calm = QCheckBox("Reduced motion (no spinning, short fades)", self)
        self.calm.setChecked(self.prefs.reduced_motion)
        for cb in (self.boot, self.calm):
            cb.toggled.connect(lambda _: self.save())
            col.addWidget(cb)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        self.enabled: dict[str, QCheckBox] = {}
        self.choice: dict[str, QComboBox] = {}
        self.play: dict[str, QPushButton] = {}
        for r, (slot, on_attr, choice_attr, title, hint) in enumerate(SLOT_ROWS):
            on = QCheckBox(title, self)
            on.setChecked(getattr(self.prefs, on_attr))
            on.setToolTip(hint)
            on.toggled.connect(lambda _: self.save())
            combo = QComboBox(self)
            for key, (label, _) in CHOICES[slot].items():
                combo.addItem(label, key)
            combo.setCurrentIndex(max(0, combo.findData(getattr(self.prefs, choice_attr))))
            combo.currentIndexChanged.connect(lambda _, s=slot: self._choice_changed(s))
            btn = QPushButton("▶", self)
            btn.setToolTip("Preview")
            btn.setFixedSize(QSize(36, 30))
            btn.clicked.connect(lambda _=False, s=slot: self.preview(s))
            grid.addWidget(on, r, 0)
            grid.addWidget(combo, r, 1)
            grid.addWidget(btn, r, 2)
            self.enabled[slot], self.choice[slot], self.play[slot] = on, combo, btn
        grid.setColumnStretch(1, 1)
        col.addLayout(grid)

        vol = QHBoxLayout()
        vol.addWidget(QLabel("Volume", self))
        self.vol_label: QLabel = QLabel(f"{self.prefs.volume}%", self)
        self.volume = QSlider(Qt.Orientation.Horizontal, self)
        self.volume.setRange(0, 100)
        self.volume.setValue(self.prefs.volume)
        self.volume.sliderReleased.connect(self.save)
        self.volume.valueChanged.connect(lambda v: self.vol_label.setText(f"{v}%"))
        self.vol_label.setFixedWidth(44)
        vol.addWidget(self.volume, 1)
        vol.addWidget(self.vol_label)
        col.addLayout(vol)

        note = QLabel("Sound effects: built-in, or CC0 sounds by Kenney (kenney.nl). To use your "
                      "own, put power_on.wav, tick.wav or ready.wav in "
                      f"{self.sounds_dir}.", self)
        note.setObjectName("muted")
        note.setWordWrap(True)
        col.addWidget(note)
        col.addStretch(1)

    def save(self) -> None:
        p = self.prefs
        p.boot_enabled = self.boot.isChecked()
        p.reduced_motion = self.calm.isChecked()
        for slot, on_attr, choice_attr, _, _ in SLOT_ROWS:
            setattr(p, on_attr, self.enabled[slot].isChecked())
            setattr(p, choice_attr, str(self.choice[slot].currentData()))
        p.volume = self.volume.value()
        uiprefs.save(self.path, p)

    def _choice_changed(self, slot: str) -> None:
        self.save()
        self.preview(slot)

    def preview(self, slot: str) -> None:
        path = path_for(slot, str(self.choice[slot].currentData()), self.sounds_dir)
        self._preview = Sound(path, self.volume.value() / 100)
        self._preview.play()

"""XPRINT's own sounds, made from sine waves and noise here (no samples, nothing copied).
Written once as WAV files to the data folder; the UI plays them unless 'silent' is on."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

RATE = 44100
VERSION = 1  # bump when a sound changes so old files are rewritten


def _t(sec: float) -> np.ndarray:
    return np.arange(int(RATE * sec)) / RATE


def _env(n: int, attack: float, release: float) -> np.ndarray:
    e = np.ones(n)
    a, r = max(1, int(RATE * attack)), max(1, int(RATE * release))
    e[:a] = np.linspace(0, 1, a)
    e[-r:] *= np.linspace(1, 0, r)
    return e


def _sweep(f0: float, f1: float, sec: float) -> np.ndarray:
    t = _t(sec)
    f = np.geomspace(f0, f1, t.size)
    return np.sin(2 * np.pi * np.cumsum(f) / RATE)


def power() -> np.ndarray:
    s = 0.6 * _sweep(40, 110, 1.0) + 0.25 * _sweep(80, 220, 1.0)
    return s * _env(s.size, 0.25, 0.35)


def core() -> np.ndarray:
    t = _t(1.1)
    s = np.sin(2 * np.pi * 55 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 3 * t)) * 0.7
    s += 0.15 * np.sin(2 * np.pi * 880 * t) * np.exp(-t * 4)
    return s * _env(s.size, 0.05, 0.4)


def assemble() -> np.ndarray:
    out = np.zeros(int(RATE * 0.9))
    rng = np.random.default_rng(7)
    for i, f in enumerate((1400, 1250, 1100, 950)):
        t = _t(0.09)
        click = (np.sin(2 * np.pi * f * t) + 0.3 * rng.standard_normal(t.size)) * np.exp(-t * 60)
        at = int(RATE * (0.12 + i * 0.16))
        out[at:at + click.size] += 0.5 * click
    return out


def reveal() -> np.ndarray:
    t = _t(1.8)
    s = sum(np.sin(2 * np.pi * f * t) * w for f, w in ((220, .4), (277.2, .3), (329.6, .3),
                                                         (440, .15)))
    return s * _env(t.size, 0.35, 1.0) * 0.6


def tick() -> np.ndarray:
    t = _t(0.07)
    return 0.35 * np.sin(2 * np.pi * 1760 * t) * np.exp(-t * 70)


def warn() -> np.ndarray:
    t = _t(0.28)
    s = np.where(t < 0.13, np.sin(2 * np.pi * 330 * t), np.sin(2 * np.pi * 247 * t))
    return 0.4 * s * _env(t.size, 0.01, 0.08)


def shutdown() -> np.ndarray:
    s = 0.6 * _sweep(220, 35, 1.4) + 0.2 * _sweep(440, 70, 1.4)
    return s * _env(s.size, 0.02, 0.6)


SOUNDS = {"power": power, "core": core, "assemble": assemble, "reveal": reveal,
          "tick": tick, "warn": warn, "shutdown": shutdown}


def write_wav(path: Path, samples: np.ndarray) -> None:
    pcm = (np.clip(samples, -1, 1) * 32000).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


def ensure(folder: Path) -> dict[str, Path]:
    """Writes any missing sound; returns name -> file."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = folder / f".v{VERSION}"
    out = {}
    for name, make in SOUNDS.items():
        p = folder / f"{name}.wav"
        if not p.is_file() or not stamp.is_file():
            write_wav(p, make())
        out[name] = p
    stamp.write_text("ok", "utf-8")
    return out

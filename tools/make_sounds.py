r"""Synthesise JARVIS's original UI sounds (no samples, no movie audio).

Run: .venv\Scripts\python tools\make_sounds.py  -> src/jarvis/assets/sounds/*.wav
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

RATE = 44100
OUT = Path(__file__).resolve().parents[1] / "src" / "jarvis" / "assets" / "sounds"
rng = np.random.default_rng(7)


def t(seconds: float) -> np.ndarray:
    return np.arange(int(RATE * seconds)) / RATE


def env(n: int, attack: float, release: float) -> np.ndarray:
    a, r = int(RATE * attack), int(RATE * release)
    e = np.ones(n)
    e[:a] = np.linspace(0, 1, a) ** 2
    e[n - r:] *= np.linspace(1, 0, r) ** 2
    return e


def lowpass(x: np.ndarray, alpha: float) -> np.ndarray:
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc += alpha * (v - acc)
        y[i] = acc
    return y


def reverb(x: np.ndarray, mix: float = 0.25, seconds: float = 1.2) -> np.ndarray:
    """Small, soft room: a few feedback delays, darkened."""
    out = np.concatenate([x, np.zeros(int(RATE * seconds))])
    wet = np.zeros_like(out)
    for delay_ms, gain in ((29.7, 0.5), (37.1, 0.45), (41.1, 0.42), (43.7, 0.4)):
        d = int(RATE * delay_ms / 1000)
        buf = out.copy()
        for i in range(d, len(buf)):
            buf[i] += gain * buf[i - d]
        wet += buf
    wet = lowpass(wet / 4, 0.25)
    return (1 - mix) * out + mix * wet / max(1e-9, np.abs(wet).max()) * np.abs(out).max()


def pad(freqs: list[float], seconds: float, attack: float) -> np.ndarray:
    tt = t(seconds)
    x = np.zeros(len(tt))
    for f in freqs:
        for detune in (-0.6, 0.0, 0.6):  # gentle chorus, no buzz
            x += np.sin(2 * np.pi * (f + detune) * tt)
    return x * env(len(tt), attack, seconds * 0.55)


def power_on() -> np.ndarray:
    """A soft rising bloom: A-major pad swelling in, then a quiet high sparkle."""
    base = pad([220.0, 329.63, 440.0], 1.8, 0.9) * 0.6
    tt = t(1.8)
    sparkle = np.zeros(len(tt))
    for start, f in ((0.75, 880.0), (0.9, 1108.73), (1.05, 1318.51)):
        s0 = int(start * RATE)
        u = tt[: len(tt) - s0]
        sparkle[s0:] += 0.18 * np.sin(2 * np.pi * f * u) * np.exp(-u * 5)
    return reverb(base + sparkle, 0.3)


def tick() -> np.ndarray:
    """A barely-there soft tap (pure tone, fast decay, no noise)."""
    tt = t(0.12)
    x = np.sin(2 * np.pi * 1046.5 * tt) * np.exp(-tt * 45)
    return x * env(len(tt), 0.004, 0.05)


def ready() -> np.ndarray:
    """Warm two-note bell (E5 -> A5), soft attack, gentle room."""
    tt = t(1.5)
    out = np.zeros(len(tt))
    for start, f, amp in ((0.0, 659.25, 0.5), (0.14, 880.0, 0.55)):
        s0 = int(start * RATE)
        u = tt[: len(tt) - s0]
        bell = (np.sin(2 * np.pi * f * u) + 0.25 * np.sin(2 * np.pi * f * 2.0 * u)
                * np.exp(-u * 6)) * np.exp(-u * 3.2)
        out[s0:] += amp * bell * np.clip(u / 0.008, 0, 1)
    return reverb(out, 0.28, 0.9)


def write(name: str, x: np.ndarray, peak: float = 0.7) -> None:
    x = x / max(1e-9, np.abs(x).max()) * peak
    data = (x * 32767).astype("<i2")
    OUT.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    print(f"{name}.wav {len(x) / RATE:.2f}s")


if __name__ == "__main__":
    write("power_on", power_on(), 0.42)
    write("tick", tick(), 0.18)
    write("ready", ready(), 0.4)

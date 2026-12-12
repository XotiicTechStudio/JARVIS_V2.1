"""Mixing advice and mastering (numpy + scipy).

Mastering never touches the source: it renders a NEW file (<name>_master_vN.wav, 32-bit float)
next to the project's exports, measures it, and reports before/after. The chain is chosen from
the measurements, not a fixed preset:
  low cut (30 Hz) -> corrective EQ only for problems the analysis found (dull top, muddy low
  mids, heavy low end) -> gentle glue compression -> gain to the loudness target -> true-peak
  safe limiter (look-ahead, oversampled peaks).
Targets differ by destination; none is "right" for everything.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from jarvis.music import analysis as A

TARGETS = {  # name -> (integrated LUFS, true-peak ceiling dBTP)
    "streaming": (-14.0, -1.0), "spotify": (-14.0, -1.0), "youtube": (-14.0, -1.0),
    "apple music": (-16.0, -1.0), "soundcloud": (-10.0, -1.0), "club": (-8.0, -0.8),
    "podcast": (-16.0, -1.5), "demo": (-12.0, -1.0),
}


@dataclass
class Chain:
    steps: list[str]
    target_lufs: float
    ceiling_db: float


def _biquad_shelf(sr: int, f0: float, gain_db: float, high: bool) -> tuple[np.ndarray, np.ndarray]:
    """RBJ cookbook shelf filter."""
    a = 10 ** (gain_db / 40)
    w = 2 * np.pi * f0 / sr
    alpha = np.sin(w) / 2 * np.sqrt(2)
    c = np.cos(w)
    sa = 2 * np.sqrt(a) * alpha
    if high:
        b0, b1, b2 = a * ((a + 1) + (a - 1) * c + sa), -2 * a * ((a - 1) + (a + 1) * c), \
            a * ((a + 1) + (a - 1) * c - sa)
        a0, a1, a2 = (a + 1) - (a - 1) * c + sa, 2 * ((a - 1) - (a + 1) * c), \
            (a + 1) - (a - 1) * c - sa
    else:
        b0, b1, b2 = a * ((a + 1) - (a - 1) * c + sa), 2 * a * ((a - 1) - (a + 1) * c), \
            a * ((a + 1) - (a - 1) * c - sa)
        a0, a1, a2 = (a + 1) + (a - 1) * c + sa, -2 * ((a - 1) + (a + 1) * c), \
            (a + 1) + (a - 1) * c - sa
    return np.array([b0, b1, b2]) / a0, np.array([a0, a1, a2]) / a0


def _bell(sr: int, f0: float, gain_db: float, q: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    a = 10 ** (gain_db / 40)
    w = 2 * np.pi * f0 / sr
    alpha = np.sin(w) / (2 * q)
    c = np.cos(w)
    b = np.array([1 + alpha * a, -2 * c, 1 - alpha * a])
    den = np.array([1 + alpha / a, -2 * c, 1 - alpha / a])
    return b / den[0], den / den[0]


def plan(r: A.Report, target: str = "streaming") -> Chain:
    t = TARGETS.get(target.lower())
    if t is None:
        raise ValueError(f"target must be one of: {', '.join(TARGETS)}")
    steps = ["low cut at 30 Hz (removes rumble/DC)"]
    if r.bands.get("air", 0) + r.bands.get("high mids", 0) < 3:
        steps.append("high shelf +1.5 dB at 8 kHz (the top end measured dull)")
    if r.bands.get("low mids", 0) > 20:
        steps.append("bell -1.5 dB at 300 Hz (crowded low mids measured)")
    if r.bands.get("sub", 0) + r.bands.get("bass", 0) > 75:
        steps.append("low shelf -1.5 dB at 90 Hz (low end measured heavy)")
    steps.append("glue compression 2:1, slow attack (only above the loud parts)")
    steps.append(f"gain to {t[0]:g} LUFS, then a look-ahead limiter at {t[1]:g} dBTP")
    return Chain(steps, t[0], t[1])


def _compress(x: np.ndarray, sr: int, ratio: float = 2.0, over_db: float = 4.0) -> np.ndarray:
    from scipy.signal import lfilter

    mono = np.sqrt(np.mean(x.astype(np.float64) ** 2, axis=1))
    k = np.exp(-1 / (0.05 * sr))  # 50 ms level detector
    level = np.sqrt(lfilter([1 - k], [1, -k], mono ** 2) + 1e-12)
    ldb = 20 * np.log10(level)
    thresh = np.percentile(ldb[ldb > -60], 90) - over_db if np.any(ldb > -60) else -20.0
    gr = np.minimum(0, (thresh - ldb) * (1 - 1 / ratio))
    k2 = np.exp(-1 / (0.2 * sr))  # 200 ms gain smoothing (glue, not pumping)
    gr = lfilter([1 - k2], [1, -k2], gr)
    return (x * (10 ** (gr / 20))[:, None]).astype(np.float32)


def _limit(x: np.ndarray, sr: int, ceiling_db: float) -> np.ndarray:
    from scipy.ndimage import minimum_filter1d
    from scipy.signal import lfilter, resample_poly

    ceil = 10 ** (ceiling_db / 20)
    over = np.abs(resample_poly(x, 4, 1, axis=0)).max(axis=1)  # inter-sample peaks
    peak = over.reshape(-1, 4).max(axis=1)[: x.shape[0]] if over.size >= x.shape[0] * 4 \
        else np.abs(x).max(axis=1)
    need = np.minimum(1.0, ceil / np.maximum(peak, 1e-9))
    look = max(1, int(0.005 * sr))  # 5 ms look-ahead
    g = minimum_filter1d(need, size=2 * look + 1, mode="nearest")
    k = np.exp(-1 / (0.08 * sr))  # 80 ms release
    smooth = lfilter([1 - k], [1, -k], g - 1.0) + 1.0
    g = np.minimum(g, smooth)
    y = x * g[:, None]
    # anything still over (filter edges): hard safety clip at the ceiling
    return np.clip(y, -ceil, ceil).astype(np.float32)


def master(src: Path, out_dir: Path, target: str = "streaming") -> tuple[Path, str]:
    from scipy.io import wavfile
    from scipy.signal import butter, sosfilt

    before = A.analyze(src)
    chain = plan(before, target)
    x, sr = A.load(src)
    if x.shape[0] / sr > 12 * 60:
        raise A.AudioError("mastering is limited to 12 minutes")
    y = sosfilt(butter(2, 30, "highpass", fs=sr, output="sos"), x, axis=0)
    for s in chain.steps:
        if s.startswith("high shelf"):
            b, a = _biquad_shelf(sr, 8000, 1.5, True)
            y = _lf(b, a, y)
        elif s.startswith("bell"):
            b, a = _bell(sr, 300, -1.5)
            y = _lf(b, a, y)
        elif s.startswith("low shelf"):
            b, a = _biquad_shelf(sr, 90, -1.5, False)
            y = _lf(b, a, y)
    y = _compress(y.astype(np.float32), sr)
    for _ in range(3):  # gain to target, limit, re-measure (limiting lowers loudness a bit)
        now = A.lufs(y, sr)
        if now == float("-inf"):
            raise A.AudioError("the file is silent")
        y = _limit(y * 10 ** ((chain.target_lufs - now) / 20), sr, chain.ceiling_db)
    out_dir.mkdir(parents=True, exist_ok=True)
    v = 1
    while (out_dir / f"{src.stem}_master_v{v}.wav").exists():
        v += 1
    out = out_dir / f"{src.stem}_master_v{v}.wav"
    if out.resolve() == src.resolve():
        raise A.AudioError("refusing to overwrite the source")
    wavfile.write(str(out), sr, y.astype(np.float32))
    after = A.analyze(out)
    report = (f"Mastered for {target} into a NEW file (the original is untouched):\n{out}\n"
              "Chain: " + "; ".join(chain.steps) + "\n"
              f"Before: {before.lufs:.1f} LUFS, true peak {before.true_peak_db:.1f} dBTP, "
              f"PLR {before.plr_db:.1f} dB, clipping runs {before.clipped_runs}\n"
              f"After:  {after.lufs:.1f} LUFS, true peak {after.true_peak_db:.1f} dBTP, "
              f"PLR {after.plr_db:.1f} dB, clipping runs {after.clipped_runs}\n"
              "Listen and compare before using it; tell me to redo it with another target.")
    return out, report


def _lf(b: np.ndarray, a: np.ndarray, y: np.ndarray) -> np.ndarray:
    from scipy.signal import lfilter

    return np.asarray(lfilter(b, a, y, axis=0))


ADVICE = {
    "808": "808/bass vs the rest: sidechain the 808 to the kick (fast release), cut the 808 "
           "around 200-400 Hz where it masks the melody, or high-pass the melody/pads at "
           "150-250 Hz so they don't fight it; keep the 808 mono.",
    "vocal": "vocals sitting in: cut 200-400 Hz mud, small boost 2-5 kHz for presence, cut "
             "the same 2-5 kHz a little on the beat's busiest parts, compress 3-6 dB, short "
             "plate reverb on a send.",
    "snare": "snare presence: boost 150-250 Hz for body or 3-5 kHz for crack, transient "
             "shaper attack up, or layer a clap.",
    "low end": "clean low end: one instrument owns the sub (usually the 808), high-pass "
               "everything else, check kick and 808 aren't on the same note, mono below "
               "~120 Hz.",
    "muddy": "muddiness: cut 250-500 Hz on pads, keys and guitars (not everything at once), "
             "fewer sounds holding long notes in the same octave.",
    "harsh": "harshness: look at 2.5-6 kHz on hats, leads and vocals; a dynamic EQ or "
             "de-esser there, darker hat samples.",
    "drums": "harder drums: parallel compression on a drum bus, saturation, transient "
             "shaping, layering the kick with a clicky top.",
}


def mix_advice(r: A.Report, complaint: str = "") -> list[str]:
    """Suggestions tied to what was measured and what the user said (labelled suggestions:
    nothing is applied by this)."""
    c = complaint.lower()
    out = []
    for key, text in ADVICE.items():
        if key in c or (key == "low end" and any(w in c for w in ("bass", "boomy"))) or \
                (key == "drums" and "hit harder" in c):
            out.append(text)
    for p in r.problems:
        if "low end heavy" in p and ADVICE["low end"] not in out:
            out.append(ADVICE["low end"])
        if "low mids" in p and ADVICE["muddy"] not in out:
            out.append(ADVICE["muddy"])
        if "dull" in p:
            out.append("dull top: brighter hat/cymbal samples or a gentle high shelf on the "
                       "mix bus, before adding more sounds.")
        if "phase" in p:
            out.append("phase: check stereo wideners and doubled layers in mono; flip "
                       "polarity on one layer or narrow it.")
        if "clipping" in p:
            out.append("clipping: turn the master/bus down 3-6 dB and limit at the end "
                       "instead.")
    return out or ["The measurements look balanced; tell me what you don't like about it "
                   "(e.g. '808 too loud', 'vocals buried')."]

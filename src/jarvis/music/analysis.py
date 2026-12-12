"""Audio analysis: real measurements of an audio file (numpy + scipy only).

Reads WAV (any PCM/float) and AIFF directly; MP3/FLAC/OGG/M4A through ffmpeg when it is
installed (otherwise it says so). Measures:
- peak and true peak (4x oversampled), clipping runs, DC offset, RMS, crest factor;
- integrated loudness in LUFS (ITU-R BS.1770: K-weighting, 400 ms blocks, absolute and
  relative gates), peak-to-loudness ratio as a dynamics figure;
- stereo correlation and width (side vs mid energy); negative correlation = phase trouble;
- spectral balance in six bands; leading/trailing silence;
- tempo ESTIMATE (onset envelope autocorrelation) with a confidence, and its stability;
- key ESTIMATE (chroma vs Krumhansl key profiles) with a confidence.
Estimates are labelled as estimates; nothing is reported that wasn't measured.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from jarvis.music.theory import NAMES

MAX_SECONDS = 15 * 60
NATIVE = (".wav", ".wave", ".aif", ".aiff")
FFMPEG_TYPES = (".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus")
BANDS = (("sub", 20, 60), ("bass", 60, 250), ("low mids", 250, 500), ("mids", 500, 2000),
         ("high mids", 2000, 6000), ("air", 6000, 20000))


class AudioError(ValueError):
    pass


def load(path: Path, max_seconds: float = MAX_SECONDS) -> tuple[np.ndarray, int]:
    """(samples as float32 in -1..1, shape (n, channels)), sample rate."""
    if not path.is_file():
        raise AudioError(f"there's no file at {path}")
    ext = path.suffix.lower()
    if ext in (".wav", ".wave"):
        from scipy.io import wavfile

        try:
            sr, data = wavfile.read(str(path), mmap=True)
        except ValueError as e:
            raise AudioError(f"can't read that WAV ({e})") from None
        x = _to_float(np.asarray(data[: int(max_seconds * sr)]))
    elif ext in (".aif", ".aiff"):
        x, sr = _read_aiff(path, max_seconds)
    elif ext in FFMPEG_TYPES:
        x, sr = _ffmpeg(path, max_seconds)
    else:
        raise AudioError(f"{ext or 'that'} isn't an audio type I can read")
    if x.ndim == 1:
        x = x[:, None]
    if x.shape[0] < sr // 10:
        raise AudioError("the audio is shorter than 0.1 seconds")
    return x.astype(np.float32), int(sr)


def _to_float(d: np.ndarray) -> np.ndarray:
    if d.dtype.kind == "f":
        return d.astype(np.float32)
    if d.dtype == np.uint8:
        return (d.astype(np.float32) - 128) / 128
    info = np.iinfo(d.dtype)
    return d.astype(np.float32) / max(abs(info.min), info.max)


def _read_aiff(path: Path, max_seconds: float) -> tuple[np.ndarray, int]:
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        import aifc
    try:
        with aifc.open(str(path), "rb") as f:
            ch, width, sr = f.getnchannels(), f.getsampwidth(), f.getframerate()
            raw = f.readframes(int(min(f.getnframes(), max_seconds * sr)))
    except (aifc.Error, EOFError) as e:
        raise AudioError(f"can't read that AIFF ({e})") from None
    if width == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        v = (b[:, 0].astype(np.int32) << 24 | b[:, 1].astype(np.int32) << 16
             | b[:, 2].astype(np.int32) << 8) >> 8
        x = v.astype(np.float32) / 8388608
    else:
        dt = {1: ">i1", 2: ">i2", 4: ">i4"}.get(width)
        if dt is None:
            raise AudioError("unsupported AIFF sample size")
        x = _to_float(np.frombuffer(raw, dt).astype(dt[1:]))
    return x.reshape(-1, ch), sr


def _ffmpeg(path: Path, max_seconds: float) -> tuple[np.ndarray, int]:
    exe = shutil.which("ffmpeg")
    if exe is None:
        raise AudioError(f"reading {path.suffix} files needs ffmpeg, which isn't installed "
                         "(WAV and AIFF work without it)")
    sr = 44100
    try:
        out = subprocess.run([exe, "-v", "error",  # noqa: S603 - fixed args, a real file "-t", str(max_seconds), "-i", str(path),
                              "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"],
                             capture_output=True, timeout=120, check=True).stdout
    except (subprocess.SubprocessError, OSError) as e:
        raise AudioError(f"ffmpeg couldn't decode it ({e})") from None
    return np.frombuffer(out, np.float32).reshape(-1, 2), sr


# --- loudness (ITU-R BS.1770-4) --------------------------------------------------------------
def _k_weighting(sr: int) -> list[tuple[np.ndarray, np.ndarray]]:
    """The two K-weighting biquads for any sample rate (high shelf, then high pass), from the
    analog prototypes in the standard via the bilinear transform."""
    out = []
    # stage 1: high shelf, +4 dB above ~1.5 kHz
    f0, g, q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    k = np.tan(np.pi * f0 / sr)
    vh = 10 ** (g / 20)
    vb = vh ** 0.4996667741545416
    a0 = 1 + k / q + k * k
    b = np.array([(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0,
                  (vh - vb * k / q + k * k) / a0])
    a = np.array([1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0])
    out.append((b, a))
    # stage 2: high pass ~38 Hz
    f0, q = 38.13547087602444, 0.5003270373238773
    k = np.tan(np.pi * f0 / sr)
    a0 = 1 + k / q + k * k
    out.append((np.array([1.0, -2.0, 1.0]),
                np.array([1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0])))
    return out


def lufs(x: np.ndarray, sr: int) -> float:
    from scipy.signal import lfilter

    y = x.astype(np.float64)
    for b, a in _k_weighting(sr):
        y = lfilter(b, a, y, axis=0)
    block, hop = int(0.4 * sr), int(0.1 * sr)
    if y.shape[0] < block:
        return float("-inf")
    starts = range(0, y.shape[0] - block + 1, hop)
    ms = np.array([np.mean(y[s:s + block] ** 2, axis=0).sum() for s in starts])
    with np.errstate(divide="ignore"):
        lk = -0.691 + 10 * np.log10(ms)
    keep = ms[lk > -70]
    if keep.size == 0:
        return float("-inf")
    rel = -0.691 + 10 * np.log10(keep.mean()) - 10
    keep2 = ms[(lk > -70) & (lk > rel)]
    return float(-0.691 + 10 * np.log10(keep2.mean())) if keep2.size else float("-inf")


def db(v: float) -> float:
    return float(20 * np.log10(v)) if v > 0 else float("-inf")


# --- tempo and key ---------------------------------------------------------------------------
def _stft_mag(mono: np.ndarray, sr: int, n: int = 2048, hop: int = 512) -> np.ndarray:
    if mono.size < n:
        mono = np.pad(mono, (0, n - mono.size))
    frames = 1 + (mono.size - n) // hop
    idx = np.arange(n)[None, :] + hop * np.arange(frames)[:, None]
    win = np.hanning(n).astype(np.float32)
    return np.abs(np.fft.rfft(mono[idx] * win, axis=1))


def tempo(mono: np.ndarray, sr: int) -> tuple[float, float, float | None]:
    """(bpm estimate, confidence 0-1, bpm of the second half or None)."""
    def one(sig: np.ndarray) -> tuple[float, float]:
        hop = 512
        mag = _stft_mag(sig, sr, 1024, hop)
        flux = np.maximum(0, np.diff(np.log1p(mag), axis=0)).sum(axis=1)
        if flux.size < 16:
            return 0.0, 0.0
        flux = flux - flux.mean()
        fps = sr / hop
        ac = np.correlate(flux, flux, "full")[flux.size - 1:]
        lo, hi = int(fps * 60 / 200), int(fps * 60 / 60)
        if hi >= ac.size or lo < 1:
            return 0.0, 0.0
        seg = ac[lo:hi]
        lag = lo + int(np.argmax(seg))
        bpm = 60 * fps / lag
        while bpm < 70:
            bpm *= 2
        while bpm > 180:
            bpm /= 2
        conf = float(np.clip((seg.max() - np.median(seg)) / (ac[0] + 1e-9) * 4, 0, 1))
        return round(bpm, 1), conf

    bpm, conf = one(mono)
    half = None
    if mono.size > sr * 20:
        b2, c2 = one(mono[mono.size // 2:])
        half = b2 if c2 > 0.05 else None
    return bpm, conf, half


MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def key_estimate(mono: np.ndarray, sr: int) -> tuple[str, float]:
    mag = _stft_mag(mono, sr, 4096, 2048)
    freqs = np.fft.rfftfreq(4096, 1 / sr)
    ok = (freqs > 55) & (freqs < 4200)
    pcs = (np.round(12 * np.log2(freqs[ok] / 440.0)) + 9) % 12
    energy = (mag[:, ok] ** 2).sum(axis=0)
    chroma = np.array([energy[pcs == i].sum() for i in range(12)])
    if chroma.sum() <= 0:
        return "unknown", 0.0
    chroma = chroma / chroma.sum()
    scores = []
    for tonic in range(12):
        for prof, name in ((MAJOR, "major"), (MINOR, "minor")):
            r = np.corrcoef(chroma, np.roll(prof, tonic))[0, 1]
            scores.append((float(r), f"{NAMES[tonic]} {name}"))
    scores.sort(reverse=True)
    conf = float(np.clip((scores[0][0] - scores[1][0]) * 5, 0, 1))
    return scores[0][1], conf


# --- the report ------------------------------------------------------------------------------
@dataclass
class Report:
    file: str
    seconds: float
    sample_rate: int
    channels: int
    peak_db: float
    true_peak_db: float
    clipped_runs: int
    dc_offset: float
    rms_db: float
    crest_db: float
    lufs: float
    plr_db: float
    correlation: float | None
    width: float | None
    bands: dict[str, float] = field(default_factory=dict)  # share of energy, percent
    silence_start: float = 0.0
    silence_end: float = 0.0
    bpm: float = 0.0
    bpm_confidence: float = 0.0
    bpm_second_half: float | None = None
    key: str = ""
    key_confidence: float = 0.0
    problems: list[str] = field(default_factory=list)

    def text(self) -> str:
        def f(v: float) -> str:
            return "-inf" if v == float("-inf") else f"{v:.1f}"
        chans = "stereo" if self.channels == 2 else f"{self.channels} ch"
        lines = [f"Analysis of {Path(self.file).name} ({self.seconds:.1f} s, "
                 f"{self.sample_rate} Hz, {chans}) - measured:",
                 f"- Loudness {f(self.lufs)} LUFS integrated; peak {f(self.peak_db)} dBFS, true "
                 f"peak {f(self.true_peak_db)} dBTP; peak-to-loudness {f(self.plr_db)} dB; "
                 f"crest {f(self.crest_db)} dB",
                 f"- Clipping: {self.clipped_runs} run(s) of 3+ full-scale samples"]
        if self.correlation is not None:
            lines.append(f"- Stereo: correlation {self.correlation:+.2f}, width "
                         f"{self.width:.2f} (side/mid energy)")
        lines.append("- Balance: " + ", ".join(f"{k} {v:.0f}%" for k, v in self.bands.items()))
        if self.silence_start > 0.05 or self.silence_end > 0.05:
            lines.append(f"- Silence: {self.silence_start:.2f} s at the start, "
                         f"{self.silence_end:.2f} s at the end")
        conf = lambda c: "high" if c > 0.6 else "medium" if c > 0.3 else "low"  # noqa: E731
        stab = ""
        if self.bpm_second_half:
            stab = (" (steady)" if abs(self.bpm_second_half - self.bpm) < 2
                    else f" (second half ~{self.bpm_second_half:g}: tempo changes?)")
        lines.append(f"- Tempo estimate ~{self.bpm:g} BPM, {conf(self.bpm_confidence)} "
                     f"confidence{stab}")
        lines.append(f"- Key estimate {self.key}, {conf(self.key_confidence)} confidence")
        lines.append("Possible issues: " + ("; ".join(self.problems) if self.problems
                                            else "none found by these measurements"))
        return "\n".join(lines)


def analyze(path: Path) -> Report:
    from scipy.signal import resample_poly

    x, sr = load(path)
    n, ch = x.shape
    mono = x.mean(axis=1)
    peak = float(np.max(np.abs(x)))
    tp = peak
    seg = x[: min(n, sr * 120)]
    with np.errstate(all="ignore"):
        over = resample_poly(seg, 4, 1, axis=0)
    tp = max(tp, float(np.max(np.abs(over))))
    full = np.abs(x) >= 0.999
    runs = 0
    for c in range(ch):
        d = np.diff(np.concatenate([[0], full[:, c].astype(np.int8), [0]]))
        starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
        runs += int(np.sum(ends - starts >= 3))
    rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2)))
    loud = lufs(x, sr)
    corr = width = None
    if ch >= 2:
        left, right = x[:, 0].astype(np.float64), x[:, 1].astype(np.float64)
        if np.std(left) > 1e-9 and np.std(right) > 1e-9:
            corr = float(np.corrcoef(left, right)[0, 1])
        mid, side = (left + right) / 2, (left - right) / 2
        width = float(np.sum(side ** 2) / (np.sum(mid ** 2) + 1e-12))
    # each channel's own energy (a mono sum would hide parts that cancel between channels)
    spec = (np.abs(np.fft.rfft(x[: min(n, sr * 60)].astype(np.float64), axis=0)) ** 2).sum(axis=1)
    freqs = np.fft.rfftfreq(min(n, sr * 60), 1 / sr)
    tot = spec[(freqs >= 20) & (freqs < 20000)].sum() + 1e-12
    bands = {name: float(100 * spec[(freqs >= lo) & (freqs < hi)].sum() / tot)
             for name, lo, hi in BANDS}
    loud_idx = np.where(np.abs(mono) > 10 ** (-60 / 20))[0]
    s0 = loud_idx[0] / sr if loud_idx.size else n / sr
    s1 = (n - 1 - loud_idx[-1]) / sr if loud_idx.size else 0.0
    bpm, bconf, half = tempo(mono, sr)
    key, kconf = key_estimate(mono, sr)
    r = Report(str(path), n / sr, sr, ch, db(peak), db(tp), runs,
               float(np.mean(mono)), db(rms), db(peak) - db(rms) if rms > 0 else 0.0, loud,
               db(tp) - loud if loud != float("-inf") else 0.0, corr, width, bands, s0, s1,
               bpm, bconf, half, key, kconf)
    r.problems = problems(r)
    return r


def problems(r: Report) -> list[str]:
    """Plain-language flags from the measurements (thresholds are rules of thumb)."""
    out = []
    if r.clipped_runs:
        out.append(f"clipping in {r.clipped_runs} place(s): lower the level before the limiter")
    if r.true_peak_db > -0.5:
        out.append(f"true peak {r.true_peak_db:.1f} dBTP: may distort when converted to MP3/"
                   "streaming; keep it at or below -1 dBTP")
    if r.lufs != float("-inf") and r.lufs > -7:
        out.append(f"very loud ({r.lufs:.1f} LUFS): likely squashed; streaming turns it down "
                   "anyway")
    if r.lufs != float("-inf") and r.lufs < -20:
        out.append(f"quiet ({r.lufs:.1f} LUFS) for a finished track")
    if r.plr_db and r.plr_db < 6:
        out.append(f"little dynamic range (peak-to-loudness {r.plr_db:.1f} dB)")
    if r.correlation is not None and r.correlation < 0:
        out.append(f"negative stereo correlation ({r.correlation:+.2f}): parts may cancel in "
                   "mono (phase)")
    if r.width is not None and r.width > 0.8:
        out.append("very wide stereo: check it in mono")
    if r.width is not None and r.channels == 2 and r.width < 0.005:
        out.append("stereo file but no stereo difference (mono)")
    if abs(r.dc_offset) > 0.01:
        out.append(f"DC offset {r.dc_offset:+.3f}: high-pass to remove it")
    low = r.bands.get("sub", 0) + r.bands.get("bass", 0)
    if low > 80:
        out.append(f"low end heavy ({low:.0f}% of the energy below 250 Hz): 808/kick may be "
                   "masking the rest")
    if r.bands.get("air", 0) + r.bands.get("high mids", 0) < 1:
        out.append("very little high end: may sound dull")
    if r.bands.get("low mids", 0) > 25:
        out.append("crowded low mids (250-500 Hz): can sound muddy")
    return out


def summary_dict(r: Report) -> dict[str, Any]:
    from dataclasses import asdict

    return asdict(r)

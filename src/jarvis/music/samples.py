"""The sound library: an index of the user's sample folders, searched by description.

Indexing only READS: files are never moved, copied, renamed or deleted. For each audio file it
keeps the path, type, size, duration/sample rate/channels (from the header), BPM and key found
in the name, an instrument category and tags from the file and folder names, and for short
WAV one-shots two measured features: brightness (spectral centroid) and length of the tail.

Search turns a description ("dark metallic atmospheric bell", "808 that slides", "soft
vintage electric piano") into category + tag + feature matches and ranks the files.
"""

from __future__ import annotations

import json
import os
import re
import time
import wave
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

AUDIO = (".wav", ".aif", ".aiff", ".flac", ".mp3", ".ogg")
MAX_FILES = 30_000
FEATURE_MAX_BYTES = 3_000_000   # measure brightness only for small one-shots

CATEGORIES: dict[str, tuple[str, ...]] = {
    "808": ("808", "sub bass", "subbass"),
    "kick": ("kick", "kik", "bd", "bassdrum"),
    "snare": ("snare", "snr", "sd"),
    "clap": ("clap", "clp"),
    "hi-hat": ("hihat", "hi hat", "hi-hat", "hat", "hh", "closed"),
    "open hat": ("open hat", "openhat", "oh"),
    "perc": ("perc", "percussion", "rim", "shaker", "tamb", "conga", "bongo", "tom", "cowbell"),
    "cymbal": ("crash", "ride", "cymbal"),
    "bass": ("bass", "reese"),
    "bell": ("bell", "bells", "chime", "glock", "mallet"),
    "piano": ("piano", "keys", "grand"),
    "electric piano": ("rhodes", "epiano", "e-piano", "wurli", "electric piano"),
    "pad": ("pad", "pads", "atmos", "atmosphere", "drone", "texture", "ambient"),
    "lead": ("lead", "synth lead"),
    "pluck": ("pluck", "plucks"),
    "guitar": ("guitar", "gtr"),
    "strings": ("string", "strings", "violin", "cello", "orchestra"),
    "brass": ("brass", "horn", "trumpet"),
    "choir": ("choir", "vox choir"),
    "vocal": ("vocal", "vox", "voice", "chop", "adlib"),
    "fx": ("fx", "riser", "sweep", "impact", "downlifter", "uplifter", "noise", "transition"),
    "loop": ("loop",),
}

# description words -> tags/features they mean
WORDS: dict[str, dict[str, Any]] = {
    "dark": {"tags": ("dark", "evil", "sinister", "horror", "night", "minor"), "bright": -1},
    "bright": {"tags": ("bright", "shiny", "airy"), "bright": 1},
    "warm": {"tags": ("warm", "analog", "analogue", "vintage", "tape"), "bright": -0.5},
    "metallic": {"tags": ("metal", "metallic", "bell", "industrial", "clang"), "bright": 0.5},
    "atmospheric": {"tags": ("atmos", "atmosphere", "ambient", "pad", "texture", "drone",
                             "space"), "long": 1},
    "hard": {"tags": ("hard", "punchy", "heavy", "loud", "slam", "knock", "hit")},
    "hitting": {"tags": ("hard", "punchy", "knock", "slam")},
    "punchy": {"tags": ("punchy", "punch", "knock")},
    "soft": {"tags": ("soft", "gentle", "smooth", "mellow"), "bright": -0.5},
    "vintage": {"tags": ("vintage", "retro", "old", "lofi", "lo-fi", "dusty", "tape", "vinyl")},
    "clean": {"tags": ("clean", "pure", "dry")},
    "slide": {"tags": ("slide", "glide", "sliding", "gliding")},
    "slides": {"tags": ("slide", "glide", "sliding", "gliding")},
    "long": {"long": 1}, "short": {"long": -1},
    "distorted": {"tags": ("distorted", "dist", "dirty", "saturated", "grit")},
    "analog": {"tags": ("analog", "analogue", "moog", "juno")},
    "lofi": {"tags": ("lofi", "lo-fi", "dusty", "vinyl")},
    "emotional": {"tags": ("emotional", "sad", "melancholy")},
}


@dataclass
class Sample:
    path: str
    name: str
    ext: str
    size: int
    category: str = ""
    tags: list[str] = field(default_factory=list)
    seconds: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    bpm: float | None = None
    key: str = ""
    brightness: float | None = None   # spectral centroid in Hz (measured)
    tail: float | None = None         # seconds above -40 dB (measured)


def words_of(text: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9#]+", text.lower()) if w]


def category_of(text: str, whole_words: bool = False) -> str:
    """File names glue words together ("Kick_Punchy", "HiHat01"), so parts of words count
    there; in what the user says only whole words count ("atmospheric" isn't a pad)."""
    low = " " + " ".join(words_of(text)) + " "
    best, score = "", 0
    for cat, keys in CATEGORIES.items():
        for k in keys:
            if f" {k} " in low or (not whole_words and len(k) > 3
                                   and k.replace(" ", "") in low.replace(" ", "")):
                s = len(k) + (5 if cat == "808" else 0)
                if s > score:
                    best, score = cat, s
    return best


_BPM = re.compile(r"(?<!\d)(\d{2,3})\s?bpm", re.I)
_KEY = re.compile(r"(?<![a-z])([A-G])(#|b|s|sharp|flat)?\s?(maj|min|m(?![a-z])|major|minor)"
                  r"?(?![a-z])", re.I)


def bpm_of(name: str) -> float | None:
    m = _BPM.search(name)
    return float(m.group(1)) if m and 50 <= int(m.group(1)) <= 220 else None


def key_of(name: str) -> str:
    stem = re.sub(r"\d{2,3}\s?bpm", " ", name, flags=re.I)
    for m in _KEY.finditer(stem):
        if not m.group(3) and not m.group(2):
            continue  # a bare letter is too likely to be part of a word/number
        acc = {"#": "#", "s": "#", "sharp": "#", "b": "b", "flat": "b"}.get(
            (m.group(2) or "").lower(), "")
        q = (m.group(3) or "").lower()
        mode = "minor" if q in ("m", "min", "minor") else "major"
        return f"{m.group(1).upper()}{acc} {mode}"
    return ""


def header_info(path: Path) -> tuple[float | None, int | None, int | None]:
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as w:
                return w.getnframes() / w.getframerate(), w.getframerate(), w.getnchannels()
        except (wave.Error, EOFError, OSError):
            pass  # e.g. 32-bit float WAV: scipy reads those in analysis
    return None, None, None


def measure(path: Path) -> tuple[float | None, float | None]:
    """Brightness (spectral centroid, Hz) and tail length of a short one-shot."""
    try:
        from jarvis.music.analysis import load

        x, sr = load(path, max_seconds=10)
    except Exception:  # noqa: BLE001 - a file we can't measure just has no features
        return None, None
    mono = x.mean(axis=1)
    spec = np.abs(np.fft.rfft(mono))
    freqs = np.fft.rfftfreq(mono.size, 1 / sr)
    centroid = float((spec * freqs).sum() / (spec.sum() + 1e-12))
    env = np.abs(mono)
    peak = env.max() if env.size else 0
    loud = np.where(env > peak * 0.01)[0] if peak > 0 else np.array([])
    tail = float(loud[-1] / sr) if loud.size else 0.0
    return round(centroid, 1), round(tail, 3)


def default_folders() -> list[Path]:
    home = Path.home()
    cands = [home / "Music", home / "Documents" / "Ableton" / "User Library",
             home / "Documents" / "Image-Line" / "FL Studio" / "Audio",
             home / "Documents" / "Splice", home / "Splice",
             Path("C:/ProgramData/Ableton"),
             Path("C:/Program Files/Image-Line/FL Studio 2024/Data/Patches/Packs"),
             Path("/Library/Application Support/Ableton"), home / "Music" / "Ableton"]
    return [p for p in cands if p.exists()]


class Library:
    def __init__(self, music_dir: Path) -> None:
        self.index_path = music_dir / "sample_index.json"
        self.folders_path = music_dir / "sample_folders.json"
        self.samples: list[Sample] = []
        self.indexed_at = ""
        self._loaded = False

    def folders(self) -> list[Path]:
        mine: list[str] = []
        try:
            mine = json.loads(self.folders_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        out = [Path(f) for f in mine if isinstance(f, str)] + default_folders()
        seen, uniq = set(), []
        for p in out:
            k = str(p).lower()
            if k not in seen and p.exists():
                seen.add(k)
                uniq.append(p)
        return uniq

    def add_folder(self, folder: Path) -> list[Path]:
        if not folder.is_dir():
            raise ValueError(f"{folder} isn't a folder")
        try:
            mine = json.loads(self.folders_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            mine = []
        if str(folder) not in mine:
            mine.append(str(folder))
        self.folders_path.parent.mkdir(parents=True, exist_ok=True)
        self.folders_path.write_text(json.dumps(mine, indent=1), encoding="utf-8")
        return self.folders()

    def load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        try:
            d = json.loads(self.index_path.read_text(encoding="utf-8"))
            self.samples = [Sample(**s) for s in d.get("samples", [])]
            self.indexed_at = str(d.get("at", ""))
        except (OSError, ValueError, TypeError):
            self.samples = []

    def index(self, measure_features: bool = True) -> str:
        """Rescans every folder (read-only) and saves the index."""
        found: list[Sample] = []
        folders = self.folders()
        for root in folders:
            for dirpath, _dirs, files in os.walk(root):
                for fn in files:
                    if len(found) >= MAX_FILES:
                        break
                    p = Path(dirpath) / fn
                    ext = p.suffix.lower()
                    if ext not in AUDIO:
                        continue
                    try:
                        size = p.stat().st_size
                    except OSError:
                        continue
                    rel = str(p.relative_to(root).parent)
                    text = f"{rel} {p.stem}"
                    secs, sr, ch = header_info(p)
                    s = Sample(str(p), p.stem, ext, size, category_of(f"{p.stem} {rel}"),
                               sorted(set(words_of(text)))[:40], secs, sr, ch, bpm_of(p.stem),
                               key_of(p.stem))
                    if measure_features and ext == ".wav" and size <= FEATURE_MAX_BYTES:
                        s.brightness, s.tail = measure(p)
                    found.append(s)
        self.samples, self.indexed_at = found, time.strftime("%Y-%m-%d %H:%M")
        self._loaded = True
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.index_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"at": self.indexed_at,
                                   "samples": [asdict(s) for s in found]}), encoding="utf-8")
        tmp.replace(self.index_path)
        cats: dict[str, int] = {}
        for s in found:
            cats[s.category or "other"] = cats.get(s.category or "other", 0) + 1
        top = ", ".join(f"{c} {n}" for c, n in sorted(cats.items(), key=lambda x: -x[1])[:10])
        where = "; ".join(str(f) for f in folders) or "no sample folders found"
        return f"Indexed {len(found)} sounds in {where}. {top}"

    def search(self, description: str, limit: int = 8,
               category: str = "") -> list[tuple[float, Sample, list[str]]]:
        self.load()
        ws = words_of(description)
        want_cat = category or category_of(description, whole_words=True)
        wanted_tags: set[str] = set()
        bright = long = 0.0
        for w in ws:
            d = WORDS.get(w)
            if d:
                wanted_tags |= set(d.get("tags", ()))
                bright += float(d.get("bright", 0))
                long += float(d.get("long", 0))
            elif len(w) > 2 and w not in ("the", "and", "for", "with", "that", "find", "me",
                                          "sound", "sample", "some", "something", "one", "better"):
                wanted_tags.add(w)
        brights = [s.brightness for s in self.samples if s.brightness]
        med = float(np.median(brights)) if brights else 2000.0
        out = []
        for s in self.samples:
            why: list[str] = []
            score = 0.0
            if want_cat:
                if s.category == want_cat:
                    score += 5
                    why.append(want_cat)
                elif want_cat in ("808", "bass") and s.category in ("808", "bass"):
                    score += 2
                else:
                    continue
            hit = wanted_tags & set(s.tags)
            if hit:
                score += 2 * len(hit)
                why.append("named " + "/".join(sorted(hit)))
            if bright and s.brightness:
                delta = (s.brightness - med) / med
                if (bright < 0 and delta < -0.2) or (bright > 0 and delta > 0.2):
                    score += 1.5
                    why.append("measured " + ("dark" if bright < 0 else "bright"))
            if long and s.tail is not None:
                if (long > 0 and s.tail > 1.5) or (long < 0 and s.tail < 0.4):
                    score += 1
                    why.append(f"{s.tail:.1f} s tail")
            if score > 0:
                out.append((score, s, why))
        out.sort(key=lambda t: (-t[0], t[1].name))
        return out[:limit]


def describe(s: Sample, why: list[str] | None = None) -> str:
    bits = [s.category or "sound"]
    if s.seconds is not None:
        bits.append(f"{s.seconds:.2f} s")
    if s.bpm:
        bits.append(f"{s.bpm:g} BPM")
    if s.key:
        bits.append(s.key)
    if s.brightness:
        bits.append(f"brightness {s.brightness:.0f} Hz")
    reason = f" - matched: {', '.join(why)}" if why else ""
    return f"{s.name}{s.ext} ({', '.join(bits)}){reason}\n   {s.path}"

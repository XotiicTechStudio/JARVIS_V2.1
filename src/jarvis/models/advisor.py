"""Model setup advisor: is Ollama installed/running, what can this machine run, and which
models to get, from tiny laptop models up to 600B+ models for servers.

The fit rule is a rule of thumb: a model runs fully on the GPU(s) when its file plus ~1.2 GB
(context cache + runtime) fits in 95% of the total VRAM (Ollama spreads a model over several
GPUs); otherwise Ollama splits it between GPU and CPU (works, much slower) as long as the rest
fits in about 60% of system RAM. "Smarts" (see catalog.py) is an estimate, not a benchmark.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import psutil

from jarvis.models.catalog import CatalogEntry

GB = 1024**3
GPU_OVERHEAD_GB = 1.2
DISK_SPARE_GB = 2.0
RAM_SHARE = 0.6


class Fit(StrEnum):
    GPU = "fits on GPU (fast)"
    SPLIT = "GPU + CPU (slower)"
    CPU = "CPU only (slow)"
    TOO_BIG = "too big for this PC"
    NO_DISK = "not enough disk space"
    UNKNOWN = "size not listed"


RUNNABLE = (Fit.GPU, Fit.SPLIT, Fit.CPU)
ORDER = {Fit.GPU: 0, Fit.SPLIT: 1, Fit.CPU: 2, Fit.NO_DISK: 3, Fit.UNKNOWN: 4, Fit.TOO_BIG: 5}


@dataclass(frozen=True)
class Hardware:
    gpu_name: str | None
    vram_gb: float | None  # total over all GPUs
    ram_gb: float
    models_dir: Path
    disk_free_gb: float | None
    gpu_count: int = 1
    custom: bool = False  # planning for another machine (e.g. a server)


@dataclass(frozen=True)
class Rated:
    model: CatalogEntry
    fit: Fit
    installed: bool
    hw_fit: Fit  # what the GPU/RAM allow, ignoring disk space


def find_ollama() -> Path | None:
    """ollama.exe on PATH or in its default per-user install folder."""
    found = shutil.which("ollama")
    if found:
        return Path(found)
    for fixed in ("/Applications/Ollama.app/Contents/Resources/ollama",
                  "/usr/local/bin/ollama", "/opt/homebrew/bin/ollama", "/usr/bin/ollama"):
        if os.name != "nt" and Path(fixed).exists():
            return Path(fixed)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        exe = Path(local) / "Programs" / "Ollama" / "ollama.exe"
        if exe.exists():
            return exe
    return None


def models_dir() -> Path:
    """Where Ollama stores models (OLLAMA_MODELS, else ~/.ollama/models)."""
    env = os.environ.get("OLLAMA_MODELS")
    return Path(env) if env else Path.home() / ".ollama" / "models"


def disk_free_gb(path: Path) -> float | None:
    probe = path
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    try:
        return psutil.disk_usage(str(probe)).free / GB
    except OSError:
        return None


def scan_hardware(gpus: list[tuple[str, int | None]]) -> Hardware:
    """gpus: (name, VRAM bytes) for each GPU from the metrics sampler (NVML)."""
    where = models_dir()
    vram = sum(v for _, v in gpus if v)
    names = sorted({n for n, _ in gpus})
    name = None
    if gpus:
        name = (f"{len(gpus)}x {names[0]}" if len(gpus) > 1 and len(names) == 1
                else " + ".join(names))
    return Hardware(name, vram / GB if vram else None, psutil.virtual_memory().total / GB,
                    where, disk_free_gb(where), max(1, len(gpus)))


def custom_hardware(base: Hardware, vram_gb: float, ram_gb: float) -> Hardware:
    """A machine described by the user (a bigger PC or a server running Ollama)."""
    return Hardware("custom GPU(s)" if vram_gb else None, vram_gb or None, ram_gb,
                    base.models_dir, None, 1, custom=True)


def rate(m: CatalogEntry, hw: Hardware, check_disk: bool = True) -> Fit:
    if m.size_gb is None:
        return Fit.UNKNOWN
    if (check_disk and hw.disk_free_gb is not None
            and m.size_gb > hw.disk_free_gb - DISK_SPARE_GB):
        return Fit.NO_DISK
    need = m.size_gb + GPU_OVERHEAD_GB
    vram = (hw.vram_gb or 0) * 0.95
    if vram and need <= vram:
        return Fit.GPU
    if need - vram <= hw.ram_gb * RAM_SHARE:
        return Fit.SPLIT if vram else Fit.CPU
    return Fit.TOO_BIG


def is_installed(name: str, installed: set[str]) -> bool:
    return name in installed or (":" not in name and f"{name}:latest" in installed)


def recommend(catalog: list[CatalogEntry], hw: Hardware, installed: set[str]) -> list[Rated]:
    """Every chat model rated for this hardware, smartest first (embedding models left out)."""
    rated = []
    for m in catalog:
        if m.kind == "embedding":
            continue
        hw_fit = rate(m, hw, check_disk=False)
        have = is_installed(m.name, installed)
        rated.append(Rated(m, hw_fit if have else rate(m, hw), have, hw_fit))  # no re-download
    return sorted(rated, key=lambda r: (r.model.smarts is None, -(r.model.smarts or 0),
                                        ORDER[r.hw_fit], r.model.name))


MAIN_KINDS = frozenset({"general", "reasoning", "vision"})


def best_pick(rated: list[Rated], kinds: frozenset[str] | str = MAIN_KINDS) -> Rated | None:
    """The smartest model of these kinds that runs fully on the GPU (else split, else CPU),
    preferring models that can use tools (JARVIS needs them to act). Disk space is ignored
    here; the caller warns when the disk is too full."""
    wanted = frozenset({kinds}) if isinstance(kinds, str) else kinds
    for fit in RUNNABLE:
        pool = [r for r in rated if r.hw_fit is fit and r.model.kind in wanted]
        if pool:
            return max(pool, key=lambda r: ("tools" in r.model.capabilities,
                                            r.model.smarts or 0, -(r.model.size_gb or 0)))
    return None

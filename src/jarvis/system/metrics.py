"""Real system metrics from psutil (CPU, RAM, disks, network, processes) and NVML (NVIDIA GPUs).

Nothing here is invented: a sensor that cannot be read is reported as None ("unavailable"),
never as a placeholder number. `MetricsSampler.sample()` blocks briefly, so call it off the UI
thread (SystemMonitor does that).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import psutil

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class GpuStats:
    index: int
    name: str
    util_percent: float | None
    mem_used: int | None
    mem_total: int | None
    temp_c: float | None
    power_w: float | None


@dataclass(frozen=True)
class DiskStats:
    mount: str
    used: int
    total: int

    @property
    def percent(self) -> float:
        return 100.0 * self.used / self.total if self.total else 0.0


@dataclass(frozen=True)
class ProcStats:
    pid: int
    name: str
    cpu_percent: float
    mem_bytes: int


@dataclass(frozen=True)
class Snapshot:
    ts: float
    cpu_percent: float
    cpu_per_core: tuple[float, ...]
    cpu_freq_mhz: float | None
    cpu_temp_c: float | None
    ram_used: int
    ram_total: int
    net_up_bps: float | None
    net_down_bps: float | None
    uptime_s: float
    disks: tuple[DiskStats, ...] = ()
    gpus: tuple[GpuStats, ...] = ()
    gpu_note: str = ""
    top_procs: tuple[ProcStats, ...] = field(default_factory=tuple)

    @property
    def ram_percent(self) -> float:
        return 100.0 * self.ram_used / self.ram_total if self.ram_total else 0.0


class _Nvml:
    """Lazy NVML wrapper. If the driver/library is missing, `note` explains why and GPUs are []."""

    def __init__(self) -> None:
        self.mod: Any = None
        self.note = ""
        try:
            import pynvml

            pynvml.nvmlInit()
            self.mod = pynvml
        except Exception as e:  # no NVIDIA driver, no GPU, library missing
            self.note = f"NVIDIA GPU data unavailable ({type(e).__name__})"
            log.info(self.note)

    def read(self) -> tuple[GpuStats, ...]:
        if self.mod is None:
            return ()
        nv = self.mod
        try:
            count = nv.nvmlDeviceGetCount()
        except Exception:
            return ()
        return tuple(self._device(i) for i in range(count))

    def _device(self, i: int) -> GpuStats:
        nv = self.mod
        h = nv.nvmlDeviceGetHandleByIndex(i)
        name = _try(lambda: nv.nvmlDeviceGetName(h)) or f"GPU {i}"
        util = _try(lambda: float(nv.nvmlDeviceGetUtilizationRates(h).gpu))
        mem = _try(lambda: nv.nvmlDeviceGetMemoryInfo(h))
        temp = _try(lambda: float(nv.nvmlDeviceGetTemperature(h, nv.NVML_TEMPERATURE_GPU)))
        power = _try(lambda: nv.nvmlDeviceGetPowerUsage(h) / 1000.0)
        return GpuStats(
            i, str(name), util,
            int(mem.used) if mem else None, int(mem.total) if mem else None, temp, power,
        )

    def close(self) -> None:
        if self.mod is not None:
            _try(self.mod.nvmlShutdown)
            self.mod = None


def _try(fn: Any) -> Any:
    try:
        return fn()
    except Exception:
        return None


def _cpu_temp() -> float | None:
    """psutil exposes CPU temperature on Linux only; on Windows it stays unavailable."""
    read = getattr(psutil, "sensors_temperatures", None)
    if read is None:
        return None
    temps = _try(read) or {}
    for key in ("coretemp", "k10temp", "cpu_thermal", "acpitz"):
        if temps.get(key):
            return float(temps[key][0].current)
    return None


class MetricsSampler:
    def __init__(self, top_n: int = 8, use_gpu: bool = True) -> None:
        self.top_n = top_n
        self._nvml = _Nvml() if use_gpu else None
        self._last_net: tuple[float, int, int] | None = None
        self._procs: dict[int, psutil.Process] = {}
        self._cores = psutil.cpu_count() or 1
        self._primed = False

    def sample(self) -> Snapshot:
        now = time.time()
        # The first reading measures over a short window; later ones since the last sample.
        per_core = tuple(psutil.cpu_percent(interval=None if self._primed else 0.3, percpu=True))
        self._primed = True
        cpu = sum(per_core) / len(per_core) if per_core else 0.0
        freq = _try(getattr(psutil, "cpu_freq", lambda: None))  # missing on some Macs
        vm = psutil.virtual_memory()
        up = down = None
        net = _try(psutil.net_io_counters)
        if net is not None:
            if self._last_net is not None:
                dt = max(now - self._last_net[0], 1e-3)
                up = max(0.0, (net.bytes_sent - self._last_net[1]) / dt)
                down = max(0.0, (net.bytes_recv - self._last_net[2]) / dt)
            self._last_net = (now, net.bytes_sent, net.bytes_recv)
        return Snapshot(
            ts=now,
            cpu_percent=cpu,
            cpu_per_core=per_core,
            cpu_freq_mhz=float(freq.current) if freq and freq.current else None,
            cpu_temp_c=_cpu_temp(),
            ram_used=int(vm.total - vm.available),
            ram_total=int(vm.total),
            net_up_bps=up,
            net_down_bps=down,
            uptime_s=now - psutil.boot_time(),
            disks=self._disks(),
            gpus=self._nvml.read() if self._nvml else (),
            gpu_note=self._nvml.note if self._nvml else "GPU sampling off",
            top_procs=self._top_procs(),
        )

    def _disks(self) -> tuple[DiskStats, ...]:
        out = []
        for part in _try(lambda: psutil.disk_partitions(all=False)) or []:
            if "cdrom" in part.opts or not part.fstype:
                continue
            usage = _try(lambda p=part: psutil.disk_usage(p.mountpoint))
            if usage is not None:
                out.append(DiskStats(part.mountpoint, int(usage.used), int(usage.total)))
        return tuple(out)

    def _top_procs(self) -> tuple[ProcStats, ...]:
        """CPU% per process needs two readings, so Process objects are kept between samples."""
        seen: dict[int, psutil.Process] = {}
        rows = []
        for p in psutil.process_iter(["name"]):
            proc = self._procs.get(p.pid, p)
            try:
                if p.pid == 0:  # Windows "System Idle Process": not a real load
                    continue
                cpu = proc.cpu_percent(None) / self._cores
                mem = proc.memory_info().rss
                name = p.info.get("name") or str(p.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
            seen[p.pid] = proc
            rows.append(ProcStats(p.pid, name, cpu, int(mem)))
        self._procs = seen
        rows.sort(key=lambda r: (r.cpu_percent, r.mem_bytes), reverse=True)
        return tuple(rows[: self.top_n])

    def close(self) -> None:
        if self._nvml is not None:
            self._nvml.close()


def human_bytes(n: float | None) -> str:
    if n is None:
        return "unavailable"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def human_duration(seconds: float) -> str:
    s = int(seconds)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, _ = divmod(s, 60)
    return f"{d}d {h}h {m}m" if d else f"{h}h {m}m"

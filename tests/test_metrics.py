import math

import psutil

from jarvis.core.event_bus import EventBus
from jarvis.core.presence import Presence, PresenceChanged
from jarvis.system.metrics import (
    DiskStats,
    GpuStats,
    MetricsSampler,
    Snapshot,
    human_bytes,
    human_duration,
)
from jarvis.system.monitor import MetricsUpdated, SystemMonitor, pressure_reason
from jarvis.ui.pages.home import HomePage
from jarvis.ui.pages.system import SystemPage
from jarvis.ui.widgets.meter import Meter


def snap(**kw) -> Snapshot:
    base = dict(ts=0.0, cpu_percent=12.0, cpu_per_core=(10.0, 14.0), cpu_freq_mhz=3600.0,
                cpu_temp_c=None, ram_used=8 * 2**30, ram_total=16 * 2**30,
                net_up_bps=1024.0, net_down_bps=None, uptime_s=3 * 3600 + 120)
    base.update(kw)
    return Snapshot(**base)


GPU = GpuStats(0, "Test GPU", 40.0, 2 * 2**30, 8 * 2**30, 61.0, 120.0)


def test_sampler_reads_real_values():
    s = MetricsSampler(use_gpu=False)
    first = s.sample()
    second = s.sample()
    assert 0 <= second.cpu_percent <= 100
    assert len(second.cpu_per_core) == psutil.cpu_count()
    assert second.ram_total == psutil.virtual_memory().total
    assert 0 < second.ram_percent <= 100
    assert first.net_up_bps is None  # no rate before two readings: never invented
    assert second.net_up_bps is not None and second.net_up_bps >= 0
    assert second.disks and all(d.total > 0 for d in second.disks)
    assert second.gpus == () and second.gpu_note == "GPU sampling off"
    assert len(second.top_procs) <= 8
    assert all(p.pid != 0 for p in second.top_procs)
    s.close()


def test_gpu_sampler_never_crashes():
    s = MetricsSampler()  # real NVML if present, otherwise an explanatory note
    out = s.sample()
    assert out.gpus or out.gpu_note
    for g in out.gpus:
        assert g.name
        assert g.util_percent is None or 0 <= g.util_percent <= 100
    s.close()


def test_formatting():
    assert human_bytes(None) == "unavailable"
    assert human_bytes(512) == "512 B"
    assert human_bytes(8 * 2**30) == "8.0 GB"
    assert human_duration(3 * 86400 + 7200 + 60) == "3d 2h 1m"
    assert DiskStats("C:\\", 50, 200).percent == 25.0


def test_pressure_reason():
    assert pressure_reason(snap()) is None
    assert pressure_reason(snap(ram_used=97 * 2**30, ram_total=100 * 2**30)) == "memory at 97%"
    hot = GpuStats(0, "Test GPU", 99.0, None, None, 88.0, None)
    assert pressure_reason(snap(gpus=(hot,))) == "Test GPU at 88 °C"


class FakeSampler:
    def __init__(self, snaps):
        self.snaps = list(snaps)
        self.closed = False

    def sample(self):
        return self.snaps.pop(0)

    def close(self):
        self.closed = True


async def test_monitor_publishes_and_warns():
    bus = EventBus()
    presence = Presence(bus)
    got, states = [], []
    bus.subscribe(MetricsUpdated, lambda e: _append(got, e))
    bus.subscribe(PresenceChanged, lambda e: _append(states, e.state))
    hot = snap(ram_used=99, ram_total=100)
    sampler = FakeSampler([snap(), hot, snap()])
    mon = SystemMonitor(bus, presence, history=2, sampler=sampler)  # type: ignore[arg-type]
    for _ in range(3):
        await mon.tick()
    assert len(got) == 3 and len(mon.history) == 2
    assert mon.latest is not None and mon.latest.ram_percent == 50
    assert states == ["warning", "idle"]  # raised on real pressure, cleared after
    await mon.stop()
    assert sampler.closed


async def _append(lst, item):
    lst.append(item)


def test_meter_unavailable_and_levels(qtbot):
    m = Meter("x")
    qtbot.addWidget(m)
    m.set_value(None)
    assert m.text == "unavailable" and m.bar.value() == 0
    m.set_value(95.0)
    assert m.text == "95%" and m.bar.property("state") == "bad"
    m.set_value(50.0, "4 GB")
    assert m.text == "4 GB" and m.bar.property("state") == "ok"


def test_system_page_shows_snapshot(qtbot):
    page = SystemPage(None)
    qtbot.addWidget(page)
    page.apply(snap(gpus=(GPU,), disks=(DiskStats("C:\\", 75, 100),)))
    assert page.cpu.text == "12%"
    assert "temperature unavailable" in page.cpu_info.text()  # Windows: honest, not faked
    assert page.gpu_name.text() == "Test GPU"
    assert page.vram.text == "2.0 GB / 8.0 GB"
    assert page.disk_meters["C:\\"].bar.property("state") == "ok"
    assert "↓ unavailable" in page.net_info.text()
    assert math.isclose(page.series["GPU"][-1], 40.0)


def test_system_page_without_gpu(qtbot):
    page = SystemPage(None)
    qtbot.addWidget(page)
    page.apply(snap(gpu_note="NVIDIA GPU data unavailable (NVMLError)"))
    assert page.gpu_name.text() == "NVIDIA GPU data unavailable (NVMLError)"
    assert page.gpu_util.text == "unavailable"
    assert math.isnan(page.series["GPU"][-1])


def test_home_tiles(qtbot):
    home = HomePage(None)
    qtbot.addWidget(home)
    assert home.meters["gpu"].text == "unavailable"  # before any reading
    home.apply_metrics(snap(gpus=(GPU,)))
    assert home.meters["cpu"].text == "12%"
    assert home.meters["gpu"].text == "40% · 61 °C"
    assert home.meters["ram"].text == "8.0 GB / 16.0 GB"

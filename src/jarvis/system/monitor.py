"""SystemMonitor: samples real metrics every few seconds off the UI thread, keeps a short
history for charts, publishes MetricsUpdated, and raises a presence WARNING on real
pressure (RAM or GPU temperature over a limit)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import deque
from dataclasses import dataclass

from jarvis.core.event_bus import Event, EventBus
from jarvis.core.presence import Presence, PresenceState
from jarvis.system.metrics import MetricsSampler, Snapshot

log = logging.getLogger(__name__)

RAM_WARN_PERCENT = 95.0
GPU_TEMP_WARN_C = 85.0


@dataclass(frozen=True, kw_only=True)
class MetricsUpdated(Event):
    snapshot: Snapshot


def pressure_reason(s: Snapshot) -> str | None:
    """The real reason JARVIS should look concerned, or None when the machine is fine."""
    if s.ram_percent >= RAM_WARN_PERCENT:
        return f"memory at {s.ram_percent:.0f}%"
    for g in s.gpus:
        if g.temp_c is not None and g.temp_c >= GPU_TEMP_WARN_C:
            return f"{g.name} at {g.temp_c:.0f} °C"
    return None


class SystemMonitor:
    def __init__(self, bus: EventBus, presence: Presence | None = None,
                 interval: float = 2.0, history: int = 90,
                 sampler: MetricsSampler | None = None) -> None:
        self.bus = bus
        self.presence = presence
        self.interval = interval
        self.sampler = sampler or MetricsSampler()
        self.history: deque[Snapshot] = deque(maxlen=history)
        self._task: asyncio.Task[None] | None = None

    @property
    def latest(self) -> Snapshot | None:
        return self.history[-1] if self.history else None

    async def tick(self) -> Snapshot:
        snap = await asyncio.to_thread(self.sampler.sample)
        self.history.append(snap)
        if self.presence is not None:
            reason = pressure_reason(snap)
            await self.presence.report("system", PresenceState.WARNING if reason else None,
                                       reason or "")
        await self.bus.publish(MetricsUpdated(snapshot=snap))
        return snap

    async def _run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:  # a bad sensor read must never kill the monitor
                log.exception("metrics sample failed")
            await asyncio.sleep(self.interval)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.get_running_loop().create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        self.sampler.close()

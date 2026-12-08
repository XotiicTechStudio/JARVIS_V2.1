"""JARVIS's visible state (reactor / hologram), derived only from real activity.

Each subsystem reports its own state under a source name ("voice", "llm", "approvals"...).
The shown state is the highest-priority one currently reported; IDLE when nothing is.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from jarvis.core.event_bus import Event, EventBus


class PresenceState(StrEnum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    WORKING = "working"
    DELEGATING = "delegating"
    WARNING = "warning"
    ERROR = "error"


PRIORITY: dict[PresenceState, int] = {
    PresenceState.IDLE: 0,
    PresenceState.WORKING: 1,
    PresenceState.DELEGATING: 2,
    PresenceState.THINKING: 3,
    PresenceState.LISTENING: 4,
    PresenceState.SPEAKING: 5,
    PresenceState.WARNING: 6,
    PresenceState.ERROR: 7,
}


@dataclass(frozen=True, kw_only=True)
class PresenceChanged(Event):
    state: str
    source: str
    reason: str


class Presence:
    def __init__(self, bus: EventBus) -> None:
        self._bus = bus
        self._reports: dict[str, tuple[PresenceState, str]] = {}
        self._current = PresenceState.IDLE
        self._current_source = ""
        self._current_reason = "nothing running"

    @property
    def current(self) -> PresenceState:
        return self._current

    @property
    def reason(self) -> str:
        return self._current_reason

    async def report(self, source: str, state: PresenceState | None, reason: str = "") -> None:
        """Set (or clear, with None) what `source` is doing."""
        if state is None or state is PresenceState.IDLE:
            self._reports.pop(source, None)
        else:
            self._reports[source] = (PresenceState(state), reason)
        await self._recompute()

    async def _recompute(self) -> None:
        if self._reports:
            source, (state, reason) = max(
                self._reports.items(), key=lambda kv: PRIORITY[kv[1][0]]
            )
        else:
            source, state, reason = "", PresenceState.IDLE, "nothing running"
        if (state, source, reason) == (self._current, self._current_source, self._current_reason):
            return
        self._current, self._current_source, self._current_reason = state, source, reason
        await self._bus.publish(PresenceChanged(state=state.value, source=source, reason=reason))

"""Exposes JARVIS's presence state to QML (reactor / hologram). Read-only from QML."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal

from jarvis.core.event_bus import EventBus
from jarvis.core.presence import Presence, PresenceChanged, PresenceState


class PresenceBridge(QObject):
    stateChanged = Signal()
    levelChanged = Signal()

    def __init__(
        self, presence: Presence | None = None, bus: EventBus | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._state = presence.current.value if presence else PresenceState.IDLE.value
        self._reason = presence.reason if presence else "core offline"
        self._level = 0.0
        self._unsubscribe = bus.subscribe(PresenceChanged, self._on_changed) if bus else None

    def _on_changed(self, event: PresenceChanged) -> None:
        self._set(event.state, event.reason)

    def _set(self, state: str, reason: str) -> None:
        if (state, reason) != (self._state, self._reason):
            self._state, self._reason = state, reason
            self.stateChanged.emit()

    def set_level(self, level: float) -> None:
        """Voice/audio level 0..1 (fed by the audio manager from M5)."""
        level = max(0.0, min(1.0, float(level)))
        if abs(level - self._level) > 1e-3:
            self._level = level
            self.levelChanged.emit()

    def preview(self, state: str) -> None:
        """Developer preview of a state (screenshots/tests only; not reachable from the UI)."""
        self._set(PresenceState(state).value, f"preview: {state}")

    def _get_state(self) -> str:
        return self._state

    def _get_reason(self) -> str:
        return self._reason

    def _get_level(self) -> float:
        return self._level

    state = Property(str, _get_state, notify=stateChanged)
    reason = Property(str, _get_reason, notify=stateChanged)
    level = Property(float, _get_level, notify=levelChanged)

    def close(self) -> None:
        if self._unsubscribe:
            self._unsubscribe()
            self._unsubscribe = None

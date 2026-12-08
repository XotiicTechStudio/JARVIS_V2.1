"""Events published by the core services."""

from __future__ import annotations

from dataclasses import dataclass

from jarvis.core.event_bus import Event


@dataclass(frozen=True, kw_only=True)
class AuditRecorded(Event):
    entry_id: int
    actor: str
    action: str
    outcome: str


@dataclass(frozen=True, kw_only=True)
class ApprovalRequested(Event):
    approval_id: str
    requester: str
    action: str
    risk: str
    summary: str


@dataclass(frozen=True, kw_only=True)
class ApprovalDecided(Event):
    approval_id: str
    status: str
    decided_by: str

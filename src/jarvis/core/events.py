"""Events published by the core services."""

from __future__ import annotations

from dataclasses import dataclass, field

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


@dataclass(frozen=True, kw_only=True)
class VisualDrawn(Event):
    """A card JARVIS drew beside his reply (the draw tool): a PNG every window can show."""

    kind: str
    title: str
    image: str       # data:image/png;base64,... at 2x
    w: float         # its size in points (the PNG is twice this)
    h: float
    say: str         # the line that goes with it
    secs: int        # how long it stays, from how much there is to read
    index: int       # which card of this drawing, from 0
    count: int
    keep: bool       # stays until closed
    base: str = ""   # the empty glass card (data URL): windows draw the marks onto it live
    strokes: list[list[float]] = field(default_factory=list)   # each mark's box, 0-1, in order

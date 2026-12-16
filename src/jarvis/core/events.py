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


@dataclass(frozen=True, kw_only=True)
class ScreenMarked(Event):
    """A mark JARVIS puts on the real screen (pointing): a ring, arrow or box round a rectangle in
    physical screen pixels. The same id again moves that mark (it follows its control)."""

    id: str
    x: int
    y: int
    w: int
    h: int
    label: str
    shape: str       # ring, arrow or box
    secs: int        # how long it stays
    step: int = 0    # in a guide: this step and how many there are
    steps: int = 0


@dataclass(frozen=True, kw_only=True)
class ScreenCleared(Event):
    """Take a mark off the screen (id), or every mark (id empty)."""

    id: str = ""

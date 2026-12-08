"""Who is doing something: the user (the only administrator), an agent, or the system itself."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
ActorKind = Literal["user", "agent", "system"]


@dataclass(frozen=True)
class Actor:
    kind: ActorKind
    id: str

    def __post_init__(self) -> None:
        if self.kind not in ("user", "agent", "system"):
            raise ValueError(f"unknown actor kind {self.kind!r}")
        if not _ID.match(self.id):
            raise ValueError(f"invalid actor id {self.id!r}")

    def __str__(self) -> str:
        return f"{self.kind}:{self.id}"

    @property
    def is_user(self) -> bool:
        return self.kind == "user"


USER = Actor("user", "owner")
SYSTEM = Actor("system", "core")


def agent(agent_id: str) -> Actor:
    return Actor("agent", agent_id)

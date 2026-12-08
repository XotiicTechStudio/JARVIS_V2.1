"""Central permission manager. Every tool call by an agent passes through `authorize()`.

Rules (enforced here in code, never in prompts):
- Agents may only use tools the USER granted them. Agents cannot grant anything.
- Risk levels: SAFE and MONITOR run (and are audited); ASK waits for the user's approval;
  BLOCK never runs.
- Tools tagged as sensitive (delete, install, settings, unknown code, messages, uploads,
  money, permissions) are always at least ASK, whatever their configured risk.
- Every decision is written to the audit log.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from jarvis.core.actors import Actor
from jarvis.core.approvals import ApprovalQueue, ApprovalStatus, NotAllowed
from jarvis.core.clock import utcnow
from jarvis.db.database import Database
from jarvis.db.models import AuditEntry, PermissionGrant
from jarvis.security.audit import AuditLog

_TOOL_NAME = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")


class Risk(IntEnum):
    SAFE = 0
    MONITOR = 1
    ASK = 2
    BLOCK = 3


class Tag(StrEnum):
    DESTRUCTIVE = "destructive"
    INSTALL = "install"
    SYSTEM_SETTINGS = "system_settings"
    UNKNOWN_CODE = "unknown_code"
    SEND_MESSAGE = "send_message"
    UPLOAD = "upload"
    FINANCIAL = "financial"
    PERMISSIONS = "permissions"


@dataclass(frozen=True)
class ToolSpec:
    name: str
    risk: Risk
    tags: frozenset[Tag] = field(default_factory=frozenset)
    description: str = ""

    @property
    def effective_risk(self) -> Risk:
        if self.tags and self.risk < Risk.ASK:
            return Risk.ASK
        return self.risk


@dataclass(frozen=True)
class Decision:
    allowed: bool
    risk: Risk
    reason: str
    approval_id: str | None = None


class PermissionDenied(Exception):
    def __init__(self, decision: Decision) -> None:
        super().__init__(decision.reason)
        self.decision = decision


class PermissionManager:
    def __init__(self, db: Database, audit: AuditLog, approvals: ApprovalQueue) -> None:
        self._db, self._audit, self._approvals = db, audit, approvals
        self._tools: dict[str, ToolSpec] = {}
        self._grants: set[tuple[str, str]] = set()

    # --- tools --------------------------------------------------------------------
    def register_tool(self, spec: ToolSpec) -> None:
        if not _TOOL_NAME.match(spec.name):
            raise ValueError(f"invalid tool name {spec.name!r}")
        if spec.name in self._tools:
            raise ValueError(f"tool {spec.name!r} is already registered")
        self._tools[spec.name] = spec

    def tool(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    # --- grants (user only) -------------------------------------------------------
    async def load(self) -> None:
        rows = await self._db.read(
            lambda s: s.execute(select(PermissionGrant.agent_id, PermissionGrant.tool)).all()
        )
        self._grants = {(a, t) for a, t in rows}

    def has_grant(self, agent_id: str, tool: str) -> bool:
        return (agent_id, tool) in self._grants

    async def _require_user(self, actor: Actor, action: str, details: dict[str, Any]) -> None:
        if not actor.is_user:
            await self._audit.record(actor, action, "denied",
                                     {**details, "reason": "only the user can change permissions"})
            raise NotAllowed("only the user can change permissions")

    async def grant(self, actor: Actor, agent_id: str, tool: str) -> None:
        details = {"agent": agent_id, "tool": tool}
        await self._require_user(actor, "permission.grant", details)
        if tool not in self._tools:
            raise KeyError(f"unknown tool {tool!r}")
        Actor("agent", agent_id)  # validates the id
        if self.has_grant(agent_id, tool):
            return

        def tx(s: Session) -> AuditEntry:
            s.add(PermissionGrant(agent_id=agent_id, tool=tool, granted_by=str(actor),
                                  granted_at=utcnow()))
            return AuditLog.append(s, actor, "permission.grant", "ok", details)

        entry = await self._db.write(tx)
        self._grants.add((agent_id, tool))
        await self._audit.notify(entry)

    async def revoke(self, actor: Actor, agent_id: str, tool: str) -> None:
        details = {"agent": agent_id, "tool": tool}
        await self._require_user(actor, "permission.revoke", details)

        def tx(s: Session) -> AuditEntry:
            s.execute(delete(PermissionGrant).where(
                PermissionGrant.agent_id == agent_id, PermissionGrant.tool == tool))
            return AuditLog.append(s, actor, "permission.revoke", "ok", details)

        entry = await self._db.write(tx)
        self._grants.discard((agent_id, tool))
        await self._audit.notify(entry)

    # --- checks -------------------------------------------------------------------
    async def authorize(
        self, actor: Actor, tool: str, summary: str, details: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Decision:
        details = details or {}
        decision = await self._decide(actor, tool, summary, details, timeout)
        await self._audit.record(
            actor, f"tool:{tool}", "allowed" if decision.allowed else "denied",
            {"summary": summary[:500], "reason": decision.reason, "risk": decision.risk.name,
             "approval_id": decision.approval_id, "args": details},
        )
        return decision

    async def require(
        self, actor: Actor, tool: str, summary: str, details: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Decision:
        decision = await self.authorize(actor, tool, summary, details, timeout)
        if not decision.allowed:
            raise PermissionDenied(decision)
        return decision

    async def _decide(
        self, actor: Actor, tool: str, summary: str, details: dict[str, Any],
        timeout: float | None,
    ) -> Decision:
        spec = self._tools.get(tool)
        if spec is None:
            return Decision(False, Risk.BLOCK, "unknown tool")
        risk = spec.effective_risk
        if risk is Risk.BLOCK:
            return Decision(False, risk, "tool is blocked")
        if actor.kind == "agent" and not self.has_grant(actor.id, tool):
            return Decision(False, risk, "agent has no grant for this tool")
        if risk < Risk.ASK:
            return Decision(True, risk, "allowed")
        if actor.is_user:
            return Decision(True, risk, "user acting directly")
        approval_id = await self._approvals.request(
            actor, tool, summary, details, risk=risk.name.lower(), timeout=timeout
        )
        status = await self._approvals.wait(approval_id, timeout)
        if status is ApprovalStatus.APPROVED:
            return Decision(True, risk, "approved by user", approval_id)
        return Decision(False, risk, f"approval {status.value}", approval_id)

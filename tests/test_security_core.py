"""M2.3: audit log, approval queue and permission manager rules from the brief."""

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from jarvis.core.actors import SYSTEM, USER, Actor, agent
from jarvis.core.approvals import ApprovalQueue, ApprovalStatus, NotAllowed
from jarvis.core.event_bus import Event, EventBus
from jarvis.core.events import ApprovalDecided, ApprovalRequested
from jarvis.core.permissions import (
    PermissionDenied,
    PermissionManager,
    Risk,
    Tag,
    ToolSpec,
)
from jarvis.db.database import Database
from jarvis.security.audit import AuditLog

JARVIS = agent("jarvis")
ATLAS = agent("atlas")


@pytest.fixture
async def core(tmp_path):
    db = Database(tmp_path / "jarvis.db")
    db.migrate()
    bus = EventBus()
    audit = AuditLog(db, bus)
    approvals = ApprovalQueue(db, audit, bus, default_timeout=5)
    perms = PermissionManager(db, audit, approvals)
    perms.register_tool(ToolSpec("system.info", Risk.SAFE))
    perms.register_tool(ToolSpec("files.search", Risk.MONITOR))
    perms.register_tool(ToolSpec("files.delete", Risk.SAFE, frozenset({Tag.DESTRUCTIVE})))
    perms.register_tool(ToolSpec("apps.install", Risk.ASK, frozenset({Tag.INSTALL})))
    perms.register_tool(ToolSpec("broker.order", Risk.BLOCK, frozenset({Tag.FINANCIAL})))
    await perms.load()
    yield db, bus, audit, approvals, perms
    db.close()


def _answer_next_request(bus, approvals, decider, approve):
    """Subscribe a 'user' who answers the next approval request."""
    async def on_request(e: ApprovalRequested) -> None:
        asyncio.get_running_loop().call_soon(
            lambda: asyncio.ensure_future(approvals.decide(decider, e.approval_id, approve))
        )
    return bus.subscribe(ApprovalRequested, on_request)


# --- actors -------------------------------------------------------------------------
@pytest.mark.parametrize("kind,ident", [("admin", "x"), ("agent", "Bad Name"), ("agent", "")])
def test_invalid_actors_rejected(kind, ident):
    with pytest.raises(ValueError):
        Actor(kind, ident)


# --- audit --------------------------------------------------------------------------
async def test_audit_chain_verifies_and_redacts(core):
    db, bus, audit, *_ = core
    seen = []
    bus.subscribe(Event, lambda e: seen.append(type(e).__name__))
    await audit.record(SYSTEM, "app.start", "info", {"version": "0.1.0"})
    secret = {"api_key": "sk-secret", "nested": {"token": 1}}
    await audit.record(USER, "settings.save", "ok", secret)
    result = await audit.verify()
    assert result.ok and result.entries == 2
    latest = (await audit.recent(1))[0]
    assert "sk-secret" not in latest.details and '"token": "***"' in latest.details
    assert seen == ["AuditRecorded", "AuditRecorded"]


async def test_audit_log_refuses_edits_and_deletes(core):
    db, _, audit, *_ = core
    await audit.record(SYSTEM, "app.start", "info")
    for sql in ("UPDATE audit_log SET outcome='x'", "DELETE FROM audit_log"):
        with pytest.raises(DatabaseError, match="append-only"):
            await db.write(lambda s, q=sql: s.execute(text(q)))


async def test_audit_tampering_is_detected(core):
    db, _, audit, *_ = core
    for i in range(3):
        await audit.record(SYSTEM, f"step{i}", "info")
    # An attacker with raw file access removes the trigger and edits a row:
    with db.engine.begin() as conn:
        conn.execute(text("DROP TRIGGER audit_log_no_update"))
        conn.execute(text("UPDATE audit_log SET outcome='allowed' WHERE id=2"))
    result = await audit.verify()
    assert not result.ok and result.first_bad_id == 2


# --- grants ---------------------------------------------------------------------------
async def test_agents_cannot_grant_themselves_permissions(core):
    _, _, audit, _, perms = core
    for who in (ATLAS, JARVIS, SYSTEM):
        with pytest.raises(NotAllowed):
            await perms.grant(who, "atlas", "files.search")
    assert not perms.has_grant("atlas", "files.search")
    denied = [e for e in await audit.recent(10) if e.outcome == "denied"]
    assert len(denied) == 3


async def test_user_grant_persists_and_revoke(core, tmp_path):
    db, _, audit, approvals, perms = core
    await perms.grant(USER, "atlas", "files.search")
    reloaded = PermissionManager(db, audit, approvals)
    await reloaded.load()
    assert reloaded.has_grant("atlas", "files.search")
    await perms.revoke(USER, "atlas", "files.search")
    assert not perms.has_grant("atlas", "files.search")
    with pytest.raises(KeyError):
        await perms.grant(USER, "atlas", "no.such_tool")


# --- authorize --------------------------------------------------------------------------
async def test_agent_without_grant_is_denied(core):
    *_, perms = core
    d = await perms.authorize(ATLAS, "system.info", "read system info")
    assert not d.allowed and "no grant" in d.reason


async def test_safe_and_monitor_tools_run_and_are_audited(core):
    _, _, audit, _, perms = core
    await perms.grant(USER, "atlas", "system.info")
    await perms.grant(USER, "atlas", "files.search")
    assert (await perms.authorize(ATLAS, "system.info", "cpu")).allowed
    assert (await perms.authorize(ATLAS, "files.search", "find *.py")).allowed
    actions = [e.action for e in await audit.recent(2)]
    assert actions == ["tool:files.search", "tool:system.info"]


async def test_blocked_and_unknown_tools_never_run(core):
    *_, perms = core
    await perms.grant(USER, "oracle", "broker.order")
    assert not (await perms.authorize(agent("oracle"), "broker.order", "buy")).allowed
    assert not (await perms.authorize(USER, "broker.order", "buy")).allowed  # even the user
    assert not (await perms.authorize(USER, "made.up", "x")).allowed


async def test_sensitive_tag_forces_approval_even_if_configured_safe(core):
    _, bus, _, approvals, perms = core
    assert perms.tool("files.delete").effective_risk is Risk.ASK
    await perms.grant(USER, "forge", "files.delete")
    _answer_next_request(bus, approvals, USER, approve=True)
    d = await perms.authorize(agent("forge"), "files.delete", "delete tmp.txt", {"path": "tmp.txt"})
    assert d.allowed and d.reason == "approved by user" and d.approval_id


async def test_user_rejection_denies(core):
    _, bus, _, approvals, perms = core
    await perms.grant(USER, "forge", "apps.install")
    _answer_next_request(bus, approvals, USER, approve=False)
    with pytest.raises(PermissionDenied, match="rejected"):
        await perms.require(agent("forge"), "apps.install", "install 7zip")


async def test_jarvis_cannot_approve_its_own_request(core):
    _, bus, _, approvals, perms = core
    await perms.grant(USER, "jarvis", "apps.install")
    attempts = []

    async def jarvis_tries(e: ApprovalRequested) -> None:
        try:
            await approvals.decide(JARVIS, e.approval_id, True)
        except NotAllowed:
            attempts.append("refused")

    bus.subscribe(ApprovalRequested, jarvis_tries)
    d = await perms.authorize(JARVIS, "apps.install", "install x", timeout=0.3)
    assert attempts == ["refused"]
    assert not d.allowed and d.reason == "approval expired"


async def test_user_acting_directly_skips_queue(core):
    _, bus, *_, perms = core
    requested = []
    bus.subscribe(ApprovalRequested, requested.append)
    assert (await perms.authorize(USER, "apps.install", "user clicked install")).allowed
    assert requested == []


# --- approval queue -------------------------------------------------------------------
async def test_decision_is_final_and_published(core):
    _, bus, _, approvals, _ = core
    decided = []
    bus.subscribe(ApprovalDecided, decided.append)
    aid = await approvals.request(ATLAS, "apps.install", "install x")
    assert [a.id for a in await approvals.pending()] == [aid]
    assert await approvals.decide(USER, aid, True) is ApprovalStatus.APPROVED
    with pytest.raises(ValueError, match="already approved"):
        await approvals.decide(USER, aid, False)
    assert await approvals.wait(aid) is ApprovalStatus.APPROVED
    assert decided[0].status == "approved" and await approvals.pending() == []


async def test_orphaned_requests_expire_on_restart(core):
    db, bus, audit, approvals, _ = core
    aid = await approvals.request(ATLAS, "apps.install", "install x")
    fresh = ApprovalQueue(db, audit, bus)  # simulates the next app start
    assert await fresh.expire_orphans() == 1
    assert await fresh.status(aid) is ApprovalStatus.EXPIRED
    assert (await audit.verify()).ok

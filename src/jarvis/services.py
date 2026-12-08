"""Builds and owns the core services. The UI gets this object; nothing else is global."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from jarvis import __version__
from jarvis.config.settings import Settings
from jarvis.core.actors import SYSTEM
from jarvis.core.approvals import ApprovalQueue
from jarvis.core.event_bus import EventBus
from jarvis.core.permissions import PermissionManager
from jarvis.db.database import Database
from jarvis.logging_setup import setup_logging
from jarvis.security.audit import AuditLog, VerifyResult

log = logging.getLogger(__name__)


@dataclass
class Services:
    settings: Settings
    bus: EventBus
    db: Database
    audit: AuditLog
    approvals: ApprovalQueue
    permissions: PermissionManager
    audit_check: VerifyResult


async def start_services(settings: Settings) -> Services:
    setup_logging(settings.log_dir, settings.log_level)
    log.info("JARVIS %s starting (data: %s)", __version__, settings.data_dir)
    db = Database(settings.db_path)
    await asyncio.to_thread(db.migrate)
    bus = EventBus()
    audit = AuditLog(db, bus)
    approvals = ApprovalQueue(db, audit, bus)
    permissions = PermissionManager(db, audit, approvals)
    await permissions.load()
    expired = await approvals.expire_orphans()
    check = await audit.verify()
    if not check.ok:
        log.error("AUDIT LOG CHAIN BROKEN at entry %s: the log was edited outside JARVIS",
                  check.first_bad_id)
    await audit.record(SYSTEM, "app.start", "info",
                       {"version": __version__, "expired_approvals": expired,
                        "audit_ok": check.ok})
    return Services(settings, bus, db, audit, approvals, permissions, check)


async def stop_services(services: Services) -> None:
    try:
        await services.audit.record(SYSTEM, "app.stop", "info")
    finally:
        services.db.close()
        log.info("JARVIS stopped")

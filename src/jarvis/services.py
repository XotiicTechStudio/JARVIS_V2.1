"""Builds and owns the core services. The UI gets this object; nothing else is global."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from jarvis import __version__
from jarvis.config.settings import Settings
from jarvis.core.actors import SYSTEM
from jarvis.core.approvals import ApprovalQueue
from jarvis.core.chat import ChatService
from jarvis.core.event_bus import EventBus
from jarvis.core.events import ApprovalDecided, ApprovalRequested
from jarvis.core.memory import MemoryService
from jarvis.core.notifications import Level, NotificationService
from jarvis.core.permissions import PermissionManager
from jarvis.core.prefs import Prefs
from jarvis.core.presence import Presence, PresenceState
from jarvis.db.database import Database
from jarvis.logging_setup import setup_logging
from jarvis.models.ollama import OllamaClient
from jarvis.models.router import ModelRouter
from jarvis.security.audit import AuditLog, VerifyResult
from jarvis.system.monitor import MetricsUpdated, SystemMonitor, pressure_reason

log = logging.getLogger(__name__)


@dataclass
class Services:
    settings: Settings
    bus: EventBus
    db: Database
    audit: AuditLog
    approvals: ApprovalQueue
    permissions: PermissionManager
    presence: Presence
    audit_check: VerifyResult
    monitor: SystemMonitor
    notifications: NotificationService
    prefs: Prefs
    models: ModelRouter
    chat: ChatService
    memory: MemoryService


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
    presence = Presence(bus)
    notifications = NotificationService(db, bus)
    if not check.ok:
        await notifications.notify(
            Level.CRITICAL, "Audit log was edited outside JARVIS",
            f"The hash chain breaks at entry {check.first_bad_id}. Check Activity Log.")
        await presence.report("audit", PresenceState.ERROR,
                              f"audit log edited outside JARVIS (entry {check.first_bad_id})")

    async def _approvals_changed(_e: ApprovalRequested | ApprovalDecided) -> None:
        n = len(await approvals.pending())
        plural = "s" if n != 1 else ""
        await presence.report("approvals", PresenceState.WARNING if n else None,
                              f"{n} approval{plural} waiting for you")

    async def _approval_alert(e: ApprovalRequested) -> None:
        await notifications.notify(Level.WARNING, "Approval needed",
                                   f"{e.requester} wants to: {e.summary}", "approvals")

    last_pressure: list[str | None] = [None]

    async def _pressure_alert(e: MetricsUpdated) -> None:
        reason = pressure_reason(e.snapshot)
        if reason and last_pressure[0] is None:  # only when pressure starts, not every tick
            await notifications.notify(Level.WARNING, "System under pressure",
                                       reason.capitalize(), "system:monitor")
        last_pressure[0] = reason

    bus.subscribe(ApprovalRequested, _approval_alert)
    bus.subscribe(MetricsUpdated, _pressure_alert)
    bus.subscribe(ApprovalRequested, _approvals_changed)
    bus.subscribe(ApprovalDecided, _approvals_changed)
    await audit.record(SYSTEM, "app.start", "info",
                       {"version": __version__, "expired_approvals": expired,
                        "audit_ok": check.ok})
    prefs = Prefs(db)
    models = ModelRouter(OllamaClient(settings.ollama_url), bus, prefs, audit,
                         settings.default_model, presence,
                         max_concurrent=settings.max_concurrent_inference)
    await models.load()  # never fails start-up: an offline Ollama is shown as a status
    models.start()
    memory = MemoryService(db, audit)
    chat = ChatService(db, models, audit, num_ctx=settings.num_ctx, memory=memory)
    monitor = SystemMonitor(bus, presence, interval=settings.metrics_interval)
    await monitor.tick()  # first real reading before the window opens
    monitor.start()
    return Services(settings, bus, db, audit, approvals, permissions, presence, check, monitor,
                    notifications, prefs, models, chat, memory)


async def stop_services(services: Services) -> None:
    try:
        await services.monitor.stop()
        await services.models.stop()
        await services.audit.record(SYSTEM, "app.stop", "info")
    finally:
        services.db.close()
        log.info("JARVIS stopped")

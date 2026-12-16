"""Builds and owns the core services. The UI gets this object; nothing else is global."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from jarvis import __version__
from jarvis.config.settings import Settings
from jarvis.core import people as people_tools
from jarvis.core.actors import SYSTEM
from jarvis.core.approvals import ApprovalQueue
from jarvis.core.chat import DISCORD_MODEL_PREF, ChatService
from jarvis.core.event_bus import EventBus
from jarvis.core.events import ApprovalDecided, ApprovalRequested
from jarvis.core.memory import MemoryService
from jarvis.core.notifications import Level, NotificationService
from jarvis.core.people import PeopleService
from jarvis.core.permissions import PermissionManager
from jarvis.core.prefs import Prefs
from jarvis.core.presence import Presence, PresenceState
from jarvis.db.database import Database
from jarvis.logging_setup import setup_logging
from jarvis.models.ollama import OllamaClient
from jarvis.models.router import ModelRouter
from jarvis.security.audit import AuditLog, VerifyResult
from jarvis.system.monitor import MetricsUpdated, SystemMonitor, pressure_reason
from jarvis.tools import code, control, pc, web
from jarvis.tools.base import ToolBox

log = logging.getLogger(__name__)
TIMER_SOURCE = "tool:timer"
REMINDER_SOURCE = "tool:reminder"
FOCUS_SOURCE = "tool:focus"
VISION_PREF = "models.vision"
VISION_MODEL = "gemma4:e4b"
CODER_PREF = "models.coder"
FULL_CONTROL = "pc.full_control"  # only the user can switch it (engine method, user actor)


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
    people: PeopleService
    tools: ToolBox | None = None
    timers: pc.Timers | None = None
    projects: Any = None  # core.projects.Projects: the project planner
    # the Discord brain: its own database file (discord.db), so Discord chats never mix with
    # yours; same persona and app knowledge, no access to your memory
    discord_chat: ChatService | None = None
    discord_db: Database | None = None
    # the eyes: (picture, question) -> what the vision model sees (screen tool, Discord pictures)
    describe: Callable[[bytes, str], Awaitable[str]] | None = None
    commitments: Any = None   # core.commitments.Commitments: saved reminders
    ringer: Any = None        # the task that rings them
    pictures: Any = None      # tools.images.Images: free pictures (make_image, Discord)
    learner: Any = None       # core.learning.Learner: learn mode (notes from the web)
    painter: Any = None       # screen.painter.Painter: drawing in Paint (Windows)


Progress = Callable[[str, str, bool], None]


def ollama_starter(url: str) -> Callable[[], bool] | None:
    """Starts the user's own installed Ollama when it's down (this PC only; never stops it)."""
    from urllib.parse import urlparse

    if os.environ.get("JARVIS_NO_OLLAMA_START") or urlparse(url).hostname not in (
            "localhost", "127.0.0.1", "::1"):
        return None

    def start() -> bool:
        from jarvis.models import advisor, launcher

        exe = advisor.find_ollama()
        if exe is None:
            return False
        launcher.start_ollama(exe)
        return True
    return start


async def start_services(settings: Settings, progress: Progress | None = None) -> Services:
    """Start everything. `progress(step, text, ok)` is told as each real step finishes (the
    boot screen shows it); it never changes what start-up does."""

    def step(key: str, text: str, ok: bool = True) -> None:
        if progress is not None:
            try:
                progress(key, text, ok)
            except Exception:  # a display problem must never stop start-up
                log.exception("start-up progress callback failed")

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
    step("core", "Core systems online")
    check = await audit.verify()
    step("audit", f"Audit chain verified ({check.entries} entries)" if check.ok
         else f"Audit chain broken at entry {check.first_bad_id}", check.ok)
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
    from jarvis.models.cloud import Cloud

    models.cloud = Cloud(settings.base_dir / ".env")
    models.starter = ollama_starter(settings.ollama_url)
    await models.load()  # never fails start-up: an offline Ollama is shown as a status
    if not models.status.online and models.starter is not None:
        # Ollama is installed but not running: start it and wait (about 5 s) so JARVIS is
        # ready when the window opens, instead of starting with "Ollama offline".
        step("ai", "Starting Ollama...")
        if not await models.wake():
            models.wake_task = asyncio.get_running_loop().create_task(models.wake())
    models.start()
    st = models.status
    step("ai", f"AI model {st.model} connected" if st.ready
         else f"AI model: {st.error or 'Ollama offline'}", st.ready)
    memory = MemoryService(db, audit)
    people = PeopleService(db, audit)
    remembered = await memory.count()
    step("memory", f"Memory loaded ({remembered} notes)")
    step("agents", "Agent network: no agents yet (M6)")
    monitor = SystemMonitor(bus, presence, interval=settings.metrics_interval)
    await monitor.tick()  # first real reading before the window opens
    monitor.start()
    toolbox = ToolBox(permissions)
    chat_gates: list[tuple[str, Any]] = []   # tools offered only when the talk calls for them

    async def timer_done(label: str) -> None:
        await notifications.notify(Level.INFO, "Timer done", label, source=TIMER_SOURCE)

    timers = pc.Timers(timer_done)
    from jarvis.core.commitments import Commitments
    from jarvis.tools import reminders as reminder_tools

    commitments = Commitments(db)

    async def ring(item: Any, late: bool) -> None:
        title = "Reminder (missed while JARVIS was off)" if late else (
            "Reminder" if item.kind == "reminder" else "Commitment due")
        await notifications.notify(Level.INFO, title, item.text, source=REMINDER_SOURCE)

    async def show_reminders(lines: list[str]) -> None:
        from jarvis.visuals import tool as card

        if lines:
            await card.draw({"kind": "list", "title": "Reminders", "lines": lines}, bus.publish)

    reminder_tools.install(toolbox, commitments, show_reminders)
    from jarvis.core.skills import Skills
    from jarvis.tools import skills as skill_tools

    skill_tools.install(toolbox, Skills(settings.data_dir / "skills"))
    chat_gates.append((skill_tools.PREFIX, skill_tools.TOPIC))
    from jarvis.core.focus import Focus
    from jarvis.tools import focus as focus_tools

    async def focus_say(text: str) -> None:   # spoken by the engine, shown as a notification
        await notifications.notify(Level.INFO, "Focus", text, source=FOCUS_SOURCE)

    focus_tools.install(toolbox, Focus(focus_say))
    chat_gates.append((focus_tools.PREFIX, focus_tools.TOPIC))
    chat_gates.append((reminder_tools.PREFIX, reminder_tools.TOPIC))
    ringer = asyncio.ensure_future(commitments.run(ring))
    pc.install(toolbox, monitor, timers)

    async def full_control() -> bool:
        return bool(await prefs.get(FULL_CONTROL, False))

    async def describe(png: bytes, question: str) -> str:
        """The eyes: the vision model (gemma4 by default) looks at a screenshot."""
        import base64

        use = str(await prefs.get(VISION_PREF, VISION_MODEL))
        if not models.installed(use):
            return f"(no vision model: {use} is not installed)"
        out = []
        async for c in models.chat([{"role": "user", "content": question,
                                     "images": [base64.b64encode(png).decode()]}],
                                   model=use, source="vision", options={"num_ctx": 8192}):
            out.append(c.content)
        return "".join(out)

    # keyboard/mouse/screen: Windows API, macOS CoreGraphics, Linux xdotool (tools/desk_unix)
    control.install(toolbox, full_control, settings.files_dir, describe=describe)
    if sys.platform == "win32":   # the overlay that draws the marks is in the Windows app
        from jarvis.screen import tool as screen_tools
        from jarvis.screen.pointing import Pointer

        screen_tools.install(toolbox, Pointer(bus.publish), full_control, describe,
                             control.make_desktop())
        chat_gates.append((screen_tools.PREFIX, screen_tools.TOPIC))

    async def generate(system: str, prompt: str) -> str:
        """The coding brain (qwen2.5-coder when installed, else the main model)."""
        want = str(await prefs.get(CODER_PREF, code.CODER_MODEL))
        use = want if models.installed(want) else None
        out = []
        async for c in models.chat([{"role": "system", "content": system},
                                    {"role": "user", "content": prompt}],
                                   model=use, source="coder",
                                   options={"num_ctx": 16384, "temperature": 0.2}):
            out.append(c.content)
        return "".join(out)

    code.install(toolbox, generate, settings.code_dir)
    web.install(toolbox)
    people_tools.install(toolbox, people)
    from jarvis.tools import apps as app_tools

    async def app_search(q: str) -> str:  # one app looked up, only when the user asks
        return str(await toolbox.tools["web_search"].run({"query": q}))

    app_tools.install(toolbox, app_tools.AppKnowledge(settings.data_dir, app_search))
    from jarvis.tools import everyday

    everyday.install(toolbox)
    from jarvis.tools import worlds as world_tools

    world_tools.install(toolbox)  # Stock World (NEXORA): read-only results, market hours, open it
    from jarvis.visuals import tool as visual_tools

    visual_tools.install(toolbox, bus.publish)  # cards beside his reply (Roamies' draw tool)
    from jarvis.music import tools as music_tools

    music_tools.install(toolbox, settings.files_dir / "Music")
    music_gate = (music_tools.PREFIX, music_tools.TOPIC)
    from jarvis.core.memory import install_tools as memory_tools
    from jarvis.core.projects import Projects, summary_text

    async def think(system: str, prompt: str) -> str:
        """The main brain (local or cloud) for planning: low temperature, room to write."""
        out = []
        async for c in models.chat([{"role": "system", "content": system},
                                    {"role": "user", "content": prompt}],
                                   source="planner",
                                   options={"num_ctx": settings.num_ctx, "temperature": 0.3}):
            out.append(c.content)
        return "".join(out)

    projects = Projects(settings.files_dir / "Projects", think)

    if sys.platform == "win32":   # using the PC step by step: look, decide, act, check
        from jarvis.screen import autopilot
        from jarvis.screen.pointing import Pointer as _Pointer
        from jarvis.screen.pointing import read_window

        _ptr = _Pointer(bus.publish)

        async def _mark(rect: Any, label: str) -> None:
            await _ptr.mark(rect, label, "ring", 2)

        async def pc_think(system: str, prompt: str) -> str:
            """The brain already loaded for chat (no second model on the graphics card)."""
            out = []
            async for c in models.chat([{"role": "system", "content": system},
                                        {"role": "user", "content": prompt}],
                                       model=await chat.brain(), source="pc",
                                       options={"num_ctx": settings.num_ctx,
                                                "temperature": 0.2}):
                out.append(c.content)
            return "".join(out)

        autopilot.install(toolbox, full_control, control.make_desktop(), pc_think, read_window,
                          _mark, describe)
        chat_gates.append((autopilot.PREFIX, autopilot.TOPIC))

    async def plan_tool(a: dict[str, Any]) -> str:
        try:
            return summary_text(await projects.plan(str(a["idea"]), str(a.get("research") or "")))
        except ValueError as e:
            return f"Couldn't plan it: {e}"

    from jarvis.core.permissions import Risk as _Risk
    from jarvis.tools.base import Param as _Param
    from jarvis.tools.base import Tool as _Tool

    toolbox.add(_Tool("plan_project", "Plan a project the user wants to build or do: goals, steps "
                      "with time estimates, parts and materials, tools and risks. Saved on the "
                      "Projects page with a checklist. Search the web first when facts matter "
                      "and pass what you found as research.", _Risk.SAFE, plan_tool,
                      {"idea": _Param("string", "The project, in the user's words", max_len=2000),
                       "research": _Param("string", "Notes from web research (optional)",
                                          max_len=6000)},
                      ("idea",), summary=lambda a: f"Plan: {str(a.get('idea'))[:60]}"))

    memory_tools(toolbox, memory)
    chat = ChatService(db, models, audit, num_ctx=settings.num_ctx, memory=memory, tools=toolbox,
                       people=people)
    chat.gates.append(music_gate)
    chat.gates.append((visual_tools.PREFIX, visual_tools.TOPIC))
    from jarvis.tools import images as image_tools

    pictures = image_tools.Images(settings.files_dir / "Images")
    image_tools.install(toolbox, pictures, bus.publish)
    the_painter = None
    if sys.platform == "win32":   # drawing in Paint with the mouse
        from jarvis.screen import autopilot as _ap
        from jarvis.screen import painter
        from jarvis.screen.pointing import read_window as _read

        async def line_art(prompt: str) -> bytes:
            return (await pictures.make(prompt, "square", enhance=False))[1]

        the_painter = painter.Painter(control.make_desktop(), line_art, _read, _ap.esc_down)
        painter.install(toolbox, full_control, the_painter)
        chat_gates.append((painter.PREFIX, painter.TOPIC))
    chat.gates.append((image_tools.PREFIX, image_tools.TOPIC))
    from jarvis.tools import modeling as model_tools

    model_tools.install(toolbox, settings.files_dir / "3D Models", bus.publish,
                        desk=control.make_desktop() if sys.platform == "win32" else None)
    chat.gates.append((model_tools.PREFIX, model_tools.TOPIC))
    chat.gates.extend(chat_gates)
    discord_db = Database(settings.data_dir / "discord.db")
    await asyncio.to_thread(discord_db.migrate)
    discord_chat = ChatService(discord_db, models, audit, num_ctx=settings.num_ctx,
                               tools=toolbox)
    discord_chat.model_pref = DISCORD_MODEL_PREF
    step("monitor", "System monitor live")
    problems = (not check.ok) + (not st.ready)
    step("health", "Health checks passed" if not problems
         else f"Health checks: {problems} warning{'s' if problems > 1 else ''}", not problems)
    from jarvis.core.learning import Learner

    async def study_think(system: str, prompt: str) -> str:
        """Learn mode thinks with the brain already loaded for chat (no model swapping)."""
        out = []
        async for c in models.chat([{"role": "system", "content": system},
                                    {"role": "user", "content": prompt}],
                                   model=await chat.brain(), source="learn",
                                   options={"num_ctx": settings.num_ctx, "temperature": 0.4}):
            out.append(c.content)
        return "".join(out)

    async def study_search(q: str) -> str:
        return str(await toolbox.tools["web_search"].run({"query": q}))

    async def study_read(url: str) -> str:
        return str(await toolbox.tools["read_webpage"].run({"url": url}))

    learner = Learner(settings.files_dir / "Knowledge", study_think, study_search, study_read)

    async def knowledge(a: dict[str, Any]) -> str:
        found = await asyncio.to_thread(learner.find, str(a["query"]))
        if not found:
            return "Nothing in your learned notes about that."
        return "From your learned notes:\n\n" + "\n\n".join(
            f"({n.topic}) {text}" for n, text in found)

    toolbox.add(_Tool("knowledge_search", "Look through the notes you made in learn mode "
                      "(3D modelling, printing, drawing, image prompts and more) before "
                      "answering a how-to question in those areas.", _Risk.SAFE, knowledge,
                      {"query": _Param("string", "What to look up", max_len=200)}, ("query",),
                      summary=lambda a: f"Notes: {str(a.get('query'))[:60]}"))
    chat.knowledge = learner.find
    from jarvis.making.references import References

    chat.reference = References(study_search).note   # real sizes before 3D models
    discord_chat.knowledge = learner.find   # the Discord brain knows what he learned too
    return Services(settings, bus, db, audit, approvals, permissions, presence, check, monitor,
                    notifications, prefs, models, chat, memory, people, toolbox, timers,
                    projects, discord_chat, discord_db, describe, commitments, ringer, pictures,
                    learner, the_painter)


async def stop_services(services: Services) -> None:
    try:
        if services.timers is not None:
            services.timers.cancel_all()
        if services.ringer is not None:
            services.ringer.cancel()
        if services.models.wake_task is not None:
            services.models.wake_task.cancel()   # stops waiting; Ollama itself keeps running
        if services.learner is not None:
            with contextlib.suppress(Exception):
                await services.learner.stop("JARVIS closed")
        await services.monitor.stop()
        # free the graphics card when JARVIS closes: his brains otherwise stay loaded in
        # Ollama for KEEP_ALIVE (30 min) and slow the PC down after he's gone
        r = services.models
        own = {m for m in (r.model, r.fun_model,
                           str(await services.prefs.get(VISION_PREF, VISION_MODEL) or ""),
                           str(await services.prefs.get(CODER_PREF, code.CODER_MODEL) or "")) if m}
        with contextlib.suppress(Exception):
            await asyncio.wait_for(r.unload(own), 5)
        await services.models.stop()
        await services.audit.record(SYSTEM, "app.stop", "info")
    finally:
        services.db.close()
        if services.discord_db is not None:
            services.discord_db.close()
        log.info("JARVIS stopped")

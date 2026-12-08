"""The app's sections (from the brief) and the milestone that brings each one to life."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    group: str
    milestone: str
    blurb: str


SECTIONS: tuple[Section, ...] = (
    Section("home", "HOME", "COMMAND", "M3", "Reactor, live system status and recent activity."),
    Section("chat", "JARVIS CHAT", "COMMAND", "M4", "Talk to JARVIS by text or voice."),
    Section("approvals", "APPROVALS", "COMMAND", "M3",
            "Sensitive actions waiting for your yes or no."),
    Section("agents", "AGENT HQ", "WORKFORCE", "M6", "Your agents, their tasks and messages."),
    Section("economy", "AGENT ECONOMY", "WORKFORCE", "M6",
            "J-COINS wallets, ledger and leaderboards (simulated credits)."),
    Section("tasks", "TASK MANAGER", "WORKFORCE", "M6", "Every task, its status and its log."),
    Section("research", "RESEARCH CENTER", "WORKFORCE", "M6",
            "Research requests and reports with real sources."),
    Section("bots", "BOT LAB", "LABS", "M7", "Create, run and monitor Python bots."),
    Section("stocks", "STOCK LAB", "LABS", "M8",
            "Backtests and paper trading. Simulated only, never real money."),
    Section("automations", "AUTOMATIONS", "LABS", "M7", "Schedules for agents, bots and reports."),
    Section("system", "SYSTEM MONITOR", "SYSTEM", "M3", "CPU, GPU, memory, disks and processes."),
    Section("files", "FILE MANAGER", "SYSTEM", "after v1",
            "Search and organise files with approvals."),
    Section("memory", "MEMORY", "SYSTEM", "M4", "What JARVIS remembers, searchable and editable."),
    Section("activity", "ACTIVITY LOG", "SYSTEM", "M3",
            "The audit trail of everything that happened."),
    Section("settings", "SETTINGS", "SYSTEM", "M4", "Models, voice, limits and permissions."),
)

BY_KEY = {s.key: s for s in SECTIONS}

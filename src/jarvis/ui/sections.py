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
    Section("home", "Home", "COMMAND", "M3", "Reactor, live system status and recent activity."),
    Section("chat", "Chat", "COMMAND", "M4", "Talk to JARVIS by text or voice."),
    Section("approvals", "Approvals", "COMMAND", "M3",
            "Sensitive actions waiting for your yes or no."),
    Section("agents", "Agent HQ", "WORKFORCE", "M6", "Your agents, their tasks and messages."),
    Section("economy", "Economy", "WORKFORCE", "M6",
            "J-COINS wallets, ledger and leaderboards (simulated credits)."),
    Section("tasks", "Tasks", "WORKFORCE", "M6", "Every task, its status and its log."),
    Section("research", "Research", "WORKFORCE", "M6",
            "Research requests and reports with real sources."),
    Section("bots", "Bot Lab", "LABS", "M7", "Create, run and monitor Python bots."),
    Section("stocks", "Stock Lab", "LABS", "M8",
            "Backtests and paper trading. Simulated only, never real money."),
    Section("automations", "Automations", "LABS", "M7", "Schedules for agents, bots and reports."),
    Section("system", "System Monitor", "SYSTEM", "M3", "CPU, GPU, memory, disks and processes."),
    Section("files", "Files", "SYSTEM", "after v1",
            "Search and organise files with approvals."),
    Section("memory", "Memory", "SYSTEM", "M4", "What JARVIS remembers, searchable and editable."),
    Section("activity", "Activity Log", "SYSTEM", "M3",
            "The audit trail of everything that happened."),
    Section("settings", "Settings", "SYSTEM", "M4", "Models, voice, limits and permissions."),
)

BY_KEY = {s.key: s for s in SECTIONS}

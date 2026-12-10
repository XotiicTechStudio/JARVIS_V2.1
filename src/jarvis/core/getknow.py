"""Getting to know you: on a brand-new install JARVIS interviews the user (a few personal
questions, one at a time) and saves what he learns to memory. Runs once per install, never
after an update: an install that already has chats or memories is an update."""

from __future__ import annotations

from typing import Any

PREF = "getknow"  # {"seen": bool, "active": bool, "step": int, "cid": int | None}

QUESTIONS = (
    "To start, what should I call you, and is there a nickname or online name you go by?",
    "How old are you, and when is your birthday, so I never miss it?",
    "Where in the world are you? Just the city or area is fine, it helps with weather and time.",
    "What do you do day to day: school, work, or something else?",
    "What are you building or working on at the moment?",
    "Which games do you play the most?",
    "What music, shows or YouTubers are you into?",
    "Who are the important people in your life I should know about? Friends, family, pets?",
    "What are you aiming for right now, a goal you'd like my help with?",
    "Last one: how do you like me to talk? Short and to the point, chatty, funny, or brutally "
    "honest?",
)
DONE = ("That's everything, sir. I've saved it all to memory: you can see it, or tell me to "
        "forget any of it, on the Memory page.")


class Interview:
    """The interview's state, kept in prefs so a restart carries on where it stopped."""

    def __init__(self, prefs: Any) -> None:
        self.prefs = prefs
        self.state: dict[str, Any] = {}

    async def load(self) -> None:
        s = await self.prefs.get(PREF, None)
        self.state = s if isinstance(s, dict) else {}

    async def _save(self) -> None:
        await self.prefs.set(PREF, self.state)

    async def first_run(self, fresh: bool) -> None:
        """Called at every start. Only the very first start of a fresh install begins it."""
        await self.load()
        if self.state.get("seen"):
            return
        self.state = {"seen": True, "active": fresh, "step": 0, "cid": None}
        await self._save()

    async def restart(self) -> None:
        """Ask the questions again (used when the user wipes his memory)."""
        self.state = {"seen": True, "active": True, "step": 0, "cid": None}
        await self._save()

    @property
    def active(self) -> bool:
        return bool(self.state.get("active")) and self.step < len(QUESTIONS)

    @property
    def step(self) -> int:
        return int(self.state.get("step") or 0)

    @property
    def cid(self) -> int | None:
        c = self.state.get("cid")
        return int(c) if isinstance(c, int) else None

    async def set_cid(self, cid: int) -> None:
        self.state["cid"] = cid
        await self._save()

    def current(self) -> str | None:
        return QUESTIONS[self.step] if self.active else None

    def next_after_current(self) -> str:
        i = self.step + 1
        return QUESTIONS[i] if i < len(QUESTIONS) else DONE

    async def advance(self) -> None:
        self.state["step"] = self.step + 1
        if self.step >= len(QUESTIONS):
            self.state["active"] = False
        await self._save()

    async def stop(self) -> None:
        self.state["active"] = False
        await self._save()

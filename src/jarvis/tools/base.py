"""Tool definitions, argument checks and the permission-checked call path."""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from jarvis.core.actors import Actor
from jarvis.core.permissions import PermissionManager, Risk, Tag, ToolSpec

log = logging.getLogger(__name__)

# JARVIS acting on a request from chat or voice. Not the user: anything at ASK level needs the
# user's click in Approvals, and JARVIS cannot approve its own requests.
JARVIS = Actor("system", "jarvis")
APPROVAL_TIMEOUT = 120.0

Runner = Callable[[dict[str, Any]], Awaitable[str]]


@dataclass(frozen=True)
class Param:
    type: str                      # "string" | "integer" | "number" | "array" | "object"
    description: str
    enum: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    max_len: int = 300             # characters; for an array or object, of its JSON
    # an array's or object's own JSON schema (items, properties ...): the tool checks the rest
    extra: dict[str, Any] | None = field(default=None, hash=False, compare=False)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    risk: Risk
    run: Runner
    params: dict[str, Param] = field(default_factory=dict)
    required: tuple[str, ...] = ()
    tags: frozenset[Tag] = frozenset()
    summary: Callable[[dict[str, Any]], str] | None = None  # shown in Approvals

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.risk, self.tags, self.description)

    def schema(self) -> dict[str, Any]:
        props: dict[str, Any] = {}
        for k, p in self.params.items():
            d: dict[str, Any] = {"type": p.type, "description": p.description}
            if p.extra and p.type in ("array", "object"):
                d.update(p.extra)
            if p.enum:
                d["enum"] = list(p.enum)
            props[k] = d
        return {"type": "function", "function": {
            "name": self.name, "description": self.description,
            "parameters": {"type": "object", "properties": props,
                           "required": list(self.required)}}}

    def check(self, args: dict[str, Any]) -> dict[str, Any]:
        """Validates and cleans the model's arguments. Raises ValueError with a plain reason."""
        out: dict[str, Any] = {}
        for k in self.required:
            if args.get(k) in (None, ""):
                raise ValueError(f"missing '{k}'")
        for k, p in self.params.items():
            if k not in args or args[k] in (None, ""):
                continue
            v = args[k]
            if p.type in ("array", "object"):
                # models also send these as JSON text: the tool reads that itself
                want = list if p.type == "array" else dict
                if not isinstance(v, (want, str)):
                    raise ValueError(f"'{k}' must be {'a list' if want is list else 'an object'}")
                if len(v if isinstance(v, str) else json.dumps(v, default=str)) > p.max_len:
                    raise ValueError(f"'{k}' is too long")
                out[k] = v
                continue
            if p.type == "string":
                v = str(v).strip()
                if len(v) > p.max_len:
                    raise ValueError(f"'{k}' is too long")
                if p.enum:
                    v = v.lower()
                    if v not in p.enum:
                        raise ValueError(f"'{k}' must be one of {', '.join(p.enum)}")
            else:
                try:
                    v = float(v) if p.type == "number" else int(float(v))
                except (TypeError, ValueError):
                    raise ValueError(f"'{k}' must be a number") from None
                low = p.minimum is not None and v < p.minimum
                if low or p.maximum is not None and v > p.maximum:
                    raise ValueError(f"'{k}' must be between {p.minimum:g} and {p.maximum:g}")
            out[k] = v
        return out


class ToolBox:
    def __init__(self, permissions: PermissionManager) -> None:
        self.permissions = permissions
        self.tools: dict[str, Tool] = {}

    def add(self, tool: Tool) -> None:
        known = self.permissions.tool(tool.name)
        if known is None:
            self.permissions.register_tool(tool.spec)
        elif known != tool.spec:  # same name, different rules: refuse rather than guess
            raise ValueError(f"tool {tool.name!r} is already registered with other rules")
        self.tools[tool.name] = tool

    def schemas(self, names: set[str] | None = None) -> list[dict[str, Any]]:
        return [t.schema() for t in self.tools.values() if names is None or t.name in names]

    def guest_names(self) -> set[str]:
        """Tools people heard in a call may use (when the user allows it): no approval-only or
        destructive tools and nothing that changes JARVIS himself."""
        return {t.name for t in self.tools.values()
                if t.risk < Risk.ASK and not t.tags
                and t.name not in ("propose_self_fix", "look_at_screen", "screenshot",
                                   "remember_person", "recall_person", "recall", "remember",
                                   "read_own_code", "list_own_code",
                                   "screen_point", "screen_guide",
                                   "ask_linked_pc")}  # (also: no ping-pong between PCs)

    def abilities(self) -> str:
        """The persona's "what you can do" section, written from the real tool list."""
        # names only: each tool's description already comes with it (repeating them here
        # doubled the prompt and pushed it past a small model's context window)
        return (
            "You have these tools (each comes with its own description; call one only when the "
            "user asks for that action, never for small talk): " + ", ".join(self.tools) + ".\n"
            "- Tools marked 'needs approval' wait for the user's click in the Approvals page: "
            "tell the user it is waiting for their approval. You can never approve anything.\n"
            "- Keyboard, mouse, screenshot, notes, any-app and Discord tools only work while the "
            "user has Full PC control on; if a tool says it is off, tell them where to turn it "
            "on. For a job of several steps in apps (open, click, type, menus) use pc_do with the "
            "goal; otherwise do one step per tool call and check each result.\n"
            "- You can NOT see the screen unless you call look_at_screen and it returns a "
            "description. Never claim or pretend to see anything on screen otherwise. To click "
            "something, look first, prefer keyboard shortcuts, and never guess coordinates.\n"
            "- You cannot delete files or install software. Say so plainly when asked.\n"
            "- After a tool runs, confirm briefly what happened, using its result. Never claim "
            "something happened if the result says it did not.\n"
            "- Long-term memory: the user saves notes by saying \"remember that ...\" and you "
            "pick up lasting facts they tell you; relevant ones are listed below.")

    async def call(self, name: str, args: dict[str, Any], actor: Actor = JARVIS) -> str:
        """Runs a tool if the permission manager allows it. Always returns text for the model."""
        tool = self.tools.get(name)
        if tool is None:
            return f"Error: there is no tool called {name!r}."
        try:
            clean = tool.check(args if isinstance(args, dict) else {})
        except ValueError as e:
            return f"Error: {e}."
        summary = tool.summary(clean) if tool.summary else f"{name} {clean}"
        decision = await self.permissions.authorize(actor, name, summary[:300], clean,
                                                    timeout=APPROVAL_TIMEOUT)
        if not decision.allowed:
            return f"Not done: {decision.reason}."
        try:
            return await tool.run(clean)
        except Exception as e:  # report to the model; never crash the chat
            log.warning("tool %s failed: %s", name, e)
            return f"Failed: {e}"

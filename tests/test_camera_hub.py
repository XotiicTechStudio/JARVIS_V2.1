"""The camera hub with stand-ins for voice, approvals and the audit log (no webcam needed)."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from jarvis.camera import hub as hubmod
from jarvis.camera.hub import CameraHub, parse_printer


class Prefs:
    def __init__(self) -> None:
        self.d: dict[str, Any] = {}

    async def get(self, k: str, default: Any = None) -> Any:
        return self.d.get(k, default)

    async def set(self, k: str, v: Any) -> None:
        self.d[k] = v


class Speaker:
    stopped = 0

    def stop(self) -> None:
        Speaker.stopped += 1


class Listener:
    on_block: Any = None


class Voice:
    def __init__(self) -> None:
        self.said: list[str] = []
        self.speaker = Speaker()
        self.listener = Listener()

    async def say(self, text: str, force: bool = False) -> bool:
        self.said.append(text)
        return True


@dataclass
class Approval:
    id: str
    summary: str
    details: dict[str, Any] = field(default_factory=dict)


class Approvals:
    def __init__(self, items: list[Approval]) -> None:
        self.items = items
        self.decided: list[tuple[str, bool]] = []

    async def pending(self) -> list[Approval]:
        return self.items

    async def decide(self, actor: Any, aid: str, ok: bool) -> None:
        self.decided.append((aid, ok))


class Audit:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str]] = []

    async def record(self, actor: Any, action: str, outcome: str, details: Any = None) -> int:
        self.rows.append((action, outcome))
        return 1

    async def recent(self, limit: int = 100) -> list[Any]:
        return []


def make(tmp_path: Path, approvals: list[Approval] | None = None) -> tuple[CameraHub, Voice,
                                                                          Approvals, Audit]:
    voice, appr, audit = Voice(), Approvals(approvals or []), Audit()
    notes: list[tuple[str, str]] = []

    async def notify(level: str, title: str, body: str) -> None:
        notes.append((title, body))

    hub = CameraHub(tmp_path, Prefs(), voice, lambda k, d: None, None, notify, appr, "owner",
                    audit)
    return hub, voice, appr, audit


@pytest.mark.asyncio
async def test_clap_without_camera_after_quiet_time(tmp_path: Path,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    hub, voice, _, audit = make(tmp_path)
    await hub.start()
    assert voice.listener.on_block == hub.clap.feed  # the mic feeds the clap detector
    monkeypatch.setattr(hubmod.briefing, "is_market_day", lambda: False)
    monkeypatch.setattr(hubmod.briefing, "agent_world_db", lambda: tmp_path / "none.sqlite")
    hub.talked()
    await hub.on_double_clap()  # any time: right after talking too
    assert len(voice.said) == 1 and voice.said[0].startswith("Here, boss. In the last 1 hour:")
    assert "NEXORA" not in voice.said[0]  # weekend: no trading part
    assert ("camera.welcome_back", "ok") in audit.rows
    await hub.on_double_clap()
    assert len(voice.said) == 1  # one briefing per double clap (20 s apart)
    hub.last_brief = 0.0
    hub.last_talk = time.time() - 45 * 60
    await hub.on_double_clap()
    assert voice.said[1].startswith("Welcome back, boss. You were gone 45 minutes.")
    await hub.close()


@pytest.mark.asyncio
async def test_clap_welcome_can_be_turned_off(tmp_path: Path) -> None:
    hub, voice, _, _ = make(tmp_path)
    await hub.start()
    await hub.set({"clap_welcome": False})
    hub.last_talk = time.time() - 3600
    await hub.on_double_clap()
    assert voice.said == []
    with pytest.raises(ValueError):
        await hub.set({"camera_index": 99})
    with pytest.raises(ValueError):
        await hub.set({"nope": True})
    await hub.close()


@pytest.mark.asyncio
async def test_signs(tmp_path: Path) -> None:
    hub, voice, appr, audit = make(tmp_path, [Approval("a1", "Open Notepad")])
    await hub.on_sign("yes")
    assert appr.decided == [("a1", True)] and voice.said == ["Approved: Open Notepad"]
    assert ("camera.sign", "ok") in audit.rows
    before = Speaker.stopped
    await hub.on_sign("stop")
    assert Speaker.stopped == before + 1


@pytest.mark.asyncio
async def test_signs_never_guess_or_ok_risky(tmp_path: Path) -> None:
    hub, voice, appr, _ = make(tmp_path, [Approval("a1", "x"), Approval("a2", "y")])
    await hub.on_sign("yes")
    assert appr.decided == []  # two waiting: which one? never guess
    hub2, voice2, appr2, _ = make(tmp_path, [Approval("a3", "Delete files",
                                                      {"tags": ["destructive"]})])
    await hub2.on_sign("yes")
    assert appr2.decided == [] and "click" in voice2.said[0]


def test_mood_note(tmp_path: Path) -> None:
    hub, *_ = make(tmp_path)
    hub.mood, hub.mood_detail = "tired", "eyes closing 40% of the last minute"
    assert hub.mood_note() == ""  # owner not in view: no note
    hub.camera.status.owner_here = True
    assert "tired" in hub.mood_note() and "40%" in hub.mood_note()
    hub.mood = "neutral"
    assert hub.mood_note() == ""


def test_parse_printer() -> None:
    assert parse_printer('Sure: {"printer_visible": true, "problem": "spaghetti", '
                         '"sure": 0.8}')["problem"] == "spaghetti"
    assert parse_printer("no idea") == {}


@pytest.mark.asyncio
async def test_look_without_camera(tmp_path: Path) -> None:
    hub, *_ = make(tmp_path)

    async def describe(png: bytes, q: str) -> str:
        return "a mug"

    hub.describe = describe
    assert (await hub.look("what?")).startswith("The camera is off")
    await asyncio.sleep(0)

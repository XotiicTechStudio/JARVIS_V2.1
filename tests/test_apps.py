"""JARVIS knows the installed apps: names merged with publisher/version, notes for common
apps, a real (saved) web lookup for unknown ones, nothing invented."""

from __future__ import annotations

from pathlib import Path

from jarvis.tools import apps as A
from jarvis.tools.base import ToolBox


def fake_scan() -> list[A.App]:
    return A.scan(
        launchable=lambda: {"discord": r"C:\sm\Discord.lnk",
                            "blender 4.2": r"C:\sm\Blender 4.2.lnk",
                            "visual studio code": r"C:\sm\Visual Studio Code.lnk",
                            "zorbo tool": r"C:\sm\Zorbo Tool.lnk"},
        registry=lambda: [A.App("Discord", "Discord Inc.", "1.0.9"),
                          A.App("Blender 4.2", "Blender Foundation", "4.2.1"),
                          A.App("Mystery Service", "Acme", "2.0")])


def test_notes_match_whole_words_and_most_specific_wins() -> None:
    assert A.note_for("Visual Studio Code")[1].startswith("VS Code")  # type: ignore[index]
    assert A.note_for("Visual Studio 2022")[1].startswith("Visual Studio:")  # type: ignore[index]
    assert A.note_for("Roblox Studio")[0] == "game dev"  # type: ignore[index]
    assert A.note_for("Gitkraken") is None  # "git" must be a whole word
    assert A.note_for("Zorbo Tool") is None


class Perms:
    def tool(self, name: str) -> None:
        return None

    def register_tool(self, spec: object) -> None:
        pass


async def test_catalog_merges_and_looks_up_unknown_apps_once(tmp_path: Path) -> None:
    asked: list[str] = []

    async def search(q: str) -> str:
        asked.append(q)
        return ("Results for 'x':\n1. Zorbo\n   https://zorbo.example\n"
                "   Zorbo Tool is a small utility that renames photos by the date they were taken.")

    know = A.AppKnowledge(tmp_path, search, scanner=fake_scan)
    box = ToolBox(Perms())  # type: ignore[arg-type]
    A.install(box, know)
    apps = {a.name: a for a in await know.apps()}
    assert apps["Discord"].publisher == "Discord Inc." and apps["Discord"].category == "chat"
    assert apps["Blender 4.2"].version == "4.2.1" and apps["Blender 4.2"].category == "3d"
    assert "Mystery Service" in apps and not apps["Mystery Service"].path  # registry only
    listed = await box.tools["list_apps"].run({"category": "3d"})
    assert "Blender 4.2" in listed and "Discord" not in listed
    about = await box.tools["about_app"].run({"name": "discord"})
    assert "Voice, video and text chat" in about and not asked  # from notes, no web
    about = await box.tools["about_app"].run({"name": "zorbo"})
    assert "renames photos" in about and "web search" in about and len(asked) == 1
    know2 = A.AppKnowledge(tmp_path, search, scanner=fake_scan)  # saved: no second lookup
    assert "renames photos" in A.describe(await know2.find("zorbo tool"))  # type: ignore[arg-type]
    assert len(asked) == 1
    assert "isn't installed" in await box.tools["about_app"].run({"name": "photoshop"})


async def test_unknown_app_offline_says_not_looked_up(tmp_path: Path) -> None:
    async def down(q: str) -> str:
        raise OSError("offline")

    know = A.AppKnowledge(tmp_path, down, scanner=fake_scan)
    app = await know.find("zorbo")
    assert app is not None and "Not looked up yet" in A.describe(await know.learn(app))


def test_real_scan_runs_on_this_pc() -> None:
    found = A.scan()
    assert isinstance(found, list)

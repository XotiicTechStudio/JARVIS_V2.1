"""The real start-up checks the boot screen shows. Nothing here is faked: every line is
what was actually found on this PC. No check changes the printer or the eufyMake app."""

from __future__ import annotations

import asyncio
import shutil
import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from xprint.core import settings

LOW_DISK_GB = 2.0
SCHEMA_VERSION = 1


@dataclass
class Check:
    key: str
    label: str
    state: str   # ok / warn / fail
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"key": self.key, "label": self.label, "state": self.state,
                "detail": self.detail}


def check_data(root: Path) -> Check:
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe = root / ".write-test"
        probe.write_text("ok", "utf-8")
        probe.unlink()
    except OSError as e:
        return Check("data", "Data folder", "fail", f"can't write {root}: {e.strerror or e}")
    free = shutil.disk_usage(root).free / 1e9
    if free < LOW_DISK_GB:
        return Check("data", "Data folder", "warn", f"{root} - only {free:.1f} GB free")
    return Check("data", "Data folder", "ok", f"{root} - {free:.0f} GB free")


def open_db(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    con.execute("INSERT OR IGNORE INTO meta VALUES ('schema', ?)", (str(SCHEMA_VERSION),))
    con.commit()
    return con


def check_db(root: Path) -> Check:
    path = root / "xprint.db"
    try:
        con = open_db(path)
        try:
            ok = con.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error as e:
        return Check("db", "Library database", "fail", f"{path.name}: {e}")
    if ok != "ok":
        return Check("db", "Library database", "fail", f"{path.name} is damaged: {ok}")
    return Check("db", "Library database", "ok", f"{path.name} ready")


def check_slicer() -> Check:
    from jarvis.making import slicer

    eng = slicer.find_engine()
    if eng is None:
        return Check("slicer", "Slicing engine", "fail",
                     "none found - install eufyMake Studio 3D")
    if not eng.exe.is_file():
        return Check("slicer", "Slicing engine", "fail", f"{eng.exe} is missing")
    state = "ok" if eng.name.startswith("eufyMake") else "warn"
    extra = "" if state == "ok" else " (fallback; eufyMake Studio not found)"
    return Check("slicer", "Slicing engine", state, eng.name + extra)


def check_profiles() -> Check:
    from jarvis.making import printcheck, slicer

    eng = slicer.find_engine()
    if eng is None:
        return Check("profiles", "M5 printer profile", "fail", "no slicer, so no presets")
    try:
        prof = slicer.Profiles.load(eng)
        name = prof.default("printer")
        w, d, h = printcheck.bed_of(prof.resolve("printer", name))
    except (OSError, slicer.SliceFailed) as e:
        return Check("profiles", "M5 printer profile", "fail", str(e))
    mine = len(prof.mine.get("print", [])) + len(prof.mine.get("filament", []))
    return Check("profiles", "M5 printer profile", "ok",
                 f"{name} - {w:.0f} x {d:.0f} x {h:.0f} mm, {mine} presets of yours")


def check_eufymake() -> Check:
    from jarvis.making import slicer

    eng = slicer.find_engine()
    if eng is None or not eng.name.startswith("eufyMake"):
        return Check("eufymake", "eufyMake Studio", "warn", "not installed on this PC")
    app = eng.exe.parent / "eufymake studio.exe"
    if not app.is_file():
        return Check("eufymake", "eufyMake Studio", "warn", "console found, app missing")
    return Check("eufymake", "eufyMake Studio", "ok", "installed - opened, never changed")


def check_link() -> Check:
    from jarvis.making import printer

    if not printer.installed():
        return Check("link", "Printer link", "fail",
                     f"ankerctl isn't installed in {printer.ankerctl_dir()}")
    return Check("link", "Printer link", "ok", "ankerctl ready (experimental protocol)")


def check_printer() -> Check:
    from jarvis.making import printer

    if not printer.installed():
        return Check("printer", "AnkerMake M5", "warn", "no printer link yet")
    try:
        text = asyncio.run(printer.status())
    except printer.PrinterError as e:
        return Check("printer", "AnkerMake M5", "warn", f"can't read the set-up: {e}")
    if text.startswith("Printer set up"):
        return Check("printer", "AnkerMake M5", "ok", text.rstrip("."))
    return Check("printer", "AnkerMake M5", "warn",
                 "not signed in - sign in to eufyMake once, then Connect")


def steps(root: Path | None = None) -> list[tuple[str, Callable[[], Check]]]:
    r = root or settings.data_dir()
    return [("data", lambda: check_data(r)), ("db", lambda: check_db(r)),
            ("slicer", check_slicer), ("profiles", check_profiles),
            ("eufymake", check_eufymake), ("link", check_link), ("printer", check_printer)]


def run_all(root: Path | None = None) -> Iterator[Check]:
    """Runs each check in order; a crash in one becomes a 'fail' line, never a stop."""
    for key, fn in steps(root):
        try:
            yield fn()
        except Exception as e:  # noqa: BLE001 - shown to the user as a failed check
            yield Check(key, key, "fail", f"check crashed: {e}")

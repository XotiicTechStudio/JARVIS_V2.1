"""XPRINT's window. python -m xprint [--fast | --skip-boot] [--silent] [--reduced-motion]
python -m xprint --snapshot DIR   # draws each boot stage, the dashboard, settings and the
                                  # shutdown to DIR/*.png, then exits (visual checks)
"""

from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow

from xprint import __version__
from xprint.app.studio import Studio
from xprint.core import checks, settings, sounds

QML = Path(__file__).resolve().parent.parent / "qml"
ICON = Path(__file__).resolve().parent.parent / "assets" / "xprint.ico"


class Bridge(QObject):
    """What QML sees: version, boot/sound/motion choices, the real check results."""

    checksChanged = Signal()
    prefsChanged = Signal()
    _got = Signal(dict)
    _all_done = Signal()

    def __init__(self, prefs: settings.Prefs, run_overrides: dict[str, Any],
                 snapshot: bool, sound_folder: Path | None,
                 prefs_file: Path | None = None) -> None:
        super().__init__()
        self._prefs = prefs
        self._over = run_overrides
        self._snapshot = snapshot
        self._prefs_file = prefs_file
        self._sound = QUrl.fromLocalFile(str(sound_folder)).toString() if sound_folder else ""
        self._checks: list[dict[str, str]] = []
        self._done = False
        self._started = False
        self._got.connect(self._add)
        self._all_done.connect(self._finish)

    # ---- properties ----
    @Property(str, constant=True)
    def version(self) -> str:
        return __version__

    @Property(bool, constant=True)
    def snapshot(self) -> bool:
        return self._snapshot

    @Property(str, constant=True)
    def soundFolder(self) -> str:  # noqa: N802 - QML name
        return self._sound

    @Property(str, constant=True)
    def bootMode(self) -> str:  # noqa: N802 - this run's mode (flags win over the saved pref)
        return str(self._over.get("boot") or self._prefs.boot)

    @Property(bool, notify=prefsChanged)
    def silent(self) -> bool:
        return bool(self._over.get("silent") or self._prefs.silent or self._snapshot)

    @Property(bool, notify=prefsChanged)
    def reducedMotion(self) -> bool:  # noqa: N802
        return bool(self._over.get("reduced_motion") or self._prefs.motion_reduced())

    @Property(str, notify=prefsChanged)
    def bootPref(self) -> str:  # noqa: N802
        return self._prefs.boot

    @Property(bool, notify=prefsChanged)
    def silentPref(self) -> bool:  # noqa: N802
        return self._prefs.silent

    @Property(str, notify=prefsChanged)
    def motionPref(self) -> str:  # noqa: N802
        rm = self._prefs.reduced_motion
        return "system" if rm is None else "on" if rm else "off"

    @Property(list, notify=checksChanged)
    def checks(self) -> list[dict[str, str]]:
        return list(self._checks)

    @Property(bool, notify=checksChanged)
    def checksDone(self) -> bool:  # noqa: N802
        return self._done

    @Property(int, constant=True)
    def checksTotal(self) -> int:  # noqa: N802
        return len(checks.steps())

    # ---- slots ----
    @Slot()
    def startChecks(self) -> None:  # noqa: N802
        if self._started:
            return
        self._started = True

        def work() -> None:
            for c in checks.run_all():
                self._got.emit(c.as_dict())
            self._all_done.emit()

        threading.Thread(target=work, name="xprint-checks", daemon=True).start()

    @Slot(str, "QVariant")
    def setPref(self, key: str, value: Any) -> None:  # noqa: N802
        if key == "reduced_motion" and isinstance(value, str):
            value = {"system": None, "on": True, "off": False}.get(value, "bad")
        try:
            settings.set_pref(self._prefs, key, value)
            settings.save_prefs(self._prefs, self._prefs_file)
        except (ValueError, OSError) as e:
            print(f"setting not saved: {e}", file=sys.stderr)
            return
        self.prefsChanged.emit()

    @Slot()
    def quit(self) -> None:
        QGuiApplication.quit()

    # ---- from the check thread (queued to the UI thread) ----
    def _add(self, c: dict[str, str]) -> None:
        self._checks.append(c)
        self.checksChanged.emit()

    def _finish(self) -> None:
        self._done = True
        self.checksChanged.emit()


def parse(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="xprint", description="XPRINT - Fabrication Control System")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--fast", action="store_true", help="short boot animation")
    g.add_argument("--skip-boot", action="store_true", help="no boot animation")
    ap.add_argument("--silent", action="store_true", help="no sounds")
    ap.add_argument("--reduced-motion", action="store_true", help="fades only, no movement")
    ap.add_argument("--open", nargs="+", type=Path, default=[], metavar="MODEL",
                    help="STL / OBJ / 3MF files to put on the plate")
    ap.add_argument("--snapshot", type=Path, help="save a picture of each screen, then exit")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse(sys.argv[1:] if argv is None else argv)
    over: dict[str, Any] = {"silent": args.silent, "reduced_motion": args.reduced_motion}
    if args.fast:
        over["boot"] = "fast"
    if args.skip_boot:
        over["boot"] = "skip"
    if args.snapshot:
        over["boot"] = "full"

    QQuickWindow.setDefaultAlphaBuffer(False)
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("XPRINT")
    app.setOrganizationName("XotiicTech")
    if ICON.is_file():
        app.setWindowIcon(QIcon(str(ICON)))
    prefs = settings.load_prefs()
    folder: Path | None = settings.data_dir() / "sounds"
    try:
        sounds.ensure(settings.data_dir() / "sounds")
    except OSError:
        folder = None
    bridge = Bridge(prefs, over, bool(args.snapshot), folder)
    engine = QQmlApplicationEngine()
    studio = Studio()
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.rootContext().setContextProperty("studioApi", studio)
    engine.load(QUrl.fromLocalFile(str(QML / "Main.qml")))
    if not engine.rootObjects():
        print("XPRINT's screen failed to load (see the QML errors above).", file=sys.stderr)
        return 1
    win = engine.rootObjects()[0]
    if args.open:
        studio.importPaths([str(p) for p in args.open])
    if args.snapshot:
        return _snapshot(app, bridge, win, args.snapshot, studio)
    return app.exec()


def _snapshot(app: QGuiApplication, bridge: Bridge, win: QObject, out: Path,
              studio: Studio) -> int:
    """Boot stages at fixed times, then the dashboard, settings and the shutdown."""
    out.mkdir(parents=True, exist_ok=True)
    assert isinstance(win, QQuickWindow)
    plan: list[tuple[str, float]] = [("1-power", 0.5), ("2-core", 1.6), ("3-assemble", 2.7),
                                     ("4-brand", 4.4)]
    state = {"i": 0, "waited": 0}

    def boot() -> QObject | None:
        return win.findChild(QObject, "boot")

    def grab(name: str) -> None:
        win.grabWindow().save(str(out / f"{name}.png"))
        print(f"saved {name}.png")

    def later(ms: int, name: str) -> None:
        def go() -> None:
            grab(name)
            step()
        QTimer.singleShot(ms, go)

    def step() -> None:
        b = boot()
        i = state["i"]
        if i < len(plan):
            if b is None:
                QTimer.singleShot(100, step)
                return
            b.setProperty("t", plan[i][1])
            state["i"] += 1
            later(250, plan[i][0])
            return
        if i == len(plan):  # wait for the real checks (up to 90 s)
            if not bridge.checksDone and state["waited"] < 900:
                state["waited"] += 1
                QTimer.singleShot(100, step)
                return
            if b is not None:
                b.setProperty("t", 6.4)
            state["i"] += 1
            later(250, "5-checks")
            return
        if i == len(plan) + 1:
            win.setProperty("booted", True)
            state["i"] += 1
            later(700, "6-dashboard")
            return
        if i == len(plan) + 2:
            win.setProperty("page", "settings")
            state["i"] += 1
            later(300, "7-settings")
            return
        if i == len(plan) + 3:
            win.setProperty("page", "studio")
            if studio.plate.items:
                studio.select(studio.plate.items[0].id)
            state["i"] += 1
            later(900, "7b-studio")
            return
        if i == len(plan) + 4:
            win.setProperty("closing", True)
            sd = win.findChild(QObject, "shutdown")
            if sd is not None:
                sd.setProperty("t", 0.85)
            state["i"] += 1
            later(300, "8-shutdown")
            return
        app.quit()

    QTimer.singleShot(400, step)
    app.exec()
    return 0

"""The native JARVIS app (Mac first): a real desktop app with the Windows app's look, his
hologram and a floating dock. Runs the engine itself.

    python -m jarvis.qtapp                 # main window + dock
    python -m jarvis.qtapp --snapshot DIR  # draws each screen to DIR/*.png and exits (checks)
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QWidget

from jarvis.qtapp import theme
from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.window import Dock, MainWindow


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="jarvis", description="J.A.R.V.I.S.")
    ap.add_argument("--snapshot", type=Path, help="save a picture of each screen, then exit")
    ap.add_argument("--no-dock", action="store_true", help="don't show the floating dock")
    args = ap.parse_args(argv)
    if args.snapshot:  # a check run: no mic, no Discord bot, no spoken welcome
        os.environ["JARVIS_QUIET"] = "1"

    app = QApplication.instance() or QApplication(sys.argv[:1])
    assert isinstance(app, QApplication)
    app.setApplicationName("JARVIS")
    theme.apply(app)
    from jarvis.qtapp import brand

    names = brand.install(app)  # the assistant's name (J.A.R.V.I.S. unless the user chose another)
    bridge = EngineBridge()
    win = MainWindow(bridge)
    dock = Dock(bridge, win)
    def show_dock() -> None:
        dock.show()
        dock.raise_()

    win.title.dock_btn.clicked.connect(show_dock)
    bridge.ready.connect(lambda: dock.set_online(True))

    def got_face(info: object, err: str | None) -> None:
        """His picture hologram (the same one the Windows app uses), if the user made one."""
        if err or not isinstance(info, dict):
            return
        dock.holo.set_photo(info)  # Home shows his reactor, the dock his face (as on Windows)

    bridge.ready.connect(lambda: bridge.call("avatar.info", done=got_face))

    def got_persona(r: object, err: str | None) -> None:
        if not err and isinstance(r, dict):
            names.set(str((r.get("persona") or {}).get("name") or ""))

    bridge.ready.connect(lambda: bridge.call("persona.get", done=got_persona))
    web_state = {"open": 0, "dock_was": False}

    def web_clients(count: int) -> None:
        """While the web panel is open the hologram dock hides; it comes back 4 s after the
        last web page closes (as in the Windows app)."""
        if count > 0 and web_state["open"] == 0:
            web_state["dock_was"] = dock.isVisible()
            dock.hide()
        web_state["open"] = count
        if count == 0 and web_state["dock_was"]:
            def back() -> None:
                if web_state["open"] == 0 and web_state["dock_was"]:
                    web_state["dock_was"] = False
                    dock.show()
            QTimer.singleShot(4000, back)

    def on_event(name: str, data: object) -> None:
        if name == "avatar.changed":  # his face arrived (from the other PC): show it now
            got_face(data, None)
        elif name == "changed" and isinstance(data, dict) and data.get("method") == "persona.set":
            bridge.call("persona.get", done=got_persona)
        elif name == "web.clients" and isinstance(data, dict):
            web_clients(int(data.get("count") or 0))
        elif name == "link.handoff" and isinstance(data, dict):
            win.toast(f"Chat from {data.get('from')} is in Chat: {data.get('title')}")
        elif name == "presence.left" and isinstance(data, dict):  # he went to your other PC
            from jarvis.qtapp.transfer import play_leave

            play_leave(dock, str(data.get("to") or "your other PC"))
        elif name == "presence.arrived" and isinstance(data, dict):  # he came here
            from jarvis.qtapp.transfer import play_arrive

            play_arrive(dock, str(data.get("from") or "your other PC"))

    bridge.got.connect(on_event)
    if not args.snapshot:  # the "JARVIS Live" pop-up while he works
        from jarvis.qtapp.livepop import LivePopup

        live = LivePopup()
        bridge.got.connect(live.on_event)
        from jarvis.qtapp.cardspop import CardsPopup

        cards = CardsPopup()  # cards he draws beside his reply
        bridge.got.connect(cards.on_event)
    from jarvis.qtapp.extras import OverviewWidget, SetupWindow, Tray, setting

    geo = app.primaryScreen().availableGeometry()
    overview = OverviewWidget(bridge)
    overview.move(geo.right() - overview.width() - 30, geo.top() + 30)
    def setup_done() -> None:
        overview.setVisible(setting("overview", False))
        dock.setVisible(setting("show_dock", True))

    setup = SetupWindow(bridge, on_done=setup_done)

    def show_overview() -> None:
        theme.settings().setValue("overview", True)
        overview.show()

    def open_main() -> None:
        win.showNormal()
        win.raise_()
        win.activateWindow()

    def open_page(key: str) -> None:
        win.show_page(key)
        open_main()

    tray = Tray(bridge, {"open": open_main, "dock": show_dock, "overview": show_overview,
                         "page": open_page, "setup": setup.show})
    # hub (window + dock), window, or web
    style = str(theme.settings().value("app_style", "hub") or "hub")
    if style != "web" or args.snapshot:
        win.show()
    dock.move(geo.right() - dock.width() - 30, geo.bottom() - dock.height() - 30)
    if not args.no_dock and style == "hub" and setting("show_dock", True):
        dock.show()
    if style == "web" and not args.snapshot:  # one app with everything: the web panel
        bridge.ready.connect(lambda: bridge.call("web.open"))
    if args.snapshot:
        return _snapshot(app, bridge, win, dock, args.snapshot, setup, overview)
    keep = bool(setting("keep_in_tray", False))
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray.show()
        app.setQuitOnLastWindowClosed(False)
    if not keep:  # closing the window quits JARVIS completely, so nothing runs in the background
        win.installEventFilter(_QuitOnClose(app))
    if setting("overview", False):
        overview.show()
    if not setting("setup_done", False):
        setup.show()
    bridge.start()
    code = app.exec()
    dock.close()
    bridge.stop()
    return code


class _QuitOnClose(QObject):
    def eventFilter(self, obj: QObject, ev: QEvent) -> bool:  # noqa: N802 (Qt name)
        if ev.type() == QEvent.Type.Close and not bool(_setting("keep_in_tray", False)):
            QTimer.singleShot(0, QApplication.quit)
        return False


def _setting(key: str, default: bool) -> bool:
    from jarvis.qtapp.extras import setting

    return setting(key, default)


def _snapshot(app: QApplication, bridge: EngineBridge, win: MainWindow, dock: Dock,
              out: Path, setup: QWidget, overview: QWidget) -> int:
    """Starts the engine, then pictures every page and the dock (no screen capture: each
    window draws itself into an image)."""
    out.mkdir(parents=True, exist_ok=True)
    keys = [k for k in win.pages]
    state = {"i": 0}

    def next_shot() -> None:
        i = state["i"]
        if i < len(keys):
            win.show_page(keys[i])

            def shoot() -> None:
                win.grab().save(str(out / f"{keys[i]}.png"))
                state["i"] = i + 1
                next_shot()

            QTimer.singleShot(1500, shoot)
        elif i == len(keys):  # the memory map view as well
            state["i"] = i + 1
            mem = win.pages.get("memory")
            if mem is None:
                next_shot()
                return
            win.show_page("memory")
            mem._view(1)  # type: ignore[attr-defined]
            def shoot_map() -> None:
                win.grab().save(str(out / "memory-map.png"))
                mem._view(0)  # type: ignore[attr-defined]
                next_shot()

            QTimer.singleShot(2000, shoot_map)
        else:
            dock.grab().save(str(out / "dock.png"))
            overview.grab().save(str(out / "overview.png"))
            setup.show()
            setup_shot(0)

    def setup_shot(i: int) -> None:
        if i >= 4:
            app.quit()
            return
        setup.go(i)  # type: ignore[attr-defined]

        def shoot() -> None:
            setup.grab().save(str(out / f"setup{i + 1}.png"))
            setup_shot(i + 1)

        QTimer.singleShot(1500, shoot)

    bridge.ready.connect(lambda: QTimer.singleShot(2500, next_shot))
    def failed(m: str) -> None:
        print("engine failed:", m)
        app.quit()

    bridge.failed.connect(failed)
    bridge.start()
    app.exec()
    bridge.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

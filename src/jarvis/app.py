"""Entry point: builds the Qt app, wires asyncio via qasync, starts services, shows the window."""

from __future__ import annotations

import asyncio
import logging
import sys

import qasync
from PySide6.QtWidgets import QApplication, QMessageBox

from jarvis import __version__
from jarvis.config.settings import Settings, load_settings
from jarvis.services import Services, start_services, stop_services
from jarvis.ui import uiprefs
from jarvis.ui.asyncutil import cancel_all
from jarvis.ui.boot import BootScreen
from jarvis.ui.desktop.command_bar import CommandBar
from jarvis.ui.desktop.hotkey import GlobalHotkey
from jarvis.ui.desktop.pet import DesktopPet
from jarvis.ui.main_window import MainWindow
from jarvis.ui.pages.registry import page_factories
from jarvis.ui.theme import apply_theme
from jarvis.ui.tray import Tray

log = logging.getLogger(__name__)


def create_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    assert isinstance(app, QApplication)
    app.setApplicationName("JARVIS")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("JARVIS")
    app.setStyle("Fusion")  # neutral base so the HUD stylesheet looks the same everywhere
    apply_theme(app)
    return app


def main() -> int:
    app = create_app()
    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)

    settings = load_settings()
    prefs = uiprefs.load(settings.data_dir / "ui.json")
    boot = BootScreen(prefs, settings.data_dir / "sounds") if prefs.boot_enabled else None
    with loop:
        try:
            services: Services = loop.run_until_complete(boot_and_start(settings, boot))
        except Exception as exc:
            log.exception("start-up failed")
            if boot is not None:
                boot.close()
            QMessageBox.critical(None, "JARVIS could not start", f"{type(exc).__name__}: {exc}")
            return 1

        loop.run_until_complete(run_ui(app, services))
        loop.run_until_complete(stop_services(services))
    return 0


async def boot_and_start(settings: Settings, boot: BootScreen | None) -> Services:
    """Show the boot screen (if enabled) while the real start-up runs, then fade it out."""
    if boot is None:
        return await start_services(settings)
    app = QApplication.instance()
    if isinstance(app, QApplication):
        app.setQuitOnLastWindowClosed(False)  # restored once the main window is up
    boot.start()
    await asyncio.sleep(0.05)  # let the first frame paint before start-up work begins
    services = await start_services(settings, progress=boot.step)
    await boot.finish()
    return services


def open_app(window: MainWindow, section: str) -> None:
    window.showNormal()
    window.raise_()
    window.activateWindow()
    window.show_section(section)


def start_pet(app: QApplication, services: Services, window: MainWindow,
              tray: Tray) -> DesktopPet:
    """The floating desktop JARVIS. While it is on screen, closing the main window only hides
    it (quit from the pet's or tray's menu); without it, closing the window quits as before."""
    path = services.settings.data_dir / "ui.json"
    prefs = uiprefs.load(path)

    pet = DesktopPet(services, prefs, path, lambda key: open_app(window, key), app.quit)

    def set_visible(on: bool) -> None:
        if on != pet.isVisible():
            pet.show_pet() if on else pet.hide_pet()

    def visibility(on: bool) -> None:
        app.setQuitOnLastWindowClosed(not on)
        tray.actions_["pet"].setChecked(on)

    pet.on_visibility = visibility

    if prefs.pet_enabled:
        pet.show()
    app.setQuitOnLastWindowClosed(not prefs.pet_enabled)
    tray.attach_pet(prefs.pet_enabled, set_visible)
    return pet


async def run_ui(app: QApplication, services: Services) -> None:
    """Build and show the window inside the running loop (so every page's first data load
    starts as a normal task), then wait until the app quits."""
    window = MainWindow(services, page_factories())
    window.show()
    tray = Tray(window, services.bus, services.settings.toast_level, window.show_section)
    tray.show()
    pet = start_pet(app, services, window, tray)
    bar = CommandBar(lambda key: open_app(window, key), pet.ask)
    hotkey = GlobalHotkey()
    hotkey.activated.connect(bar.popup)
    combo = uiprefs.load(services.settings.data_dir / "ui.json").hotkey
    if combo and not hotkey.register(combo):
        log.warning("quick command bar shortcut: %s", hotkey.error)
    tray.attach_command_bar(bar.popup, combo if hotkey.registered else "")
    closed = asyncio.Event()
    app.aboutToQuit.connect(closed.set)
    await closed.wait()
    tray.hide()
    hotkey.close()
    bar.close()
    pet.close()
    await cancel_all()


if __name__ == "__main__":
    sys.exit(main())

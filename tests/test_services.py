import logging

from jarvis.config.settings import Settings
from jarvis.services import start_services, stop_services
from jarvis.ui.main_window import MainWindow


async def test_services_start_restart_and_stop(tmp_path, qtbot):
    settings = Settings(base_dir=tmp_path)
    try:
        s = await start_services(settings)
        assert settings.db_path.exists()
        assert s.audit_check.ok

        window = MainWindow(s)
        qtbot.addWidget(window)
        assert window.core_chip.text() == "CORE ONLINE · AUDIT VERIFIED"
        assert window.core_chip.property("state") == "ok"
        await stop_services(s)

        s2 = await start_services(settings)  # second start: same DB, chain still valid
        assert s2.audit_check.ok and s2.audit_check.entries == 2  # start + stop
        actions = [e.action for e in await s2.audit.recent(5)]
        assert actions[:3] == ["app.start", "app.stop", "app.start"]
        await stop_services(s2)
    finally:
        root = logging.getLogger()
        for h in list(root.handlers):  # release log files for tmp cleanup on Windows
            if getattr(h, "_jarvis_handler", False):
                root.removeHandler(h)
                h.close()

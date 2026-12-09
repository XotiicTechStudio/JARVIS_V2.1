import logging

from jarvis.config.settings import Settings
from jarvis.core.actors import USER, agent
from jarvis.core.permissions import Risk, ToolSpec
from jarvis.services import start_services, stop_services
from jarvis.ui.pages.home import HomePage


async def test_home_shows_real_state_and_activity(tmp_path, qtbot):
    s = await start_services(Settings(base_dir=tmp_path))
    try:
        page = HomePage(s)
        qtbot.addWidget(page)
        assert page.state_label.text() == "Standing by"
        await page.reload_activity()
        assert "app.start" in page.activity.item(0).text()

        # a real pending approval turns JARVIS to "attention needed"
        s.permissions.register_tool(ToolSpec("apps.install", Risk.ASK))
        await s.permissions.grant(USER, "forge", "apps.install")
        aid = await s.approvals.request(agent("forge"), "apps.install", "install 7zip")
        assert page.state_label.text() == "Attention needed"
        assert "1 approval waiting" in page.reason_label.text()
        await s.approvals.decide(USER, aid, False)
        assert page.state_label.text() == "Standing by"

        page.set_mode("hologram")
        assert page.presence.mode() == "hologram"
        assert page.mode_buttons["hologram"].isChecked()
        page.bridge.close()
    finally:
        await stop_services(s)
        root = logging.getLogger()
        for h in list(root.handlers):
            if getattr(h, "_jarvis_handler", False):
                root.removeHandler(h)
                h.close()

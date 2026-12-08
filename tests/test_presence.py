import pytest

from jarvis.core.event_bus import EventBus
from jarvis.core.presence import Presence, PresenceChanged, PresenceState
from jarvis.ui.presence_bridge import PresenceBridge
from jarvis.ui.widgets.presence_view import PresenceView


async def test_highest_priority_report_wins_and_clears():
    bus, seen = EventBus(), []
    bus.subscribe(PresenceChanged, lambda e: seen.append(e.state))
    p = Presence(bus)
    assert p.current is PresenceState.IDLE
    await p.report("llm", PresenceState.THINKING, "answering")
    await p.report("voice", PresenceState.SPEAKING, "reply")
    await p.report("llm", PresenceState.THINKING, "answering")  # no change -> no event
    assert p.current is PresenceState.SPEAKING
    await p.report("voice", None)
    assert p.current is PresenceState.THINKING
    await p.report("llm", PresenceState.IDLE)
    assert p.current is PresenceState.IDLE and p.reason == "nothing running"
    assert seen == ["thinking", "speaking", "thinking", "idle"]


async def test_bridge_follows_bus(qtbot):
    bus = EventBus()
    p = Presence(bus)
    bridge = PresenceBridge(p, bus)
    with qtbot.waitSignal(bridge.stateChanged):
        await p.report("approvals", PresenceState.WARNING, "1 approval waiting for you")
    assert bridge.state == "warning" and "approval" in bridge.reason
    bridge.set_level(3.0)
    assert bridge.level == 1.0
    with pytest.raises(ValueError):
        bridge.preview("dancing")
    bridge.close()


@pytest.mark.parametrize("mode", ["reactor", "hologram"])
def test_qml_loads_without_errors(qtbot, mode):
    view = PresenceView(PresenceBridge())
    qtbot.addWidget(view)
    view.set_mode(mode)
    view.resize(500, 500)
    view.show()
    qtbot.waitExposed(view)
    qtbot.wait(200)
    assert view.status() == PresenceView.Status.Ready, view.qml_errors()
    assert view.qml_errors() == []
    assert view.mode() == mode
    with pytest.raises(ValueError):
        view.set_mode("disco")


def test_mode_switch_plays_transformation(qtbot):
    view = PresenceView(PresenceBridge())
    qtbot.addWidget(view)
    view.resize(500, 500)
    view.show()
    qtbot.waitExposed(view)
    root = view.rootObject()
    view.set_mode("hologram")
    assert root.property("transforming") is True
    qtbot.waitUntil(lambda: root.property("transforming") is False, timeout=5000)
    assert view.qml_errors() == []

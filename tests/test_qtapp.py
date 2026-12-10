"""The native (Mac) app: its engine link, pages and dock, without starting a real engine."""

import json

from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.holo import Life
from jarvis.qtapp.window import Dock, MainWindow


def test_bridge_routes_replies_and_events(qtbot) -> None:
    b = EngineBridge()
    got, events = [], []
    b.got.connect(lambda n, d: events.append((n, d)))
    b._waiting[5] = lambda r, e: got.append((r, e))
    b._waiting[6] = lambda r, e: got.append((r, e))
    b._on_line(json.dumps({"id": 5, "result": {"ok": True}}))
    b._on_line(json.dumps({"id": 6, "error": {"type": "BadRequest", "message": "nope"}}))
    b._on_line(json.dumps({"event": "metrics", "data": {"cpu": 12}}))
    b._on_line("not json")
    assert got == [({"ok": True}, None), (None, "nope")]
    assert events == [("metrics", {"cpu": 12})]
    # before the engine is up, a request answers at once instead of hanging
    errs = []
    assert b.call("chat.new", done=lambda r, e: errs.append(e)) == 0
    assert errs == ["JARVIS is still starting"]


def test_every_page_and_the_dock_draw(qtbot) -> None:
    b = EngineBridge()
    win = MainWindow(b)
    qtbot.addWidget(win)
    dock = Dock(b, win)
    qtbot.addWidget(dock)
    for key in win.pages:
        win.show_page(key)
        assert win.stack.currentWidget() is win.pages[key]
        assert not win.grab().isNull()
    assert not dock.grab().isNull()
    # engine events reach the hologram: voice loudness and state
    b.got.emit("voice.level", {"env": [0.8] * 40, "step": 0.05})
    b.got.emit("voice.state", {"state": "awake"})
    assert dock.holo.life.state == "awake" and dock.holo.life.flash == 1.0
    assert dock.status.text() == "Yes?"


def test_life_follows_his_voice() -> None:
    life = Life()
    life.voice([1.0] * 20, 0.05)
    for _ in range(10):
        life.tick(0.02)
    assert life.level > 0.5
    life.set_state("thinking")
    for _ in range(30):
        life.tick(0.05)
    assert life.think > 0.9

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


def test_picture_face_mesh_turns_and_opens_its_jaw(tmp_path) -> None:
    from PySide6.QtGui import QColor, QImage

    from jarvis.qtapp.photo import NC, NR, HeadMotion, PhotoFace, Pose

    img = QImage(200, 240, QImage.Format.Format_ARGB32)
    img.fill(QColor(80, 180, 255, 255))
    path = tmp_path / "face.png"
    img.save(str(path))
    info = {"available": True, "path": str(path), "eyes": [[0.4, 0.4], [0.6, 0.4]],
            "mouth": {"x": 0.5, "y": 0.62, "w": 0.18}, "chest": None, "aspect": 200 / 240}
    face = PhotoFace.from_info(info)
    assert face is not None and PhotoFace.from_info({"available": False}) is None
    m = face.mesh
    assert len(m.v) > (NC + 1) * (NR + 1)  # the extra lower-lip points (the cut)
    X0, Y0, _, _ = m.deform(Pose(), 0.0)
    X1, _, _, _ = m.deform(Pose(yaw=0.4), 0.0)
    _, Y2, _, _ = m.deform(Pose(), 0.03)
    assert abs(X1 - X0).max() > 0.01  # turning his head moves the face
    low = m.lower_lip[len(m.lower_lip) // 2]
    up = m.upper_lip[len(m.upper_lip) // 2]
    assert Y2[low] - Y0[low] > 0.02 and abs(Y2[up] - Y0[up]) < 0.01  # only the jaw drops
    hm = HeadMotion(1)
    for i in range(200):
        pose = hm.update(0.03, i * 0.03, 1.0, 0.0, 0.0, False, None)
    assert hm.mood == "focused" and abs(pose.yaw) < 1


def test_mac_app_has_every_windows_page_and_themes(qtbot) -> None:
    from PySide6.QtGui import QColor

    from jarvis.qtapp import theme
    from jarvis.qtapp.extras import OverviewWidget, SetupWindow, Tray

    b = EngineBridge()
    win = MainWindow(b)
    qtbot.addWidget(win)
    windows_menu = ["home", "chat", "approvals", "agents", "tasks", "research", "discord",
                    "automations", "system", "files", "memory", "activity", "settings",
                    "updates"]
    assert all(k in win.pages for k in windows_menu)
    setup = SetupWindow(b)
    qtbot.addWidget(setup)
    for i in range(4):
        setup.go(i)
        assert not setup.grab().isNull()
    ov = OverviewWidget(b)
    qtbot.addWidget(ov)
    b.got.emit("metrics", {"cpu": 12.4, "ram": 50})
    assert ov.stats["cpu"].value.text() == "12%"
    Tray(b, {k: (lambda *a: None) for k in ("open", "dock", "overview", "page", "setup")})
    # themes turn crimson into the chosen colour; crimson stays itself
    old = (theme.THEME, theme.HUE, theme.SAT, theme.BGSAT)
    try:
        theme.THEME, theme.HUE, theme.SAT, theme.BGSAT = "arc", 205.0, 1.0, 1.0
        blue = theme.T(QColor(232, 16, 44))
        assert 195 <= blue.hsvHue() <= 215
    finally:
        theme.THEME, theme.HUE, theme.SAT, theme.BGSAT = old
    assert theme.T(QColor(232, 16, 44)) == QColor(232, 16, 44)


def test_mac_dock_beams_out_and_in_when_he_moves_pc(qtbot) -> None:
    """Send JARVIS (Mac app): the dock folds into a line of light and hides; on arrival it
    unfolds out of a beam and shows again."""
    from jarvis.qtapp import transfer

    sx, sy, op, beam = transfer.leave_frame(0)
    assert (sx, sy, op, beam) == (1, 1, 1, 0)
    sx, sy, op, beam = transfer.leave_frame(0.6)
    assert sy < 0.3 and beam > 0.9  # folding into a line, beam on
    assert transfer.leave_frame(1)[0] == 0 and transfer.leave_frame(1)[2] == 0
    assert transfer.arrive_frame(0) == transfer.leave_frame(1)

    b = EngineBridge()
    win = MainWindow(b)
    qtbot.addWidget(win)
    dock = Dock(b, win)
    qtbot.addWidget(dock)
    dock.show()
    transfer.play_leave(dock, "Laptop")
    assert not dock.isVisible() and "Laptop" in dock.status.text()
    ghost = next(iter(transfer._alive))
    ghost.set_frame(transfer.leave_frame(0.5))
    assert not ghost.grab().isNull()
    qtbot.waitUntil(lambda: not transfer._alive, timeout=3000)
    transfer.play_arrive(dock, "Main PC")
    qtbot.waitUntil(dock.isVisible, timeout=3000)
    assert "Main PC" in dock.status.text()


def test_mac_live_stream_plays_a_search_like_windows(qtbot) -> None:
    """The Mac Live window shows the same scenes: typed search, results page, captions, done."""
    import os

    from jarvis.qtapp.livepop import LivePopup, parse_results

    live = LivePopup()
    qtbot.addWidget(live)
    live.on_event("chat.tool", {"tool": "web_search", "state": "running",
                                "args": {"query": "best 3d printer"}})
    assert live.isVisible() and live.stage.kind == "search"
    assert live.url.text().startswith("https://html.duckduckgo.com/html/?q=best+3d+printer")
    text = "1. Result one\n   https://example.com/a\n   Snippet one.\n"
    assert parse_results(text) == [("Result one", "https://example.com/a", "Snippet one.")]
    live.on_event("chat.tool", {"tool": "web_search", "state": "done", "result": text})
    assert live.stage.kind == "results" and live.stage.results
    live.on_event("chat.chunk", {"text": "Here is what I found."})
    assert live.caption.isVisible() and "found" in live.caption.text()
    live.stage.t0 -= 2  # cards fully faded in
    out = os.environ.get("JARVIS_QT_SNAP")
    if out:
        live.grab().save(os.path.join(out, "mac_live_results.png"))
    live.on_event("chat.done", {})
    assert live.now.text() == "Done"


def test_agent_world_and_stock_lab_pages_show_the_server_honestly(qtbot, monkeypatch) -> None:
    """With the Worlds server off, both pages say so and show dashes, never made-up numbers;
    with it on they show its real answers."""
    from jarvis.qtapp import worlds_pages as wp
    from jarvis.qtapp.more import PAGES

    keys = [k for k, _, _ in PAGES]
    assert "agents" in keys and "stocks" in keys

    monkeypatch.setattr(wp, "up", lambda: False)
    calls: list[str] = []

    def fake_get(path: str):
        calls.append(path)
        return {
            "/api/agents": [{"name": "Planner", "role": "planner",
                             "live": {"status": "thinking"}}],
            "/api/factory": {"rows": [{"cards": [{"state": "needs_you"},
                                                 {"state": "working"}]}]},
            "/api/state": {"account": {"equity": 10_250.5}, "live_trading": False, "bots": [
                {"config": {"name": "QQQ", "symbol": "QQQ"}, "status": "running",
                 "today": {"pnl": 12.5}}]},
        }[path]

    monkeypatch.setattr(wp, "get", fake_get)
    for cls in (wp.AgentWorldPage, wp.StockLabPage):
        page = cls(EngineBridge())
        qtbot.addWidget(page)
        page.show()
        page.reload()
        assert all(t.value.text() == "—" for t in page.tiles.values())
        assert "off" in page.status.text()
        monkeypatch.setattr(wp, "up", lambda: True)
        page.reload()
        assert all(t.value.text() not in ("—", "…") for t in page.tiles.values())
        page.close()
        monkeypatch.setattr(wp, "up", lambda: False)
    assert calls == ["/api/agents", "/api/factory", "/api/state"]


def test_mac_cards_stack_fade_and_close(qtbot) -> None:
    """Cards he draws (visual.card) stack newest first, a kept one stays, × closes one."""
    import os

    from PySide6.QtWidgets import QPushButton

    from jarvis.qtapp.cardspop import CardsPopup
    from jarvis.visuals import draw as D
    from jarvis.visuals import ink

    drawing, _ = D.validate({"beats": [{"say": "", "marks": [
        {"kind": "note", "text": "Paper trading only."}]}]})
    assert drawing is not None
    pic = ink.render(drawing.marks()[0])
    pop = CardsPopup()
    qtbot.addWidget(pop)
    pop.on_event("visual.card", {"image": "data:image/png;base64,bad", "say": "x"})
    pop.on_event("visual.card", {"image": "https://example.com/a.png"})
    assert not pop.cards and not pop.isVisible()  # only real PNG data is shown
    for i in range(5):
        pop.on_event("visual.card", {"image": pic.data_url(), "title": f"c{i}", "say": "Here.",
                                     "secs": 3, "keep": i == 4})
    assert pop.isVisible() and len(pop.cards) == 4  # at most four at once, newest on top
    assert pop.cards[0].findChild(QPushButton).text() == "×"
    out = os.environ.get("JARVIS_QT_SNAP")
    if out:
        pop.grab().save(os.path.join(out, "mac_cards.png"))
    for c in list(pop.cards):
        pop.remove(c)
    assert not pop.cards and not pop.isVisible()

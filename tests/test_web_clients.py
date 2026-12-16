"""The web server tells the Windows app how many web pages are open (it hides the hologram
and orb while the web panel is in use)."""

from __future__ import annotations

from types import SimpleNamespace

from jarvis.web.server import WebServer


class Page:
    def __init__(self, closed: bool) -> None:
        self.closed = closed


class FakeEngine:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict]] = []

    def event(self, name: str, data: dict) -> None:
        self.events.append((name, data))


def test_counts_open_pages_only():
    srv = WebServer()
    eng = FakeEngine()
    srv.engine = eng
    srv.hub = SimpleNamespace(clients={Page(False), Page(True)})
    srv._clients_changed()
    assert eng.events == [("web.clients", {"count": 1})]
    srv.hub.clients = set()
    srv._clients_changed()
    assert eng.events[-1] == ("web.clients", {"count": 0})


def test_no_engine_no_event():
    srv = WebServer()
    srv.hub = SimpleNamespace(clients=set())
    srv._clients_changed()  # nothing to tell: must not raise

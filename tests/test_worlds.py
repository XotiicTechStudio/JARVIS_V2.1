"""Stock World (NEXORA) tool: read-only, never invents results."""

from __future__ import annotations

import asyncio
import datetime as dt
import json

from jarvis.core.permissions import Risk
from jarvis.tools import worlds
from jarvis.tools.base import ToolBox


class Perms:
    def tool(self, name: str) -> None:
        return None

    def register_tool(self, spec: object) -> None:
        pass


def test_service_reads_only_loopback_info(tmp_path):
    assert worlds.service(tmp_path) is None
    (tmp_path / "service.json").write_text(json.dumps({"port": 5000, "token": "abc123", "pid": 1}))
    assert worlds.service(tmp_path) == ("http://127.0.0.1:5000", "abc123")
    (tmp_path / "service.json").write_text(json.dumps({"port": 5000, "token": "x/../y"}))
    assert worlds.service(tmp_path) is None          # odd tokens are refused


def test_market_hours_open_closed_weekend():
    ny = worlds.NY
    assert "opens " in worlds.market_hours(dt.datetime(2026, 12, 15, 8, 0, tzinfo=ny))
    summer = worlds.market_hours(dt.datetime(2026, 7, 1, 8, 0, tzinfo=ny))
    winter = worlds.market_hours(dt.datetime(2026, 12, 15, 8, 0, tzinfo=ny))
    assert summer != winter or "UTC" not in summer
    assert "is open" in worlds.market_hours(dt.datetime(2026, 12, 15, 11, 0, tzinfo=ny))
    assert "Monday" in worlds.market_hours(dt.datetime(2026, 12, 19, 12, 0, tzinfo=ny))   # Saturday


def test_texts_use_real_numbers_only():
    wl = {"net": -0.25, "symbols": [{"symbol": "MU", "running": True, "trades": 2, "net": 0.4,
                                     "holding": True, "note": "waiting"}]}
    t = worlds.today_text(wl)
    assert "Paper money only" in t and "-$0.25" in t
    assert "MU: running, 2 trades, +$0.40, holding" in t
    assert worlds.today_text({"symbols": []}).startswith("No watchlist")
    h = {"days": [{"day": "2026-12-15", "net": -0.2547, "trades": 18, "open": True,
                   "symbols": [{"symbol": "TSLA", "net": 0.0003}, {"symbol": "MU", "net": 0.41},
                               {"symbol": "AAPL", "net": -0.0037}]}]}
    p = worlds.past_text(h)
    assert "2026-12-15: -$0.25" in p and "still open" in p
    assert "Best: MU +$0.41" in p and "TSLA" not in p
    assert worlds.past_text({"days": []}) == "No finished paper days yet."


def test_tool_is_safe_and_says_when_nexora_is_off(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    box = ToolBox(Perms())  # type: ignore[arg-type]
    worlds.install(box)
    tool = box.tools["stock_world"]
    assert tool.risk == Risk.SAFE
    assert set(tool.params["what"].enum) == {
        "today", "past_days", "market_hours", "open_app", "open_charts"}
    out = asyncio.run(tool.run({"what": "today"}))
    assert out.startswith("NEXORA isn't running")
    assert "isn't running" in asyncio.run(tool.run({"what": "past_days"}))
    assert "isn't installed" in asyncio.run(tool.run({"what": "open_app"}))

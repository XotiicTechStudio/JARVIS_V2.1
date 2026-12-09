"""Quick command bar and the global hotkey."""

import sys

import pytest
from PySide6.QtCore import Qt

from jarvis.ui import uiprefs
from jarvis.ui.desktop.command_bar import CommandBar, suggestions
from jarvis.ui.desktop.hotkey import GlobalHotkey, parse


def test_parse_shortcuts():
    assert parse("Ctrl+Alt+J") == (0x0002 | 0x0001, ord("J"))
    assert parse("win+shift+space") == (0x0008 | 0x0004, 0x20)
    assert parse("F9") == (0, 0x78)
    for bad in ("J", "", "Ctrl+", "Hyper+J", "Ctrl+Alt+Banana"):
        assert parse(bad) is None, bad


def test_suggestions_rank_ask_and_sections():
    first = suggestions("what's the weather like")
    assert first[0].kind == "ask" and first[0].target == "what's the weather like"
    mem = suggestions("open memory")
    assert mem[0] == next(c for c in mem if c.kind == "open" and c.target == "memory")
    assert mem[1].kind == "ask"
    assert all(c.kind == "open" for c in suggestions(""))
    stock = [c.target for c in suggestions("paper trading") if c.kind == "open"]
    assert stock == ["stocks"]


def test_bar_runs_open_and_ask(qtbot):
    opened, asked = [], []
    bar = CommandBar(opened.append, asked.append)
    qtbot.addWidget(bar)
    bar.popup()
    qtbot.keyClicks(bar.input, "memory")
    qtbot.keyClick(bar.input, Qt.Key.Key_Return)
    assert opened == ["memory"] and not bar.isVisible()
    bar.popup()
    assert bar.input.text() == ""
    qtbot.keyClicks(bar.input, "summarise my day")
    qtbot.keyClick(bar.input, Qt.Key.Key_Return)
    assert asked == ["summarise my day"]
    bar.popup()
    qtbot.keyClicks(bar.input, "x")
    qtbot.keyClick(bar.input, Qt.Key.Key_Escape)
    assert not bar.isVisible() and asked == ["summarise my day"]


def test_hotkey_pref_validated(tmp_path):
    p = tmp_path / "ui.json"
    p.write_text('{"hotkey": "Ctrl+Alt+K"}', encoding="utf-8")
    assert uiprefs.load(p).hotkey == "Ctrl+Alt+K"
    p.write_text('{"hotkey": "Ctrl+Alt+K; rm -rf"}', encoding="utf-8")
    assert uiprefs.load(p).hotkey == "Ctrl+Alt+J"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows hotkeys")
def test_hotkey_registers_and_reports_conflicts(qtbot):
    a, b = GlobalHotkey(), GlobalHotkey()
    try:
        assert a.register("Ctrl+Alt+Shift+F11")
        assert not b.register("Ctrl+Alt+Shift+F11")  # same combo taken
        assert "already used" in b.error
        assert not b.register("nonsense") and "not a valid" in b.error
    finally:
        a.close()
        b.close()

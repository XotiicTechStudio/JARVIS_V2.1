"""The OS layer: each system gets fixed argument lists (no shell), and a missing system tool
is reported, never guessed around."""

from __future__ import annotations

import pytest

from jarvis.system import desktop


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []
    monkeypatch.setattr(desktop, "run", lambda args, wait=False: calls.append(list(args)))
    return calls


def _as(monkeypatch: pytest.MonkeyPatch, system: str, tools: set[str]) -> None:
    monkeypatch.setattr(desktop, "IS_WIN", system == "win")
    monkeypatch.setattr(desktop, "IS_MAC", system == "mac")
    monkeypatch.setattr(desktop, "IS_LINUX", system == "linux")
    monkeypatch.setattr(desktop, "_have", lambda cmd: cmd in tools)


def test_mac_commands(monkeypatch: pytest.MonkeyPatch, ran: list[list[str]]) -> None:
    _as(monkeypatch, "mac", set())
    desktop.open_target("https://example.com")
    desktop.lock_screen()
    desktop.sleep_pc()
    desktop.volume("up", 3)
    desktop.volume("mute")
    assert ran[0] == ["open", "https://example.com"]
    assert ran[1] == ["pmset", "displaysleepnow"] and ran[2] == ["pmset", "sleepnow"]
    assert ran[3][:2] == ["osascript", "-e"] and "+ 6" in ran[3][2]
    assert "output muted" in ran[4][2]
    assert "macOS confirms" in desktop.power("restart")
    assert ran[-1][2].endswith("to restart")
    with pytest.raises(desktop.NotSupported):
        desktop.cancel_power()


def test_linux_commands(monkeypatch: pytest.MonkeyPatch, ran: list[list[str]]) -> None:
    _as(monkeypatch, "linux", {"xdg-open", "loginctl", "systemctl", "pactl", "playerctl",
                               "shutdown"})
    desktop.open_target("https://example.com")
    desktop.lock_screen()
    desktop.sleep_pc()
    desktop.volume("down", 5)
    desktop.media("play_pause")
    assert desktop.power("shutdown") == "in 1 minute"
    desktop.cancel_power()
    assert ran == [["xdg-open", "https://example.com"], ["loginctl", "lock-session"],
                   ["systemctl", "suspend"], ["pactl", "set-sink-volume", "@DEFAULT_SINK@",
                                              "-10%"],
                   ["playerctl", "play-pause"], ["shutdown", "-h", "+1"], ["shutdown", "-c"]]


def test_linux_without_tools_says_so(monkeypatch: pytest.MonkeyPatch,
                                     ran: list[list[str]]) -> None:
    _as(monkeypatch, "linux", set())
    for fn in (lambda: desktop.open_target("x"), desktop.lock_screen, desktop.sleep_pc,
               lambda: desktop.volume("up"), lambda: desktop.media("next")):
        with pytest.raises(desktop.NotSupported):
            fn()
    assert ran == []


def test_bad_actions_are_refused() -> None:
    with pytest.raises(ValueError):
        desktop.power("format c:")
    with pytest.raises(ValueError):
        desktop.media("rm -rf")


def test_app_lists_only_hold_fixed_targets() -> None:
    for apps in (desktop.windows_apps(), desktop.mac_apps(), desktop.linux_apps()):
        assert "chrome" in apps and "cmd" not in apps and "powershell" not in apps


def test_linux_app_starts_as_a_command(monkeypatch: pytest.MonkeyPatch,
                                       ran: list[list[str]]) -> None:
    desktop.start_app("cmd:/usr/bin/firefox")
    assert ran == [["/usr/bin/firefox"]]

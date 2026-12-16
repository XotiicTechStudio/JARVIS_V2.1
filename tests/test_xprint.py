"""XPRINT phase 1: settings, real start-up checks, sounds, the QML bridge."""

from __future__ import annotations

import json
import wave
from pathlib import Path

import pytest

from xprint.core import checks, settings, sounds


def test_prefs_default_when_missing(tmp_path: Path) -> None:
    p = settings.load_prefs(tmp_path / "none.json")
    assert (p.boot, p.silent, p.reduced_motion) == ("full", False, None)


def test_prefs_round_trip(tmp_path: Path) -> None:
    f = tmp_path / "s.json"
    p = settings.Prefs(boot="fast", silent=True, reduced_motion=True)
    settings.save_prefs(p, f)
    assert settings.load_prefs(f) == p


def test_prefs_ignore_bad_values(tmp_path: Path) -> None:
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"boot": "warp", "silent": "yes", "reduced_motion": 3}))
    assert settings.load_prefs(f) == settings.Prefs()
    f.write_text("not json")
    assert settings.load_prefs(f) == settings.Prefs()


@pytest.mark.parametrize("key,value", [("boot", "warp"), ("silent", 1),
                                       ("reduced_motion", "x"), ("colour", "red")])
def test_set_pref_validates(key: str, value: object) -> None:
    with pytest.raises(ValueError):
        settings.set_pref(settings.Prefs(), key, value)


def test_reduced_motion_explicit_wins() -> None:
    assert settings.Prefs(reduced_motion=True).motion_reduced() is True
    assert settings.Prefs(reduced_motion=False).motion_reduced() is False


def test_data_and_db_checks(tmp_path: Path) -> None:
    root = tmp_path / "xp"
    assert checks.check_data(root).state == "ok"
    db = checks.check_db(root)
    assert db.state == "ok" and (root / "xprint.db").is_file()
    assert checks.check_db(root).state == "ok"  # opening again is fine


def test_db_check_reports_damage(tmp_path: Path) -> None:
    (tmp_path / "xprint.db").write_bytes(b"this is not a database" * 100)
    assert checks.check_db(tmp_path).state == "fail"


def test_data_check_fails_when_unwritable(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert checks.check_data(blocker / "sub").state == "fail"


def test_run_all_turns_a_crash_into_a_fail(monkeypatch: pytest.MonkeyPatch,
                                           tmp_path: Path) -> None:
    def boom() -> checks.Check:
        raise RuntimeError("kaput")

    monkeypatch.setattr(checks, "steps", lambda root=None: [
        ("data", lambda: checks.check_data(tmp_path)), ("boom", boom)])
    got = list(checks.run_all(tmp_path))
    assert [c.state for c in got] == ["ok", "fail"]
    assert "kaput" in got[1].detail


def test_printer_check_without_link(monkeypatch: pytest.MonkeyPatch) -> None:
    from jarvis.making import printer

    monkeypatch.setattr(printer, "installed", lambda: False)
    assert checks.check_printer().state == "warn"
    assert checks.check_link().state == "fail"


def test_printer_check_never_claims_a_printer(monkeypatch: pytest.MonkeyPatch) -> None:
    from jarvis.making import printer

    async def not_set_up() -> str:
        return "No printer set up yet. Install the AnkerMake app..."

    monkeypatch.setattr(printer, "installed", lambda: True)
    monkeypatch.setattr(printer, "status", not_set_up)
    c = checks.check_printer()
    assert c.state == "warn" and "not signed in" in c.detail


def test_slicer_check_with_no_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    from jarvis.making import slicer

    monkeypatch.setattr(slicer, "find_engine", lambda: None)
    assert checks.check_slicer().state == "fail"
    assert checks.check_profiles().state == "fail"
    assert checks.check_eufymake().state == "warn"


def test_sounds_are_valid_wavs(tmp_path: Path) -> None:
    files = sounds.ensure(tmp_path)
    assert set(files) == set(sounds.SOUNDS)
    for p in files.values():
        with wave.open(str(p)) as w:
            assert w.getframerate() == sounds.RATE and w.getnframes() > 1000


def test_bridge_saves_prefs(qapp: object, tmp_path: Path) -> None:
    from xprint.app.main import Bridge

    f = tmp_path / "s.json"
    b = Bridge(settings.Prefs(), {}, False, None, prefs_file=f)
    b.setPref("boot", "skip")
    b.setPref("reduced_motion", "on")
    b.setPref("boot", "warp")  # refused, not saved
    saved = settings.load_prefs(f)
    assert saved.boot == "skip" and saved.reduced_motion is True
    assert b.motionPref == "on"


def test_bridge_flags_win_for_this_run(qapp: object) -> None:
    from xprint.app.main import Bridge

    b = Bridge(settings.Prefs(boot="full"), {"boot": "skip", "silent": True}, False, None)
    assert b.bootMode == "skip" and b.silent is True and b.bootPref == "full"


def test_cli_flags() -> None:
    from xprint.app.main import parse

    a = parse(["--fast", "--silent"])
    assert a.fast and a.silent and not a.skip_boot
    with pytest.raises(SystemExit):
        parse(["--fast", "--skip-boot"])

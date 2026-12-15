"""Connecting with the eufyMake Studio sign-in (via the ankerctl fork), without real files."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from jarvis.making import printer


def _leveldb(root: Path, prof: str = "eufyMake Studio 3D Profile") -> Path:
    d = root / prof / "EBWebView" / "Default" / "Local Storage" / "leveldb"
    d.mkdir(parents=True)
    return d


def test_finds_the_file_with_the_signin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    d = _leveldb(tmp_path)
    (d / "000009.ldb").write_bytes(b"nothing here")
    (d / "000005.ldb").write_bytes(b"\x00junk vms-userinfo junk")
    (d / "LOG").write_bytes(b"userinfo but not a data file")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert printer.eufymake_signin() == d / "000005.ldb"


def test_no_signin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert printer.eufymake_signin() is None


def test_prefers_the_fork(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JARVIS_ANKERCTL", raising=False)
    monkeypatch.setenv("JARVIS_TOOLS", str(tmp_path))
    assert printer.ankerctl_dir() == tmp_path / "ankerctl"
    (tmp_path / "ankerctl-eufy").mkdir()
    (tmp_path / "ankerctl-eufy" / "ankerctl.py").write_text("")
    assert printer.ankerctl_dir() == tmp_path / "ankerctl-eufy"


def test_connect_passes_the_file_and_counts_printers(monkeypatch: pytest.MonkeyPatch,
                                                      tmp_path: Path) -> None:
    seen: list[tuple[str, ...]] = []

    async def fake_run(*args: str, timeout: float = 0) -> str:
        seen.append(args)
        return "[*] Loading cache..\n[*] Adding printer [X]\n[*] Finished import"

    monkeypatch.setattr(printer, "run", fake_run)
    monkeypatch.setattr(printer, "eufymake_signin", lambda: tmp_path / "000005.ldb")
    assert asyncio.run(printer.connect()) == ("Connected: imported your eufyMake sign-in and "
                                              "1 printer.")
    assert seen[0] == ("config", "import", str(tmp_path / "000005.ldb"))


def test_connect_failure_says_what_to_do(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_run(*args: str, timeout: float = 0) -> str:
        return "[E] Config import failed: bad token"

    monkeypatch.setattr(printer, "run", fake_run)
    monkeypatch.setattr(printer, "eufymake_signin", lambda: None)
    with pytest.raises(printer.PrinterError, match="sign in"):
        asyncio.run(printer.connect())

"""Updates: version compare, release parsing, and a download that must match its SHA-256."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx
import pytest

from jarvis.system import updates as U

EXE = b"MZ fake setup" * 1000
SHA = hashlib.sha256(EXE).hexdigest()


@pytest.fixture(autouse=True)
def _as_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    """These releases carry a Windows setup: test as Windows on every system (the Mac build
    picks the .dmg, tested in test_memory_map)."""
    monkeypatch.setattr(U, "installer_ext", lambda platform=None: ".exe")


URL = "https://github.com/XotiicTechStudio/JARVIS-Releases/releases/download/v0.3.0/JARVIS-Setup-0.3.0.exe"


def release(sha_in_notes: bool = True, url: str = URL) -> dict:
    return {
        "tag_name": "v0.3.0",
        "body": f"New stuff.\nSHA-256: {SHA}" if sha_in_notes else "x",
        "published_at": "2026-12-10T00:00:00Z",
        "html_url": "https://github.com/x/y/releases/v0.3.0",
        "assets": [
            {"name": "JARVIS-Setup-0.3.0.exe", "browser_download_url": url, "size": len(EXE)}
        ],
    }


def transport(data: dict | None, status: int = 200, body: bytes = EXE) -> httpx.MockTransport:
    def handle(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.github.com":
            return httpx.Response(status, json=data or {})
        return httpx.Response(200, content=body)

    return httpx.MockTransport(handle)


def test_versions() -> None:
    assert U.is_newer("v0.3.0", "0.2.0") and U.is_newer("0.2.10", "0.2.9")
    assert not U.is_newer("v0.2.0", "0.2") and not U.is_newer("junk", "0.1.0")


async def test_check_finds_a_newer_release() -> None:
    r = await U.check("0.2.0", transport=transport(release()))
    assert r["newer"] and r["latest"] == "v0.3.0" and r["release"]["sha256"] == SHA


async def test_check_when_nothing_is_published() -> None:
    r = await U.check("0.2.0", transport=transport(None, status=404))
    assert "No releases" in r["error"]


async def test_download_checks_the_hash(tmp_path: Path) -> None:
    rel = (await U.check("0.2.0", transport=transport(release())))["release"]
    got = await U.download(rel, tmp_path, transport=transport(release()))
    assert got.read_bytes() == EXE and U.verify(got, SHA)
    with pytest.raises(U.UpdateError, match="SHA-256"):
        await U.download(
            rel, tmp_path / "bad", transport=transport(release(), body=b"X" * len(EXE))
        )
    assert not list((tmp_path / "bad").iterdir())  # the bad file is gone


async def test_refuses_unchecked_or_foreign_downloads(tmp_path: Path) -> None:
    rel = (await U.check("0.2.0", transport=transport(release(sha_in_notes=False))))["release"]
    with pytest.raises(U.UpdateError, match="no SHA-256"):
        await U.download(rel, tmp_path)
    rel = (await U.check("0.2.0", transport=transport(release(url="https://evil.example/x.exe"))))[
        "release"
    ]
    with pytest.raises(U.UpdateError, match="not a GitHub"):
        await U.download(rel, tmp_path)

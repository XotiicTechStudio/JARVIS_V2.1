"""Updates from GitHub: reads the latest release of the public releases repo (version, notes,
setup.exe and its SHA-256), downloads it only when the user clicks, and checks the hash
before anything runs. Nothing about the user is sent: a plain GET to GitHub's API."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

RELEASES_REPO = "XotiicTechStudio/JARVIS-Releases"
API = "https://api.github.com/repos/{repo}/releases/latest"
# where GitHub serves release files from (the download link redirects there)
ALLOWED_HOSTS = {"github.com", "api.github.com", "objects.githubusercontent.com",
                 "release-assets.githubusercontent.com"}
MAX_SIZE = 3 * 1024**3  # a setup.exe bigger than 3 GB is not ours
_SHA = re.compile(r"\b([0-9a-fA-F]{64})\b")
HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "JARVIS-updater"}


class UpdateError(Exception):
    pass


def parse_version(text: str) -> tuple[int, ...]:
    """'v0.2.10' -> (0, 2, 10). Anything else -> ()."""
    m = re.fullmatch(r"\s*v?(\d+(?:\.\d+){0,3})\s*", text or "")
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def is_newer(latest: str, current: str) -> bool:
    a, b = parse_version(latest), parse_version(current)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def allowed(url: str) -> bool:
    u = urlparse(url)
    return u.scheme == "https" and (u.hostname or "") in ALLOWED_HOSTS


@dataclass
class Release:
    version: str
    notes: str
    published: str
    page: str
    asset: str = ""
    url: str = ""
    size: int = 0
    sha256: str = ""


def installer_ext(platform: str | None = None) -> str:
    """Which release file updates this system: the setup .exe on Windows, the .dmg on a Mac,
    the .AppImage on Linux."""
    import sys

    plat = platform or sys.platform
    return ".dmg" if plat == "darwin" else ".exe" if plat == "win32" else ".appimage"


def parse_release(data: dict[str, Any], sums: str = "") -> Release:
    """GitHub's release JSON -> Release. The setup is the first asset for this system (.exe /
    .dmg / .AppImage); its SHA-256 comes
    from a SHA256SUMS(.txt) / <name>.sha256 asset (text given as `sums`) or the notes."""
    assets = data.get("assets") or []
    ext = installer_ext()
    exe = next((a for a in assets if str(a.get("name", "")).lower().endswith(ext)), None)
    r = Release(version=str(data.get("tag_name") or data.get("name") or ""),
                notes=str(data.get("body") or "")[:20000],
                published=str(data.get("published_at") or ""),
                page=str(data.get("html_url") or ""))
    if exe is not None:
        r.asset, r.url = str(exe.get("name")), str(exe.get("browser_download_url") or "")
        r.size = int(exe.get("size") or 0)
        r.sha256 = find_sha(sums, r.asset, lone_ok=True) or find_sha(r.notes, r.asset)
    return r


def find_sha(text: str, asset: str, lone_ok: bool = False) -> str:
    """A 64-hex hash on a line naming the asset (or saying SHA); in a .sha256 file that
    holds just one hash, that hash."""
    hashes = _SHA.findall(text)
    if lone_ok and len(hashes) == 1:
        return hashes[0].lower()
    for line in text.splitlines():
        m = _SHA.search(line)
        if m and (asset.lower() in line.lower() or "sha" in line.lower()):
            return m.group(1).lower()
    return ""


def sums_asset(data: dict[str, Any]) -> str:
    for a in data.get("assets") or []:
        name = str(a.get("name", "")).lower()
        if name.endswith(".sha256") or name.startswith("sha256sums"):
            return str(a.get("browser_download_url") or "")
    return ""


async def check(current: str, repo: str = RELEASES_REPO,
                transport: httpx.AsyncBaseTransport | None = None) -> dict[str, Any]:
    """{current, latest, newer, release{...}} or {current, error}."""
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers=HEADERS,
                                 transport=transport) as c:
        try:
            resp = await c.get(API.format(repo=repo))
        except httpx.HTTPError as exc:
            return {"current": current, "error": f"Can't reach GitHub ({exc.__class__.__name__})"}
        if resp.status_code == 404:
            return {"current": current, "error": "No releases published yet."}
        if resp.status_code != 200:
            return {"current": current, "error": f"GitHub answered {resp.status_code}"}
        data = resp.json()
        sums = ""
        if (link := sums_asset(data)) and allowed(link):
            try:
                s = await c.get(link)
                if s.status_code == 200 and len(s.content) < 100_000:
                    sums = s.text
            except httpx.HTTPError:
                pass
    r = parse_release(data, sums)
    return {"current": current, "latest": r.version, "newer": is_newer(r.version, current),
            "release": asdict(r)}


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_name(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(". ")
    if not clean.lower().endswith(".exe"):
        raise UpdateError("the update is not a setup .exe")
    return clean[:120]


async def download(release: dict[str, Any], folder: Path,
                   progress: Callable[[int, int], None] | None = None,
                   transport: httpx.AsyncBaseTransport | None = None) -> Path:
    """Downloads the setup to folder (a .part file first), checks size and SHA-256, and only
    then gives it its real name. A wrong hash deletes the download."""
    url, sha = str(release.get("url") or ""), str(release.get("sha256") or "").lower()
    if not allowed(url):
        raise UpdateError("the download link is not a GitHub release link")
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise UpdateError("this release has no SHA-256, so it can't be checked: not downloaded")
    size = int(release.get("size") or 0)
    if not 0 < size <= MAX_SIZE:
        raise UpdateError("the release file size looks wrong")
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / safe_name(str(release.get("asset") or "JARVIS-Setup.exe"))
    part = final.with_name(final.name + ".part")
    got = 0
    h = hashlib.sha256()
    try:
        async with httpx.AsyncClient(timeout=60, follow_redirects=True, headers=HEADERS,
                                     transport=transport) as c, c.stream("GET", url) as resp:
            if not allowed(str(resp.url)):
                raise UpdateError("the download was sent somewhere other than GitHub")
            if resp.status_code != 200:
                raise UpdateError(f"GitHub answered {resp.status_code}")
            with part.open("wb") as f:
                async for chunk in resp.aiter_bytes(1 << 16):
                    got += len(chunk)
                    if got > size:
                        raise UpdateError("the download is bigger than the release says")
                    h.update(chunk)
                    f.write(chunk)
                    if progress is not None:
                        progress(got, size)
        if got != size:
            raise UpdateError("the download was cut short")
        if h.hexdigest() != sha:
            raise UpdateError("the SHA-256 doesn't match: the file was deleted, nothing runs")
        part.replace(final)
        return final
    finally:
        part.unlink(missing_ok=True)


def verify(path: Path, sha: str) -> bool:
    return path.is_file() and sha256_of(path) == sha.lower()

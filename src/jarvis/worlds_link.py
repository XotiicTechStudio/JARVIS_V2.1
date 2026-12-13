"""JARVIS's line to the Worlds server on this computer (127.0.0.1:8765): its folder, its sign-in
key and small GET/POST calls. Plain urllib, so the engine and the Qt app can both use it without
pulling in aiohttp. Only this PC's own server is ever called."""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"
AGENT_ID = re.compile(r"^[a-z0-9]{4,32}$")


class WorldsDown(RuntimeError):
    """The Worlds server isn't running (or has no key yet)."""


def data_dir() -> Path:
    """Same folder rule as worlds.store.data_dir."""
    env = os.environ.get("WORLDS_DATA")
    if env:
        return Path(env)
    if Path("D:/").exists():
        return Path("D:/JARVIS Files/Worlds")
    return Path.home() / "JARVIS Worlds"


def token() -> str | None:
    env = os.environ.get("WORLDS_TOKEN", "").strip()
    if len(env) >= 24:
        return env
    try:
        tok = (data_dir() / "api_token").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return tok if len(tok) >= 24 else None


def up() -> bool:
    try:
        with urllib.request.urlopen(ORIGIN + "/api/health", timeout=0.6) as r:  # noqa: S310
            return bool(r.status == 200)
    except OSError:
        return False


def _call(path: str, body: dict[str, Any] | None = None, timeout: float = 4) -> Any:
    tok = token()
    if tok is None:
        raise WorldsDown("the Worlds server has no sign-in key yet: start it once")
    headers = {"Authorization": f"Bearer {tok}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(ORIGIN + path, data=data, headers=headers,  # noqa: S310
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - our own server
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error") or e.reason
        except (ValueError, OSError):
            msg = e.reason
        raise ValueError(str(msg)) from e
    except OSError as e:
        raise WorldsDown("the Worlds server isn't running") from e


def get(path: str) -> Any:
    return _call(path)


def post(path: str, body: dict[str, Any]) -> Any:
    return _call(path, body)


def open_url(to: str = "", agent: str = "") -> str | None:
    """The sign-in link that opens a World (and, for Agent World, can fly to one agent).
    The key only goes to this computer's own server, which swaps it for a cookie."""
    tok = token()
    if tok is None:
        return None
    q = {"key": tok}
    if to:
        q["to"] = to
    if agent and AGENT_ID.match(agent):
        q["to"], q["agent"] = "agents", agent
    return f"{ORIGIN}/open?{urllib.parse.urlencode(q)}"

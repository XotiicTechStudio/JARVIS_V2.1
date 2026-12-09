"""Backs up the user's data before an update (and on request). Copies the data folder (chats,
memories, settings) and .env into <home>/backups/<time>-<label>/; the database is copied with
SQLite's own backup API so it's consistent even while JARVIS is running. Downloaded voice files
are skipped (big, and downloadable again). Keeps the newest KEEP backups."""

from __future__ import annotations

import logging
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

KEEP = 3
SKIP_DIRS = {"voice", "logs"}


def backup_data(base_dir: Path, data_dir: Path, label: str = "manual") -> Path:
    safe = "".join(c for c in label if c.isalnum() or c in ".-_")[:40] or "backup"
    root = base_dir / "backups"
    dest = root / f"{datetime.now():%Y%m%d-%H%M%S}-{safe}"
    dest.mkdir(parents=True, exist_ok=False)
    for item in data_dir.iterdir() if data_dir.is_dir() else []:
        if item.name in SKIP_DIRS or item.name.startswith("jarvis.db"):
            continue
        if item.is_dir():
            shutil.copytree(item, dest / "data" / item.name)
        else:
            (dest / "data").mkdir(exist_ok=True)
            shutil.copy2(item, dest / "data" / item.name)
    db = data_dir / "jarvis.db"
    if db.is_file():
        (dest / "data").mkdir(exist_ok=True)
        src = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        out = sqlite3.connect(dest / "data" / "jarvis.db")
        try:
            src.backup(out)
        finally:
            out.close()
            src.close()
    env = base_dir / ".env"
    if env.is_file():
        shutil.copy2(env, dest / ".env")
    prune(root)
    log.info("data backed up to %s", dest)
    return dest


def prune(root: Path, keep: int = KEEP) -> None:
    old = sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name)[:-keep]
    for p in old:
        shutil.rmtree(p, ignore_errors=True)

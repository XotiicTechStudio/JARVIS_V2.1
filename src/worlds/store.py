"""The Worlds' own SQLite database (separate from JARVIS's). Bots, trades, events and settings.

Location: $WORLDS_DATA, else D:\\JARVIS Files\\Worlds (the user keeps data on D:), else
~/JARVIS Worlds. One writer (this process); WAL so readers never block.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

from worlds.trading.models import Trade

SCHEMA = 2


def data_dir() -> Path:
    env = os.environ.get("WORLDS_DATA")
    if env:
        return Path(env)
    if Path("D:/").exists():
        return Path("D:/JARVIS Files/Worlds")
    return Path.home() / "JARVIS Worlds"


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def _migrate(self) -> None:
        v = self.db.execute("PRAGMA user_version").fetchone()[0]
        if v >= SCHEMA:
            return
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS bots(
            id TEXT PRIMARY KEY, config TEXT NOT NULL,
            created REAL NOT NULL, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS trades(
            id INTEGER PRIMARY KEY, bot TEXT NOT NULL, symbol TEXT NOT NULL,
            direction TEXT NOT NULL,
            qty INTEGER NOT NULL, entry_price REAL NOT NULL, entry_ts TEXT NOT NULL,
            exit_price REAL NOT NULL, exit_ts TEXT NOT NULL, fees REAL NOT NULL,
            pnl REAL NOT NULL, exit_reason TEXT NOT NULL, entry_reason TEXT NOT NULL,
            mode TEXT NOT NULL, source TEXT NOT NULL DEFAULT '');
        CREATE INDEX IF NOT EXISTS trades_bot ON trades(bot, exit_ts);
        CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY, ts TEXT NOT NULL, bot TEXT NOT NULL, kind TEXT NOT NULL,
            text TEXT NOT NULL, price REAL, data TEXT);
        CREATE INDEX IF NOT EXISTS events_bot ON events(bot, id);
        CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS broker_trades(
            id INTEGER PRIMARY KEY, bot TEXT NOT NULL, symbol TEXT NOT NULL, mode TEXT NOT NULL,
            qty INTEGER NOT NULL, entry_price REAL NOT NULL, entry_ts TEXT NOT NULL,
            exit_price REAL NOT NULL, exit_ts TEXT NOT NULL, pnl REAL NOT NULL,
            entry_order TEXT NOT NULL, exit_order TEXT NOT NULL, exit_reason TEXT NOT NULL);
        """)
        self.db.execute(f"PRAGMA user_version={SCHEMA}")

    # --- settings ---------------------------------------------------------------------------
    def get(self, key: str, default: Any = None) -> Any:
        row = self.db.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key: str, value: Any) -> None:
        self.db.execute(
            "INSERT INTO kv(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value)),
        )

    # --- bots -------------------------------------------------------------------------------
    def bots(self) -> list[dict[str, Any]]:
        return [
            json.loads(r["config"])
            for r in self.db.execute("SELECT config FROM bots ORDER BY created")
        ]

    def save_bot(self, cfg: dict[str, Any]) -> None:
        now = time.time()
        self.db.execute(
            "INSERT INTO bots(id, config, created, updated) VALUES(?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET config=excluded.config, updated=excluded.updated",
            (cfg["id"], json.dumps(cfg), now, now),
        )

    def delete_bot(self, bot_id: str) -> None:
        self.db.execute("DELETE FROM bots WHERE id=?", (bot_id,))

    # --- trades -----------------------------------------------------------------------------
    def add_trade(self, t: Trade, source: str = "") -> int:
        cur = self.db.execute(
            "INSERT INTO trades(bot, symbol, direction, qty, entry_price, entry_ts, exit_price, "
            "exit_ts, fees, pnl, exit_reason, entry_reason, mode, source) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                t.bot,
                t.symbol,
                t.direction,
                t.qty,
                t.entry_price,
                t.entry_ts.isoformat(),
                t.exit_price,
                t.exit_ts.isoformat(),
                t.fees,
                round(t.pnl, 4),
                t.exit_reason,
                t.entry_reason,
                t.mode,
                source,
            ),
        )
        return int(cur.lastrowid or 0)

    def trades(
        self, bot: str | None = None, since: str | None = None, limit: int = 1000
    ) -> list[dict[str, Any]]:
        q, args = "SELECT * FROM trades WHERE 1=1", list[Any]()
        if bot:
            q += " AND bot=?"
            args.append(bot)
        if since:
            q += " AND exit_ts>=?"
            args.append(since)
        q += " ORDER BY exit_ts DESC LIMIT ?"
        args.append(max(1, min(limit, 10_000)))
        return [dict(r) for r in self.db.execute(q, args)]

    # --- real broker round trips (Alpaca paper or live), from the broker's own fill prices ------
    def add_broker_trade(self, t: dict[str, Any]) -> int:
        cols = (
            "bot",
            "symbol",
            "mode",
            "qty",
            "entry_price",
            "entry_ts",
            "exit_price",
            "exit_ts",
            "pnl",
            "entry_order",
            "exit_order",
            "exit_reason",
        )
        cur = self.db.execute(
            f"INSERT INTO broker_trades({', '.join(cols)}) VALUES({', '.join('?' * len(cols))})",
            tuple(t[c] for c in cols),
        )
        return int(cur.lastrowid or 0)

    def broker_trades(
        self, mode: str | None = None, since: str | None = None, limit: int = 500
    ) -> list[dict[str, Any]]:
        q, args = "SELECT * FROM broker_trades WHERE 1=1", list[Any]()
        if mode:
            q += " AND mode=?"
            args.append(mode)
        if since:
            q += " AND exit_ts>=?"
            args.append(since)
        q += " ORDER BY exit_ts DESC LIMIT ?"
        args.append(max(1, min(limit, 10_000)))
        return [dict(r) for r in self.db.execute(q, args)]

    # --- events -----------------------------------------------------------------------------
    def add_event(self, e: dict[str, Any]) -> int:
        cur = self.db.execute(
            "INSERT INTO events(ts, bot, kind, text, price, data) VALUES(?,?,?,?,?,?)",
            (
                e["ts"],
                e["bot"],
                e["kind"],
                e["text"][:500],
                e.get("price"),
                json.dumps(e["data"]) if e.get("data") else None,
            ),
        )
        return int(cur.lastrowid or 0)

    def events(
        self, bot: str | None = None, after: int = 0, limit: int = 200
    ) -> list[dict[str, Any]]:
        q, args = "SELECT * FROM events WHERE id>?", list[Any]([after])
        if bot:
            q += " AND bot=?"
            args.append(bot)
        q += " ORDER BY id DESC LIMIT ?"
        args.append(max(1, min(limit, 2000)))
        rows = [dict(r) for r in self.db.execute(q, args)]
        for r in rows:
            r["data"] = json.loads(r["data"]) if r["data"] else None
        return rows[::-1]

    def close(self) -> None:
        self.db.close()

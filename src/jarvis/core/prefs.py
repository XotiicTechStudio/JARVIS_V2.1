"""Small key/value store for choices the user makes in the app (JSON values)."""

from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy.orm import Session

from jarvis.core.clock import utcnow
from jarvis.db.database import Database
from jarvis.db.models import Pref

_KEY = re.compile(r"^[a-z][a-z0-9_.]{0,99}$")


class Prefs:
    def __init__(self, db: Database) -> None:
        self._db = db

    @staticmethod
    def _check(key: str) -> None:
        if not _KEY.match(key):
            raise ValueError(f"bad pref key {key!r}")

    async def get(self, key: str, default: Any = None) -> Any:
        self._check(key)
        row = await self._db.read(lambda s: s.get(Pref, key))
        return default if row is None else json.loads(row.value)

    async def set(self, key: str, value: Any) -> None:
        self._check(key)
        raw = json.dumps(value)
        if len(raw) > 100_000:
            raise ValueError("pref value too large")

        def tx(s: Session) -> None:
            s.merge(Pref(key=key, value=raw, updated_at=utcnow()))

        await self._db.write(tx)

"""Logging: JSON lines to rotating files + readable console output, with secret redaction."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

_SECRET_KV = re.compile(
    r"(?i)((?:api[_-]?key|token|password|passwd|secret|authorization)[\"']?\s*[:=]\s*[\"']?)"
    r"([^\s\"',;}]+)"
)
_SECRET_TOKENS = re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|xi-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{20,})")
_MARK = "_jarvis_handler"


def redact(text: str) -> str:
    text = _SECRET_KV.sub(lambda m: m.group(1) + "***", text)
    return _SECRET_TOKENS.sub("***", text)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact(record.getMessage()),
        }
        if record.exc_info:
            data["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(data, ensure_ascii=False)


class _RedactingConsole(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def setup_logging(log_dir: Path, level: str = "INFO") -> Path:
    """Configure the root logger. Safe to call more than once. Returns the log file path."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "jarvis.log"
    root = logging.getLogger()
    for h in list(root.handlers):
        if getattr(h, _MARK, False):
            root.removeHandler(h)
            h.close()

    file_handler = RotatingFileHandler(
        log_file, maxBytes=5_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(JsonFormatter())
    console = logging.StreamHandler()
    console.setFormatter(_RedactingConsole("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
    for h in (file_handler, console):
        setattr(h, _MARK, True)
        root.addHandler(h)
    root.setLevel(level)
    return log_file

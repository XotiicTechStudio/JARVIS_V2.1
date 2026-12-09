"""Edits .env safely: sets or removes KEY=value lines and keeps everything else (comments,
other keys) as it was. Used by Settings so the user never has to open the file by hand.
Values are written as given; they must be one line."""

from __future__ import annotations

import os
import re
from pathlib import Path

_KEY = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")


def set_values(path: Path, values: dict[str, str | None]) -> None:
    """KEY -> value (None removes the line). Writes via a temp file, then replaces."""
    for k, v in values.items():
        if not _KEY.match(k):
            raise ValueError(f"bad key {k!r}")
        if v is not None and ("\n" in v or "\r" in v):
            raise ValueError("values must be one line")
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        is_value = "=" in line and not line.lstrip().startswith("#")
        key = line.split("=", 1)[0].strip() if is_value else ""
        if key in values:
            seen.add(key)
            if values[key] is not None:
                out.append(f"{key}={values[key]}")
            continue
        out.append(line)
    for k, v in values.items():
        if k not in seen and v is not None:
            out.append(f"{k}={v}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.replace(tmp, path)

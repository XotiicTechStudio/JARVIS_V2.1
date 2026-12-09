"""The model catalog: every model in the Ollama library (ollama.com/library), one row per size.

The library page lists each model's sizes in parameters (8b, 70b, 671b...), its abilities and
when it was updated, but not file sizes. File sizes are estimated from parameters: Ollama's
default 4-bit downloads are about 0.6 GB per billion parameters (checked against qwen3 and
deepseek-r1: 8b = 5.2 GB, 70b = 43 GB, 671b = 404 GB). Sizes we know exactly override that.

A snapshot ships with JARVIS; the user can refresh it from ollama.com (one page, no private
data sent). Community models that are not in the official library are added by hand.
"""

from __future__ import annotations

import html
import json
import math
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import httpx

LIBRARY_URL = "https://ollama.com/library"
SNAPSHOT = Path(__file__).with_name("library_snapshot.json")
GB_PER_BILLION = 0.6
GB_BASE = 0.3

# Exact download sizes read from ollama.com tag pages (2026-12-08).
EXACT_GB: dict[str, float] = {
    "qwen3:0.6b": 0.523, "qwen3:1.7b": 1.4, "qwen3:4b": 2.5, "qwen3:8b": 5.2, "qwen3:14b": 9.3,
    "qwen3:30b": 19, "qwen3:32b": 20, "qwen3:235b": 142,
    "qwen2.5:0.5b": 0.398, "qwen2.5:1.5b": 0.986, "qwen2.5:3b": 1.9, "qwen2.5:7b": 4.7,
    "qwen2.5:14b": 9.0, "qwen2.5:32b": 20, "qwen2.5:72b": 47,
    "llama3.2:1b": 1.3, "llama3.2:3b": 2.0, "llama3.1:8b": 4.9, "llama3.1:70b": 43,
    "llama3.1:405b": 243, "gemma3:270m": 0.292, "gemma3:1b": 0.806, "gemma3:4b": 3.4,
    "gemma3:12b": 8.2, "gemma3:27b": 17, "mistral:7b": 4.4, "mistral-nemo:12b": 7.1,
    "phi4:14b": 9.1, "deepseek-r1:1.5b": 1.1, "deepseek-r1:7b": 4.7, "deepseek-r1:8b": 5.2,
    "deepseek-r1:14b": 9.0, "deepseek-r1:32b": 20, "deepseek-r1:70b": 43,
    "deepseek-r1:671b": 404, "gpt-oss:20b": 14, "gpt-oss:120b": 65,
    "qwen2.5-coder:0.5b": 0.398, "qwen2.5-coder:1.5b": 0.986, "qwen2.5-coder:3b": 1.9,
    "qwen2.5-coder:7b": 4.7, "qwen2.5-coder:14b": 9.0, "qwen2.5-coder:32b": 20,
}


# Total parameters where the "NxMb" rule is far off (billions).
PARAMS_OVERRIDE: dict[str, float] = {"llama4:16x17b": 109, "llama4:128x17b": 400}


@dataclass(frozen=True)
class LibraryModel:
    """One model family as listed on ollama.com/library."""
    name: str
    description: str
    capabilities: tuple[str, ...]
    sizes: tuple[str, ...]
    pulls: int = 0
    updated: str = ""  # ISO date, "" if unknown


# Community models (not in the official library) worth offering.
COMMUNITY: tuple[LibraryModel, ...] = (
    LibraryModel("huihui_ai/qwen3-abliterated", "Qwen3 with refusals removed (community).",
                 ("tools", "thinking", "uncensored"), ("4b", "8b", "14b", "32b")),
    LibraryModel("huihui_ai/qwen2.5-abliterate", "Qwen2.5 with refusals removed (community).",
                 ("tools", "uncensored"), ("7b", "14b", "32b")),
)


@dataclass(frozen=True)
class CatalogEntry:
    """One downloadable model:size, e.g. qwen3:8b."""
    name: str
    family: str
    params_b: float | None  # None: the library lists no size (only "latest")
    size_gb: float | None
    exact: bool
    kind: str  # general / reasoning / coder / vision / uncensored / embedding
    smarts: int | None
    note: str
    capabilities: tuple[str, ...] = field(default_factory=tuple)
    updated: str = ""
    pulls: int = 0


_SPAN = re.compile(r'<span\s+class="([^"]*rounded-md[^"]*)"[^>]*>\s*([^<]+?)\s*</span>')
_PULLS = re.compile(r"<span\s*>\s*([\d.,]+[KMB]?)\s*</span>\s*<span[^>]*>(?:&nbsp;|\s)*Pulls")
_UPDATED = re.compile(r'title="([A-Z][a-z]{2} \d{1,2}, \d{4})')
_DESC = re.compile(r"<p[^>]*>\s*([^<]{3,})</p>")
_NAME = re.compile(r"^[\w.\-]+(/[\w.\-]+)?$")
_SIZE = re.compile(r"^(?:(\d+)x)?(e)?(\d+(?:\.\d+)?)([mbt])$", re.IGNORECASE)


def parse_count(text: str) -> int:
    t = text.replace(",", "").upper()
    mult = {"K": 1e3, "M": 1e6, "B": 1e9}.get(t[-1:], 1)
    try:
        return int(float(t.rstrip("KMB")) * mult)
    except ValueError:
        return 0


def parse_library(page: str) -> list[LibraryModel]:
    """Models from the ollama.com/library HTML. Unknown markup yields fewer models, never
    a crash; names are validated."""
    out: list[LibraryModel] = []
    seen: set[str] = set()
    for chunk in page.split('<a href="/library/')[1:]:
        name = chunk.split('"', 1)[0]
        if name in seen or not _NAME.match(name):
            continue
        body = chunk.split("</li>", 1)[0]
        caps: list[str] = []
        sizes: list[str] = []
        for cls, text in _SPAN.findall(body):
            text = html.unescape(text).strip().lower()
            (sizes if "ddf4ff" in cls else caps).append(text)
        desc = _DESC.search(body)
        pulls = _PULLS.search(body)
        upd = _UPDATED.search(body)
        updated = ""
        if upd:
            try:
                updated = datetime.strptime(upd.group(1), "%b %d, %Y").date().isoformat()
            except ValueError:
                updated = ""
        seen.add(name)
        out.append(LibraryModel(
            name, html.unescape(desc.group(1).strip())[:300] if desc else "",
            tuple(caps), tuple(sizes), parse_count(pulls.group(1)) if pulls else 0, updated))
    return out


def params_of(size: str) -> float | None:
    """'8b' -> 8, '270m' -> 0.27, '8x7b' -> 56, 'e4b' -> ~10 (stored size), '1t' -> 1000."""
    m = _SIZE.match(size.strip())
    if not m:
        return None
    experts, effective, num, unit = m.groups()
    value = float(num) * {"m": 0.001, "b": 1.0, "t": 1000.0}[unit.lower()]
    if experts:  # mixture of experts: shared layers make the total less than N x size
        value *= int(experts) * 0.83
    if effective:  # "effective" params (gemma3n): the file holds about 2.5x more
        value *= 2.5
    return value


def estimate_gb(params_b: float) -> float:
    return round(params_b * GB_PER_BILLION + GB_BASE, 1)


def kind_of(m: LibraryModel) -> str:
    n, caps = m.name.lower(), set(m.capabilities)
    if "embedding" in caps or "embed" in n:
        return "embedding"
    if "uncensored" in caps or any(w in n for w in ("abliterat", "uncensored", "dolphin")):
        return "uncensored"
    if "code" in n or "coder" in n:
        return "coder"
    if "vision" in caps or "-vl" in n or "llava" in n:
        return "vision"
    if "thinking" in caps or n.startswith(("deepseek-r1", "qwq", "phi4-reasoning")):
        return "reasoning"
    return "general"


def smarts_of(params_b: float, updated: str, today: datetime | None = None) -> int:
    """Rough estimate, NOT a benchmark: bigger and newer models are usually smarter."""
    score = 15 * math.log(params_b + 1)
    if updated:
        now = today or datetime.now(UTC)
        try:
            age = (now.date() - datetime.fromisoformat(updated).date()).days
        except ValueError:
            age = 9999
        score += 8 if age <= 180 else 4 if age <= 365 else 0
    return round(score)


def entries(models: list[LibraryModel], today: datetime | None = None) -> list[CatalogEntry]:
    """One entry per downloadable size. Cloud-only models (they run on ollama.com, not this PC)
    are skipped; models listing no size get one 'latest' entry with the size unknown."""
    out: list[CatalogEntry] = []
    for m in [*models, *COMMUNITY]:
        kind = kind_of(m)
        if not m.sizes:
            if "cloud" not in m.capabilities:
                out.append(CatalogEntry(m.name, m.name, None, None, False, kind, None,
                                        m.description, m.capabilities, m.updated, m.pulls))
            continue
        for size in m.sizes:
            name = f"{m.name}:{size}"
            p = PARAMS_OVERRIDE.get(name) or params_of(size)
            if p is None:
                continue
            exact = EXACT_GB.get(name)
            out.append(CatalogEntry(
                name, m.name, p, exact if exact else estimate_gb(p), exact is not None, kind,
                smarts_of(p, m.updated, today), m.description, m.capabilities, m.updated,
                m.pulls))
    return out


@dataclass(frozen=True)
class Library:
    models: list[LibraryModel]
    fetched_at: str  # ISO time of the ollama.com read
    source: str  # "ollama.com" (refreshed) or "built-in snapshot"


def _load(path: Path, source: str) -> Library | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        models = [LibraryModel(d["name"], d.get("description", ""),
                               tuple(d.get("capabilities", ())), tuple(d.get("sizes", ())),
                               int(d.get("pulls", 0)), d.get("updated", ""))
                  for d in data["models"] if _NAME.match(str(d.get("name", "")))]
        return Library(models, str(data.get("fetched_at", "")), source)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save(path: Path, lib: Library) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"fetched_at": lib.fetched_at,
                               "models": [asdict(m) for m in lib.models]}, indent=0),
                   encoding="utf-8")
    tmp.replace(path)


def load_library(cache: Path) -> Library:
    """The user's refreshed list if there is one, else the snapshot shipped with JARVIS."""
    return (_load(cache, "ollama.com") or _load(SNAPSHOT, "built-in snapshot")
            or Library([], "", "none"))


async def fetch_library(cache: Path, transport: httpx.AsyncBaseTransport | None = None) -> Library:
    """Read ollama.com/library now (only when the user asks) and cache it."""
    async with httpx.AsyncClient(timeout=30, transport=transport, follow_redirects=True,
                                 headers={"User-Agent": "JARVIS-model-catalog"}) as client:
        r = await client.get(LIBRARY_URL)
        r.raise_for_status()
    models = parse_library(r.text)
    if len(models) < 20:
        raise ValueError("ollama.com returned an unexpected page; kept the old list")
    lib = Library(models, datetime.now(UTC).isoformat(timespec="seconds"), "ollama.com")
    save(cache, lib)
    return lib

"""The draw tool's checks: what JARVIS may draw, tidied and checked before anything is drawn.

Ported from Roamies' showcase/tauri/sidecar/draw.mjs (https://github.com/KenKaiii/Roamies, Ken Kai,
AGPL-3.0). Changes from the original: Python instead of JavaScript and zod; only the card kinds
JARVIS draws beside his reply (no marks on the real screen, no actions in apps, no edits of what
is drawn); numbers written as text ("12.5") are read as numbers, since small local models often
send them that way. No model-written code ever runs: the renderer only draws these structures.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

LIMITS = {
    "beats": 6,
    "marks": 8,
    "points": 200,
    "nodes": 16,
    "links": 24,
    "columns": 6,
    "rows": 12,
    "bars": 12,
    "events": 10,
    "branches": 8,
    "keys": 8,
    "sources": 8,
    "plots": 4,
    "dots": 12,
    "items": 12,
    "cards_shown": 8,
}
TONES = ("accent", "teal", "amber", "coral", "lilac", "sky", "lime", "red", "white")
# The card kinds JARVIS draws (Roamies has more: photo, molecule, model, map, math, quiz ...).
CARDS = (
    "card",
    "note",
    "list",
    "mindmap",
    "clip",
    "sources",
    "graph",
    "legend",
    "timeline",
    "flow",
    "table",
    "bars",
)
NODE_SHAPES = ("box", "round", "diamond")
CARD_SIZES = ("small", "normal", "large", "full")

Json = Any


# --- a small schema: (type, rules) checked with messages a model can act on --------------------
def _s(lo: int, hi: int) -> tuple[str, int, int]:
    return ("str", lo, hi)


NUM = ("num",)
BOOL = ("bool",)
PAIR = ("pair",)


def _enum(*vals: str) -> tuple[str, tuple[str, ...]]:
    return ("enum", vals)


def _list(item: Any, hi: int, lo: int = 0) -> tuple[str, Any, int, int]:
    return ("list", item, lo, hi)


def _obj(
    req: dict[str, Any], opt: dict[str, Any] | None = None
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    return ("obj", req, opt or {})


TONE = _enum(*TONES)
MARK = _obj(
    {"kind": _enum(*CARDS)},
    {
        "tone": TONE,
        "card_size": _enum(*CARD_SIZES),
        "label": _s(1, 40),
        "text": _s(1, 600),
        "title": _s(1, 60),
        "heading": _s(1, 80),
        "unit": _s(0, 12),
        "dir": _enum("down", "right"),
        "animate": BOOL,
        "items": _list(_s(1, 120), LIMITS["items"]),
        "branches": _list(
            _obj({"text": _s(1, 60)}, {"items": _list(_s(1, 60), 6), "tone": TONE}),
            LIMITS["branches"],
        ),
        "sources": _list(_obj({"name": _s(1, 40), "url": _s(1, 2000)}), LIMITS["sources"]),
        "x_range": PAIR,
        "y_range": PAIR,
        "plots": _list(
            _obj({"points": _list(PAIR, LIMITS["points"], 2)}, {"tone": TONE, "label": _s(0, 30)}),
            LIMITS["plots"],
        ),
        "dots": _list(_obj({"x": NUM, "y": NUM}, {"label": _s(0, 30)}), LIMITS["dots"]),
        "keys": _list(_obj({"tone": TONE, "text": _s(1, 40)}), LIMITS["keys"]),
        "events": _list(_obj({"when": _s(1, 16), "text": _s(1, 60)}), LIMITS["events"]),
        "nodes": _list(
            _obj(
                {"id": _s(1, 16), "text": _s(1, 60)}, {"shape": _enum(*NODE_SHAPES), "tone": TONE}
            ),
            LIMITS["nodes"],
        ),
        "links": _list(
            _obj({"from": _s(1, 16), "to": _s(1, 16)}, {"label": _s(0, 30), "flow": BOOL}),
            LIMITS["links"],
        ),
        "columns": _list(_s(0, 30), LIMITS["columns"]),
        "rows": _list(_list(_s(0, 80), LIMITS["columns"]), LIMITS["rows"]),
        "bars": _list(_obj({"label": _s(1, 30), "value": NUM}, {"tone": TONE}), LIMITS["bars"]),
    },
)
BEAT = _obj({"say": _s(0, 240), "marks": _list(MARK, LIMITS["marks"])})
CALL = _obj({}, {"beats": _list(BEAT, LIMITS["beats"]), "deep": BOOL, "keep": BOOL})


def _num(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    if isinstance(v, str):
        try:
            f = float(v.strip().replace(",", ""))
        except ValueError:
            return None
        return f if math.isfinite(f) else None
    return None


ID_KEYS = ("id", "from", "to")


def shorten(text: str, most: int) -> str:
    """text cut to at most `most` characters, at a word if one is near, ending in an ellipsis."""
    if len(text) <= most:
        return text
    cut = text[: most - 1]
    space = cut.rfind(" ")
    if space >= most * 0.6:
        cut = cut[:space]
    return cut.rstrip(" ,;:-–(") + "…"


def _blank(x: Any) -> bool:
    if x is None:
        return True
    if isinstance(x, dict):
        return not any(v not in (None, "", [], {}) for v in x.values())
    return False


def _check(spec: Any, v: Any, path: str, out: list[str]) -> Any:
    """v checked against spec; problems go to out.

    Returns the value with numbers read and unknown keys dropped."""
    t = spec[0]
    where = path or "the call"
    if t == "str":
        if not isinstance(v, str):
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                v = f"{v:g}"
            else:
                out.append(f"{where}: must be text.")
                return v
        if len(v) < spec[1]:
            out.append(f"{where}: must not be empty.")
        elif len(v) > spec[2]:
            if path.rsplit(".", 1)[-1] in ID_KEYS:  # links point at ids: never cut one
                out.append(f"{where}: at most {spec[2]} characters (it has {len(v)}).")
            else:  # a small model's long line: shortened, not refused (a retry invents facts)
                v = shorten(v, spec[2])
        return v
    if t == "num":
        n = _num(v)
        if n is None:
            out.append(f"{where}: must be a number.")
            return v
        return n
    if t == "bool":
        if not isinstance(v, bool):
            out.append(f"{where}: must be true or false.")
        return v
    if t == "pair":
        if not (isinstance(v, list) and len(v) == 2 and all(_num(x) is not None for x in v)):
            out.append(f"{where}: must be two numbers, [x, y].")
            return v
        return [_num(x) for x in v]
    if t == "enum":
        if v not in spec[1]:
            out.append(f"{where}: must be one of {', '.join(spec[1])}.")
        return v
    if t == "list":
        if not isinstance(v, list):
            out.append(f"{where}: must be a list.")
            return v
        v = [x for x in v if not _blank(x)]  # placeholders like {} or {"text": ""}
        if len(v) < spec[2]:
            out.append(f"{where}: needs at least {spec[2]} items.")
        if len(v) > spec[3]:
            out.append(f"{where}: at most {spec[3]} items (it has {len(v)}).")
        return [_check(spec[1], x, f"{path}.{i}", out) for i, x in enumerate(v[: spec[3]])]
    if t == "obj":
        if not isinstance(v, dict):
            out.append(f"{where}: must be an object.")
            return v
        res = {}
        for k, s in spec[1].items():
            if k not in v or v[k] is None:
                out.append(f"{path + '.' if path else ''}{k}: is missing.")
            else:
                res[k] = _check(s, v[k], f"{path + '.' if path else ''}{k}", out)
        for k, s in spec[2].items():
            if k in v and v[k] is not None:
                res[k] = _check(s, v[k], f"{path + '.' if path else ''}{k}", out)
        return res
    raise ValueError(f"unknown spec {t}")


# --- tidying what models send before it is checked ---------------------------------------------
BEAT_KEYS = {"say", "marks", "wait"}
CALL_KEYS = {"target", "beats", "edit", "deep", "keep"}
SHAPED = {
    "items",
    "branches",
    "sources",
    "x_range",
    "y_range",
    "plots",
    "dots",
    "keys",
    "events",
    "nodes",
    "links",
    "columns",
    "rows",
    "bars",
    "marks",
    "beats",
}


def loosen(s: str) -> str | None:
    """Near-JSON as free models write it ('single quotes', True/False/None, unquoted keys,
    trailing commas)
    turned into JSON. None when it isn't that."""
    out: list[str] = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c in "\"'":
            j, buf = i + 1, []
            while j < n and s[j] != c:
                if s[j] == "\\" and j + 1 < n:
                    j += 1
                    buf.append("'" if s[j] == "'" else "\\" + s[j])
                elif s[j] == '"':
                    buf.append('\\"')
                elif s[j] < " ":
                    buf.append(json.dumps(s[j])[1:-1])
                else:
                    buf.append(s[j])
                j += 1
            if j >= n:
                return None
            out.append('"' + "".join(buf) + '"')
            i = j + 1
        elif re.match(r"[A-Za-z_$]", c):
            word = re.match(r"[\w$]+", s[i:]).group(0)  # type: ignore[union-attr]
            after = s[i + len(word) :].lstrip()[:1]
            lit = {
                "True": "true",
                "False": "false",
                "None": "null",
                "true": "true",
                "false": "false",
                "null": "null",
            }.get(word)
            if after == ":":
                out.append(json.dumps(word))
            elif lit:
                out.append(lit)
            else:
                return None
            i += len(word)
        elif c == "," and re.match(r"\s*[\]}]", s[i + 1 :]):
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def unjson(v: Json, depth: int = 0) -> Json:
    """A list or object sent as text: strict JSON, near-JSON, in a ```code fence```, or JSON
    inside a JSON string. Anything else stays the text it was."""
    if not isinstance(v, str):
        return v
    s = re.sub(r"^```[\w-]*\s*([\s\S]*?)\s*```$", r"\1", v.strip())
    if depth < 2 and re.fullmatch(r'"[\s\S]*"', s):
        try:
            x = unjson(json.loads(s), depth + 1)
        except ValueError:
            return v
        return v if isinstance(x, str) else x
    if not re.match(r"^[\[{]", s):
        return v
    try:
        return json.loads(s)
    except ValueError:
        pass
    fixed = loosen(s)
    try:
        x = None if fixed is None else json.loads(fixed)
    except ValueError:
        return v
    return x if isinstance(x, (dict, list)) else v


def _parsed(o: dict[str, Json]) -> dict[str, Json]:
    return {k: unjson(v) if k in SHAPED else v for k, v in o.items()}


def _as_vec(v: Json) -> Json:
    if not isinstance(v, dict):
        return v
    if "x" in v and "y" in v:
        return [v[k] for k in ("x", "y", "z") if k in v]
    if "min" in v and "max" in v:
        return [v["min"], v["max"]]
    if _num(v.get("from")) is not None and _num(v.get("to")) is not None:
        return [v["from"], v["to"]]
    return v


def _as_text(v: Json) -> Json:
    return v["text"] if isinstance(v, dict) and isinstance(v.get("text"), str) else v


def _fix_shapes(m: dict[str, Json]) -> dict[str, Json]:
    out = _parsed(m)
    for k in ("x_range", "y_range"):
        if k in out:
            out[k] = _as_vec(out[k])
    if isinstance(out.get("plots"), list):
        out["plots"] = [
            {**p, "points": [_as_vec(q) for q in p["points"]]}
            if isinstance(p, dict) and isinstance(p.get("points"), list)
            else p
            for p in out["plots"]
        ]
    if isinstance(out.get("items"), list):
        out["items"] = [_as_text(x) for x in out["items"]]
    if isinstance(out.get("branches"), list):
        out["branches"] = [
            {**b, "items": [_as_text(x) for x in b["items"]]}
            if isinstance(b, dict) and isinstance(b.get("items"), list)
            else b
            for b in out["branches"]
        ]
    if isinstance(out.get("rows"), list):
        cols = out["columns"] if isinstance(out.get("columns"), list) else []
        out["rows"] = [
            ([r[c] for c in cols] if cols and all(c in r for c in cols) else list(r.values()))
            if isinstance(r, dict)
            else r
            for r in out["rows"]
        ]
        out["rows"] = [
            [
                (
                    ""
                    if c is None
                    else c
                    if isinstance(c, str)
                    else f"{c:g}"
                    if isinstance(c, (int, float)) and not isinstance(c, bool)
                    else str(c)
                )
                for c in r
            ]
            if isinstance(r, list)
            else r
            for r in out["rows"]
        ]
    return out


def _tidy_mark(m: Json) -> Json:
    if isinstance(m, str) and m.strip():  # a bare kind
        return {"kind": m.strip()}
    if not isinstance(m, dict):
        return m
    m = {k: v for k, v in m.items() if v != ""}  # an empty field is one left out
    m = _fix_shapes(m)
    if (
        m.get("kind") == "card"
        and not m.get("text")
        and not m.get("heading")
        and isinstance(m.get("title"), str)
    ):
        m = {**m, "heading": m["title"]}
    return m


def _tidy_beat(b: Json) -> Json:
    if not isinstance(b, dict):
        return b
    b = _parsed(b)
    extra = {k: v for k, v in b.items() if k not in BEAT_KEYS}
    marks = b.get("marks") or []
    if extra and isinstance(marks, list):  # a lone mark's fields on its beat
        if not marks and extra.get("kind"):
            marks = [extra]
        elif (
            len(marks) == 1
            and isinstance(marks[0], dict)
            and (not extra.get("kind") or extra["kind"] == marks[0].get("kind"))
        ):
            marks = [{**extra, **marks[0]}]
    say = b.get("say") if isinstance(b.get("say"), str) else ""
    if not isinstance(marks, list):
        return {"say": say, "marks": marks}
    marks = [_tidy_mark(x) for x in marks]
    for m in marks:  # a card without a title takes it from what he says with it
        if isinstance(m, dict) and not str(m.get("title") or "").strip() and say.strip():
            m["title"] = shorten(say.strip().rstrip(".!:"), 60)
    return {"say": say, "marks": marks}


def tidy_draw(a: Json) -> Json:
    a = unjson(a)
    if isinstance(a, dict):
        a = _parsed(a)
    if (
        isinstance(a, dict) and "beats" not in a and isinstance(a.get("kind"), str)
    ):  # a lone mark as the call
        a = {**a, "beats": [{"marks": []}]}
    if isinstance(a, list):  # marks or beats sent bare
        a = {"beats": a if a and isinstance(a[0], dict) and "marks" in a[0] else [{"marks": a}]}
    if not isinstance(a, dict) or not isinstance(a.get("beats"), list):
        return a
    extra = {k: v for k, v in a.items() if k not in CALL_KEYS and k != "say"}
    beats = a["beats"]
    if extra and len(beats) == 1 and isinstance(beats[0], dict):
        beats = [{**extra, **beats[0]}]
    if (
        isinstance(a.get("say"), str)
        and beats
        and isinstance(beats[0], dict)
        and not isinstance(beats[0].get("say"), str)
    ):
        beats = [{**beats[0], "say": a["say"]}, *beats[1:]]
    return {k: v for k, v in a.items() if k in CALL_KEYS} | {
        "beats": [_tidy_beat(b) for b in beats]
    }


# --- checks the schema can't say ---------------------------------------------------------------
def edit_distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        nxt = [i]
        for j in range(1, len(b) + 1):
            nxt.append(min(row[j] + 1, nxt[j - 1] + 1, row[j - 1] + (a[i - 1] != b[j - 1])))
        row = nxt
    return row[len(b)]


def _clean_id(s: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def near_id(ident: str, ids: list[str]) -> str | None:
    """The closest id, when a model writes "node-1" for "node1": a suggestion, never a swap."""
    c = _clean_id(ident)
    if not c:
        return None
    best, bd = None, math.inf
    for k in ids:
        d = edit_distance(c, _clean_id(k))
        if d < bd:
            best, bd = k, d
    mx = 0 if len(c) <= 2 else max(1, len(c) // 3)
    return best if best and best != ident and bd <= mx else None


def _quoted(xs: list[str]) -> str:
    return ", ".join(f'"{x}"' for x in xs)


def _id_problems(items: list[dict[str, Any]], what: str) -> list[str]:
    seen: set[str] = set()
    out = []
    for n in items:
        if n["id"] in seen:
            out.append(f'two {what} share the id "{n["id"]}"; give each its own.')
        seen.add(n["id"])
    return out


def check_flow(m: dict[str, Any]) -> list[str]:
    nodes, links = m.get("nodes") or [], m.get("links") or []
    ids = [n["id"] for n in nodes]
    if len(nodes) < 2:
        return ["needs nodes (at least 2, each {id, text})."]
    out = _id_problems(nodes, "nodes")
    if not links:
        out.append("needs links (each {from, to}: the ids of two nodes).")
    for k, ln in enumerate(links, 1):
        for end in (ln["from"], ln["to"]):
            if end not in ids:
                s = near_id(end, ids)
                hint = f'; did you mean "{s}"' if s else ""
                out.append(f'link {k}: no node has the id "{end}"{hint} (nodes: {_quoted(ids)}).')
        if ln["from"] == ln["to"]:
            out.append(f'link {k} goes from "{ln["from"]}" to itself.')
    return out


def _check_table(m: dict[str, Any]) -> list[str]:
    cols = len(m.get("columns") or [])
    out = []
    if cols < 2:
        out.append("needs columns (2 to 6 headings).")
    if not m.get("rows"):
        out.append("needs rows (each a list of cells, one per column).")
    if cols >= 2:
        for k, r in enumerate(m.get("rows") or [], 1):
            if len(r) != cols:
                s = "" if len(r) == 1 else "s"
                out.append(
                    f"row {k} has {len(r)} cell{s} but there are {cols} columns; give every "
                    'row one cell per column ("" for an empty one).'
                )
    return out


def _check_bars(m: dict[str, Any]) -> list[str]:
    bars = m.get("bars") or []
    if len(bars) < 2:
        return ["needs bars (at least 2, each {label, value})."]
    out = [
        f'bar {k} ("{b["label"]}"): value must be 0 or more (for values below zero use graph).'
        for k, b in enumerate(bars, 1)
        if not (isinstance(b["value"], float) and b["value"] >= 0)
    ]
    if not out and not any(b["value"] > 0 for b in bars):
        out.append("every value is 0; at least one bar needs a value above 0.")
    return out


def check_draw(args: dict[str, Any]) -> list[str]:
    """Everything wrong with a checked call that the schema can't say, as lines for the model.

    [] when it is fine."""
    out: list[str] = []
    beats = args.get("beats") or []
    if not beats:
        out.append("Give beats to draw: [{say, marks: [...]}].")
    for i, b in enumerate(beats, 1):
        if not b["say"].strip() and not b["marks"]:
            out.append(f"beat {i}: needs say or marks.")
        for j, m in enumerate(b["marks"], 1):
            kind = m["kind"]
            where = f"beat {i} mark {j} ({kind})"

            def need(ok: Any, what: str, where: str = where) -> None:
                if not ok:
                    out.append(f"{where}: needs {what}.")

            if kind == "card":
                need(m.get("text") or m.get("heading"), "text or heading")
            elif kind == "note":
                need(m.get("text"), "text")
            elif kind == "list":
                need(m.get("items"), "items")
            elif kind == "clip":
                need(m.get("title") and m.get("text"), "title and text")
            elif kind == "sources":
                need(m.get("sources"), "sources")
            elif kind == "graph":
                need(m.get("plots") or m.get("dots"), "plots or dots")
            elif kind == "mindmap":
                need(len(m.get("branches") or []) >= 2, "branches (at least 2, each {text, items})")
            elif kind == "legend":
                need(m.get("keys"), "keys")
            elif kind == "timeline":
                need(len(m.get("events") or []) >= 2, "events (at least 2)")
            elif kind == "flow":
                out.extend(f"{where}: {s}" for s in check_flow(m))
            elif kind == "table":
                out.extend(f"{where}: {s}" for s in _check_table(m))
            elif kind == "bars":
                out.extend(f"{where}: {s}" for s in _check_bars(m))
            for k, src in enumerate(m.get("sources") or [], 1):
                if not re.match(r"^https?://", src["url"]):
                    out.append(f"{where}: source {k} url must start with http:// or https://.")
    return out


# --- the result --------------------------------------------------------------------------------
@dataclass
class Drawing:
    beats: list[dict[str, Any]] = field(default_factory=list)
    deep: bool = False
    keep: bool = False

    def marks(self) -> list[dict[str, Any]]:
        return [m for b in self.beats for m in b["marks"]]


def validate(raw: Json) -> tuple[Drawing | None, list[str]]:
    """Tidy and check a draw call.

    (drawing, []) when it can be drawn; (None, problems) when it can't."""
    a = tidy_draw(raw)
    problems: list[str] = []
    if not isinstance(a, dict):
        return None, ["draw takes an object: {beats: [{say, marks: [...]}]}."]
    checked = _check(CALL, a, "", problems)
    if problems:
        return None, problems
    problems = check_draw(checked)
    if problems:
        return None, problems
    return Drawing(
        beats=checked.get("beats", []),
        deep=bool(checked.get("deep")),
        keep=bool(checked.get("keep")),
    ), []


# --- reading time and flow layers --------------------------------------------------------------
NOT_READ = {"kind", "tone", "card_size", "id", "url", "points", "dir"}


def _words_in(v: Any, key: str = "") -> int:
    if key in NOT_READ:
        return 0
    if isinstance(v, str):
        return len(v.split())
    if isinstance(v, list):
        return sum(_words_in(x) for x in v)
    if isinstance(v, dict):
        return sum(_words_in(x, k) for k, x in v.items())
    return 0


def read_secs(marks: list[dict[str, Any]]) -> int:
    """How long a card stays: as long as its words take to read (200 a minute), 3 to 30 seconds."""
    words = sum(_words_in(m) for m in marks if m.get("kind") in CARDS)
    return min(30, max(3, round(words / 3.3))) if words else 0


def flow_layers(nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> dict[str, Any]:
    """Layers for a checked flow, top to bottom (or left to right).

    Returns {layers: [[id ...] ...], via: {link index: [id ...]}, back: [link index ...]}. A link
    that closes a loop is turned round for layering; a link that skips layers passes a placeholder
    ("~3.1") in each one so it gets its own lane. Nodes in a layer are ordered to keep links from
    crossing."""
    ids = [n["id"] for n in nodes]
    outs: dict[str, list[dict[str, Any]]] = {i: [] for i in ids}
    edges = [
        {"k": k, "a": ln["from"], "b": ln["to"]}
        for k, ln in enumerate(links)
        if ln["from"] != ln["to"] and ln["from"] in outs and ln["to"] in outs
    ]
    for e in edges:
        outs[e["a"]].append(e)
    state: dict[str, int] = {}
    back: set[int] = set()

    def visit(i: str) -> None:
        state[i] = 1
        for e in outs[i]:
            st = state.get(e["b"])
            if st == 1:
                back.add(e["k"])
            elif not st:
                visit(e["b"])
        state[i] = 2

    fed = {e["b"] for e in edges}
    for i in [x for x in ids if x not in fed] + ids:
        if not state.get(i):
            visit(i)
    dag = [{"k": e["k"], "a": e["b"], "b": e["a"]} if e["k"] in back else e for e in edges]
    rank = dict.fromkeys(ids, 0)
    for _ in ids:
        moved = False
        for e in dag:
            if rank[e["b"]] < rank[e["a"]] + 1:
                rank[e["b"]] = rank[e["a"]] + 1
                moved = True
        if not moved:
            break
    into = {e["b"] for e in dag}
    for i in ids:
        if i in into:
            continue
        kids = [rank[e["b"]] for e in dag if e["a"] == i]
        if kids:
            rank[i] = min(kids) - 1
    depth = max(rank.values()) + 1
    layers: list[list[str]] = [[] for _ in range(depth)]
    via: dict[int, list[str]] = {}
    segs: list[tuple[str, str]] = []
    for i in ids:
        layers[rank[i]].append(i)
    for e in dag:
        chain = [e["a"]]
        for r in range(rank[e["a"]] + 1, rank[e["b"]]):
            d = f"~{e['k']}.{r}"
            layers[r].append(d)
            chain.append(d)
        chain.append(e["b"])
        if len(chain) > 2:
            via[e["k"]] = chain[1:-1]
        segs.extend((chain[j - 1], chain[j]) for j in range(1, len(chain)))
    pos: dict[str, int] = {}

    def index() -> None:
        for layer in layers:
            for j, x in enumerate(layer):
                pos[x] = j

    index()
    for sweep in range(4):
        down = sweep % 2 == 0
        order = range(1, depth) if down else range(depth - 2, -1, -1)
        for r in order:
            near = set(layers[r + (-1 if down else 1)])

            def mid(x: str, near: set[str] = near, down: bool = down) -> float:
                if down:
                    ns = [pos[a] for a, b in segs if b == x and a in near]
                else:
                    ns = [pos[b] for a, b in segs if a == x and b in near]
                return sum(ns) / len(ns) if ns else pos[x]

            want = {x: mid(x) for x in layers[r]}
            layers[r].sort(key=lambda x: (want[x], pos[x]))
            index()
    return {"layers": layers, "via": via, "back": sorted(back)}

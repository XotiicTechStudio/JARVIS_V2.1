"""Coding tools: JARVIS reads his own source (to know what he is), writes any code into
D:\\JARVIS Code with a coding model, and proposes fixes to himself.

Rules enforced here (not in prompts):
- reading his own code is read-only and stays inside the project (no .env, data, logs, .venv);
- new code is only written inside code_dir and never overwrites a file (adds " (2)");
- a self-fix is first a proposal (new file + diff in code_dir/Self Fixes); applying it to his
  own source and running scripts need the user's click in Approvals.
"""

from __future__ import annotations

import asyncio
import difflib
import hashlib
import re
import subprocess
import sys
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from jarvis.core.permissions import Risk, Tag
from jarvis.tools.base import Param, Tool, ToolBox

CODER_MODEL = "qwen2.5-coder:7b"
READ_MAX = 60_000
CODE_MAX = 120_000
RUN_TIMEOUT_S = 60
OWN_DIRS = ("src", "desktop", "docs", "tests")
SKIP_PARTS = {".venv", "bin", "obj", "data", "logs", "__pycache__", ".git", "node_modules"}
TEXT_EXT = {".py", ".cs", ".xaml", ".md", ".toml", ".json", ".txt", ".bat", ".csproj", ".ini"}

CODER_SYSTEM = (
    "You are an expert programmer working for JARVIS. Write complete, working code for exactly "
    "what is asked. No lecturing, no refusing ordinary coding tasks, no placeholders or TODOs. "
    "Reply with one fenced code block containing the whole file, then at most two short "
    "sentences on how to run it.")

Generate = Callable[[str, str], Awaitable[str]]  # (system, prompt) -> reply text


def own_root() -> Path:
    return Path(__file__).resolve().parents[3]  # src/jarvis/tools/code.py -> project root


def own_path(root: Path, rel: str) -> Path:
    """A file or folder of JARVIS's own source, or ValueError."""
    p = (root / rel.strip().lstrip("/\\")).resolve()
    if not p.is_relative_to(root.resolve()):
        raise ValueError("that is outside my own code")
    parts = p.relative_to(root.resolve()).parts
    if p != root.resolve() and (parts[0] not in OWN_DIRS and len(parts) > 1
                                or SKIP_PARTS & set(parts) or p.name.startswith(".env")):
        raise ValueError("that folder is off limits (secrets, data, builds)")
    return p


def safe_name(name: str) -> str:
    """'tools/my bot.py' -> a relative path with safe parts only."""
    parts = [re.sub(r"[^\w\-. ]", "", x).strip(" .") for x in re.split(r"[\\/]+", name)]
    parts = [x for x in parts if x and x != ".."][:4]
    if not parts:
        raise ValueError("give the file a name, like hello.py")
    return "/".join(parts)


def free_path(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(2, 1000):
        p = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not p.exists():
            return p
    raise ValueError("too many files with that name")


def extract_code(reply: str) -> str:
    blocks = re.findall(r"```[\w+#.-]*\n(.*?)```", reply, re.S)
    if blocks:
        return max(blocks, key=len).rstrip() + "\n"
    return reply.strip() + "\n"


def install(box: ToolBox, generate: Generate, code_dir: Path, root: Path | None = None) -> None:
    root = (root or own_root()).resolve()
    fixes = code_dir / "Self Fixes"

    async def list_own(a: dict[str, Any]) -> str:
        folder = own_path(root, a.get("folder") or "")
        if not folder.is_dir():
            return f"Not found: {a.get('folder')} is not a folder of mine."
        out = []
        for p in sorted(folder.rglob("*")):
            rel = p.relative_to(root)
            if p.is_file() and p.suffix in TEXT_EXT and not SKIP_PARTS & set(rel.parts) \
                    and (rel.parts[0] in OWN_DIRS or len(rel.parts) == 1):
                out.append(f"{rel.as_posix()} ({p.stat().st_size // 1024 + 1} KB)")
            if len(out) >= 150:
                out.append("... (more; pick a smaller folder)")
                break
        return "My files:\n" + "\n".join(out) if out else "No files there."

    async def read_own(a: dict[str, Any]) -> str:
        p = own_path(root, a["path"])
        if not p.is_file() or p.suffix not in TEXT_EXT:
            return f"Not found: {a['path']} is not a text file of mine."
        text = p.read_text(encoding="utf-8", errors="replace")
        cut = "" if len(text) <= READ_MAX else f"\n... (cut at {READ_MAX} characters)"
        return f"{p.relative_to(root).as_posix()}:\n{text[:READ_MAX]}{cut}"

    async def write_code(a: dict[str, Any]) -> str:
        rel = safe_name(a["name"])
        reply = await generate(CODER_SYSTEM, a["task"])
        code = extract_code(reply)
        if len(code) > CODE_MAX:
            return "Not done: the generated code was too large."
        path = free_path(code_dir / rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code, encoding="utf-8")
        tail = reply[reply.rfind("```") + 3:].strip()[:300] if "```" in reply else ""
        return (f"Wrote {code.count(chr(10))} lines to {path}." + (f" {tail}" if tail else ""))

    async def self_fix(a: dict[str, Any]) -> str:
        p = own_path(root, a["path"])
        if not p.is_file() or p.suffix not in TEXT_EXT:
            return f"Not found: {a['path']} is not a text file of mine."
        old = p.read_text(encoding="utf-8")
        if len(old) > READ_MAX:
            return "Not done: that file is too big to rewrite in one go; pick a smaller one."
        rel = p.relative_to(root).as_posix()
        reply = await generate(
            CODER_SYSTEM + " You are fixing a file of the JARVIS app itself: keep everything "
            "that works, change only what the request needs, return the WHOLE file.",
            f"File {rel}:\n```\n{old}\n```\n\nChange needed: {a['problem']}")
        new = extract_code(reply)
        diff = "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                            f"a/{rel}", f"b/{rel}"))
        if not diff:
            return "No change: the coder found nothing to change."
        fid = datetime.now().strftime("%Y%m%d-%H%M%S")
        d = fixes / fid
        d.mkdir(parents=True, exist_ok=True)
        (d / "file.txt").write_text(new, encoding="utf-8")
        (d / "change.diff").write_text(diff, encoding="utf-8")
        (d / "target.txt").write_text(
            rel + "\n" + hashlib.sha256(old.encode()).hexdigest() + "\n", encoding="utf-8")
        added = sum(1 for x in diff.splitlines() if x.startswith("+") and not x.startswith("+++"))
        removed = sum(1 for x in diff.splitlines() if x.startswith("-")
                      and not x.startswith("---"))
        return (f"Fix proposal {fid} for {rel}: +{added} -{removed} lines, saved in {d}. "
                f"Use apply_self_fix with id {fid} to apply it (needs the user's approval); "
                "it takes effect after a restart.")

    async def apply_fix(a: dict[str, Any]) -> str:
        fid = a["id"]
        if not re.fullmatch(r"\d{8}-\d{6}", fid):
            return "Not done: bad fix id."
        d = fixes / fid
        if not (d / "target.txt").is_file():
            return f"Not done: no fix proposal {fid}."
        rel, digest = (d / "target.txt").read_text(encoding="utf-8").split()[:2]
        p = own_path(root, rel)
        cur = p.read_text(encoding="utf-8")
        if hashlib.sha256(cur.encode()).hexdigest() != digest:
            return "Not done: the file changed since the proposal; make a new one."
        (d / "backup.txt").write_text(cur, encoding="utf-8")
        p.write_text((d / "file.txt").read_text(encoding="utf-8"), encoding="utf-8")
        return (f"Applied fix {fid} to {rel} (backup in {d}). Restart JARVIS to use it; "
                "if anything breaks, the backup restores it.")

    async def run_code(a: dict[str, Any]) -> str:
        p = (code_dir / safe_name(a["name"])).resolve()
        if not p.is_relative_to(code_dir.resolve()) or not p.is_file() or p.suffix != ".py":
            return "Not done: only .py files in the JARVIS Code folder can be run."

        def go() -> subprocess.CompletedProcess[str]:
            # the user approved this run in Approvals (Risk.ASK + unknown_code)
            return subprocess.run([sys.executable, "-I", str(p)], cwd=p.parent,  # noqa: S603
                                  capture_output=True, text=True, timeout=RUN_TIMEOUT_S,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            r = await asyncio.to_thread(go)
        except subprocess.TimeoutExpired:
            return f"Stopped after {RUN_TIMEOUT_S} s (it was still running)."
        out = (r.stdout + ("\n[errors]\n" + r.stderr if r.stderr else ""))[-3000:]
        return f"Exit code {r.returncode}.\n{out}".strip()

    tools = [
        Tool("list_own_code", "List the files of your own source code (folders: src, desktop, "
             "docs, tests) to learn how you work.", Risk.SAFE, list_own,
             {"folder": Param("string", "Folder, e.g. src/jarvis/voice", max_len=200)}, (),
             summary=lambda a: f"List my code {a.get('folder') or ''}"),
        Tool("read_own_code", "Read one of your own source files, e.g. src/jarvis/engine.py.",
             Risk.SAFE, read_own, {"path": Param("string", "File path", max_len=200)},
             ("path",), summary=lambda a: f"Read my code {a['path']}"),
        Tool("write_code", "Write a new program or script of any kind with the coding model; "
             "it is saved in D:\\JARVIS Code. Describe the task fully.", Risk.MONITOR,
             write_code,
             {"name": Param("string", "File name with extension, e.g. bot/main.py",
                            max_len=120),
              "task": Param("string", "What the code must do", max_len=4000)},
             ("name", "task"), summary=lambda a: f"Write code {a['name']}"),
        Tool("propose_self_fix", "Ask the coding model to change one of your own files; makes "
             "a proposal (diff) the user can approve.", Risk.MONITOR, self_fix,
             {"path": Param("string", "Own file, e.g. src/jarvis/core/chat.py", max_len=200),
              "problem": Param("string", "What to fix or add", max_len=3000)},
             ("path", "problem"), summary=lambda a: f"Propose fix to {a['path']}"),
        Tool("apply_self_fix", "Apply a fix proposal to your own code (waits for the user's "
             "approval).", Risk.ASK, apply_fix,
             {"id": Param("string", "Proposal id like 20261209-101500", max_len=20)},
             ("id",), tags=frozenset({Tag.UNKNOWN_CODE}),
             summary=lambda a: f"Apply self-fix {a['id']}"),
        Tool("run_code", "Run a Python script from D:\\JARVIS Code (waits for the user's "
             "approval; 60 s limit) and report its output.", Risk.ASK, run_code,
             {"name": Param("string", "Script name in JARVIS Code, e.g. hello.py",
                            max_len=120)},
             ("name",), tags=frozenset({Tag.UNKNOWN_CODE}),
             summary=lambda a: f"Run {a['name']}"),
    ]
    for t in tools:
        box.add(t)

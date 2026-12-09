"""Coding tools with a fake coder model."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.tools import code
from jarvis.tools.base import ToolBox


@pytest.fixture
def own(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("x = 1\nprint(x)\n", encoding="utf-8")
    (root / ".env").write_text("SECRET=1", encoding="utf-8")
    (root / "data").mkdir()
    (root / "data" / "db.txt").write_text("private", encoding="utf-8")
    return root


async def make(services, tmp_path: Path, own: Path, reply: str) -> tuple[ToolBox, Path]:
    async def gen(system: str, prompt: str) -> str:
        return reply

    box = ToolBox(services.permissions)
    out = tmp_path / "code"
    code.install(box, gen, out, own)
    return box, out


async def test_reads_own_code_but_not_secrets(services, tmp_path, own) -> None:
    box, _ = await make(services, tmp_path, own, "")
    assert "x = 1" in await box.call("read_own_code", {"path": "src/a.py"})
    assert "src/a.py" in await box.call("list_own_code", {})
    for bad in (".env", "data/db.txt", "../../etc/passwd"):
        r = await box.call("read_own_code", {"path": bad})
        assert "SECRET" not in r and "private" not in r


async def test_write_code_never_overwrites(services, tmp_path, own) -> None:
    box, out = await make(services, tmp_path, own, "Here:\n```python\nprint('hi')\n```\nRun it.")
    await box.call("write_code", {"name": "../evil/hi.py", "task": "say hi"})
    await box.call("write_code", {"name": "hi.py", "task": "say hi"})
    files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*.py"))
    assert files == ["evil/hi.py", "hi (2).py"] or files == ["evil/hi.py", "hi.py"]
    assert (out / "evil" / "hi.py").read_text() == "print('hi')\n"
    assert not (tmp_path / "evil").exists()


async def test_self_fix_is_a_proposal_until_approved(services, tmp_path, own) -> None:
    box, out = await make(services, tmp_path, own, "```python\nx = 2\nprint(x)\n```")
    r = await box.call("propose_self_fix", {"path": "src/a.py", "problem": "use 2"})
    assert "+1 -1" in r
    assert (own / "src" / "a.py").read_text() == "x = 1\nprint(x)\n"  # untouched
    fid = r.split("Fix proposal ")[1].split()[0]
    r2 = await box.call("apply_self_fix", {"id": fid})
    assert "approval" in r2.lower()  # waits in Approvals; JARVIS can't approve it
    assert (own / "src" / "a.py").read_text() == "x = 1\nprint(x)\n"


def test_extract_code() -> None:
    assert code.extract_code("a\n```py\nA\n```\n```\nBBBB\n```") == "BBBB\n"
    assert code.extract_code("just text") == "just text\n"

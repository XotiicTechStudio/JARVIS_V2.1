"""Skills: how-to memory (after Roamies' skills.mjs, AGPL-3.0, see THIRD_PARTY_NOTICES.md).

"Remember how to do this" saves the steps that worked as <skills>/<slug>/SKILL.md (name and
one-line description up top, then the steps). Next time JARVIS lists his skills, reads the one
that fits and follows it. Keys and tokens are blanked before saving; nothing is installed from the
internet here.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

MAX_DESC = 200
MAX_STEPS = 6000
# things that look like secrets: long key-ish runs, "password: x", bearer tokens
SECRET = re.compile(r"(?i)\b(sk-[a-z0-9_-]{12,}|gh[pousr]_[a-z0-9]{20,}|xox[abpr]-[a-z0-9-]{10,}|"
                    r"bearer\s+[a-z0-9._-]{16,}|(?:password|passwd|token|api[_ ]?key|secret)"
                    r"\s*[:=]\s*\S+)")


class SkillError(ValueError):
    pass


@dataclass(frozen=True)
class Skill:
    slug: str
    name: str
    description: str
    steps: str


def one_line(text: str, n: int) -> str:
    return " ".join(str(text or "").split())[:n]


def slug_of(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48]
    if not s:
        raise SkillError("a skill needs a name of letters or numbers")
    return s


def redact(text: str) -> str:
    return SECRET.sub("[removed]", text)


def parse(text: str, fallback: str = "") -> Skill:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    head: dict[str, str] = {}
    body = text
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            v = v.strip()
            try:
                v = json.loads(v) if v.startswith('"') else v
            except ValueError:
                pass
            head[k.strip().lower()] = str(v)
    name = one_line(head.get("name") or fallback, 60)
    return Skill(slug_of(name or fallback or "skill"), name,
                 one_line(head.get("description", ""), MAX_DESC), body.strip())


def render(s: Skill) -> str:
    return (f"---\nname: {json.dumps(s.name)}\ndescription: {json.dumps(s.description)}\n---\n\n"
            f"{s.steps.strip()}\n")


class Skills:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _file(self, slug: str) -> Path:
        return self.root / slug / "SKILL.md"

    def list(self) -> list[Skill]:
        out: list[Skill] = []
        if not self.root.is_dir():
            return out
        for d in sorted(self.root.iterdir(), key=lambda p: -p.stat().st_mtime):
            f = d / "SKILL.md"
            if f.is_file():
                try:
                    out.append(parse(f.read_text(encoding="utf-8"), d.name))
                except (OSError, SkillError):
                    continue
        return out

    def find(self, name: str) -> Skill | None:
        want = slug_of(name)
        skills = self.list()
        hit = next((s for s in skills if s.slug == want), None)
        if hit is None:   # "post a clip" finds "post-a-clip-to-discord"
            hit = next((s for s in skills if want in s.slug or s.slug in want), None)
        return hit

    def save(self, name: str, description: str, steps: str) -> tuple[Skill, bool]:
        name = one_line(redact(name), 60)
        desc = one_line(redact(description), MAX_DESC)
        body = redact(str(steps or "")).strip()[:MAX_STEPS]
        if not desc:
            raise SkillError("a skill needs a description: one line saying when to use it")
        if len(body) < 10:
            raise SkillError("a skill needs its steps")
        s = Skill(slug_of(name), name, desc, body)
        f = self._file(s.slug)
        had = f.exists()
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(render(s), encoding="utf-8")
        os.replace(tmp, f)
        return s, not had

    def delete(self, name: str) -> Skill | None:
        s = self.find(name)
        if s is None:
            return None
        f = self._file(s.slug)
        f.unlink(missing_ok=True)
        try:
            f.parent.rmdir()
        except OSError:
            pass
        return s

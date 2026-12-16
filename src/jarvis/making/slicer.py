"""Slicing for the AnkerMake M5 with the user's own eufyMake Studio (AnkerMake Studio) settings.

eufyMake Studio 3D (formerly AnkerMake Studio, based on PrusaSlicer) has a command-line console.
JARVIS uses it when it's installed, so G-code comes from Anker's own engine, and it keeps getting
Anker's updates through eufyMake's own updater (JARVIS never changes eufyMake or the printer).

Settings come from the same places eufyMake reads them:
- Anker's built-in presets: <install>/resources/profiles/Anker-ini/**/*.ini (indented sections)
- the user's saved presets: %APPDATA%/eufyMake Studio 3D Profile/{printer,print,filament}/*.ini
- what's selected in the app now: [presets] in "AnkerMake Studio_*.ini" there.
A preset's `inherits` chain is followed, so a user preset carries everything it builds on.

Without eufyMake, PrusaSlicer's engine (JARVIS Files/Tools/PrusaSlicer) with its AnkerMake
vendor profile is the fallback.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jarvis.making import printcheck

KINDS = ("printer", "print", "filament")
META = {"inherits", "renamed_from", "compatible_printers", "compatible_printers_condition",
        "compatible_prints", "compatible_prints_condition", "printer_model", "printer_variant",
        "default_print_profile", "default_filament_profile", "alias", "printer_vendor",
        "print_settings_id", "filament_settings_id", "printer_settings_id"}
# never changeable from chat: these run programs or write G-code / files of their own
LOCKED = re.compile(r"(gcode|post_process|output_filename|notes|host|apikey|printhost|"
                    r"thumbnails_format|binary)", re.I)
PRUSA_PRINTER = "AnkerMake M5 (0.4 mm nozzle)"
PRUSA_PRINT = "0.20 mm NORMAL (0.4 mm nozzle) @ANKER"
PRUSA_FILAMENT = "Generic PLA @ANKER"
TIMEOUT_S = 600.0
# The user's own rule (2026-12-15): HS PLA prints at 200 C nozzle and 65 C bed, all layers.
# Applied over the preset; an explicit settings override still wins.
MY_FILAMENT_TEMPS = {"hs pla": {"temperature": "200", "first_layer_temperature": "200",
                                "bed_temperature": "65", "first_layer_bed_temperature": "65"}}


class SliceFailed(RuntimeError):
    pass


def tools_dir() -> Path:
    return Path(os.environ.get("JARVIS_TOOLS") or r"D:\JARVIS Files\Tools")


def _local() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", ""))


def _roaming() -> Path:
    return Path(os.environ.get("APPDATA", ""))


@dataclass
class Engine:
    name: str                 # "eufyMake Studio 3D 1.5.27" or "PrusaSlicer"
    exe: Path                 # the console program
    system: list[Path]        # ini files with the built-in presets
    user: Path | None = None  # the user's preset folder (eufyMake only)


def find_engine() -> Engine | None:
    """eufyMake Studio first (the user's own slicer), else PrusaSlicer from JARVIS Tools."""
    eufy = Path(os.environ.get("JARVIS_EUFYMAKE") or _local() / "eufyMake Studio 3D")
    con = eufy / "eufymake studio-console.exe"
    prof = eufy / "resources" / "profiles" / "Anker-ini"
    if con.is_file() and prof.is_dir():
        files = sorted(prof.rglob("*.ini"), key=lambda p: (p.parent.name != "AnkerMake base",
                                                           str(p)))
        data = Path(os.environ.get("JARVIS_EUFYMAKE_DATA")
                    or _roaming() / "eufyMake Studio 3D Profile")
        return Engine(f"eufyMake Studio 3D {_version(eufy)}".strip(), con, files,
                      data if data.is_dir() else None)
    prusa = find_slicer()
    if prusa is not None:
        return Engine("PrusaSlicer", prusa, [prusa.parent / "resources/profiles/Anker.ini"])
    return None


def _version(eufy: Path) -> str:
    for p in eufy.glob("*.url"):
        m = re.search(r"(\d+\.\d+\.\d+)", p.read_text("utf-8", "replace"))
        if m:
            return m.group(1)
    return ""


def find_slicer() -> Path | None:
    """PrusaSlicer's console (the fallback engine)."""
    env = os.environ.get("JARVIS_PRUSASLICER")
    for p in ([Path(env)] if env else []) + [
            tools_dir() / "PrusaSlicer" / "prusa-slicer-console.exe",
            Path(r"C:\Program Files\Prusa3D\PrusaSlicer\prusa-slicer-console.exe")]:
        if p.is_file():
            return p
    w = shutil.which("prusa-slicer-console") or shutil.which("prusa-slicer")
    return Path(w) if w else None


def parse_ini(text: str, into: dict[str, dict[str, str]], section: str | None = None) -> None:
    """PrusaSlicer/Anker ini: [kind:name] sections (Anker indents them) and key = value lines.
    With `section`, a flat user preset file goes into that section."""
    cur = into.setdefault(section, {}) if section else None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]") and section is None:
            cur = into.setdefault(line[1:-1].strip(), {})
            continue
        if cur is not None and "=" in line:
            k, _, v = line.partition("=")
            cur[k.strip()] = v.strip()


@dataclass
class Profiles:
    engine: Engine
    sections: dict[str, dict[str, str]] = field(default_factory=dict)
    mine: dict[str, list[str]] = field(default_factory=dict)      # the user's own presets
    selected: dict[str, str] = field(default_factory=dict)        # selected in the app now

    @classmethod
    def load(cls, engine: Engine) -> Profiles:
        p = cls(engine)
        for f in engine.system:
            if f.is_file():
                parse_ini(f.read_text("utf-8", "replace"), p.sections)
        if engine.user is not None:
            for kind in KINDS:
                p.mine[kind] = []
                for f in sorted((engine.user / kind).glob("*.ini")):
                    parse_ini(f.read_text("utf-8", "replace"), p.sections, f"{kind}:{f.stem}")
                    p.mine[kind].append(f.stem)
            apps = sorted((x for x in engine.user.glob("AnkerMake Studio*.ini")
                           if x.suffix == ".ini"), key=lambda x: x.stat().st_mtime)
            if apps:
                tmp: dict[str, dict[str, str]] = {}
                parse_ini(apps[-1].read_text("utf-8", "replace"), tmp)
                p.selected = {k: v for k, v in tmp.get("presets", {}).items() if k in KINDS}
        return p

    def names(self, kind: str) -> list[str]:
        """Usable presets of a kind (not the hidden *base* ones), the user's first."""
        out = list(self.mine.get(kind, []))
        out += [s.split(":", 1)[1] for s in self.sections
                if s.startswith(kind + ":") and "*" not in s and s.split(":", 1)[1] not in out]
        return out

    def resolve(self, kind: str, name: str, seen: tuple[str, ...] = ()) -> dict[str, str]:
        sec = f"{kind}:{name}"
        if sec in seen:
            raise SliceFailed(f"preset loop at {name}")
        if sec not in self.sections:
            raise SliceFailed(f"no {kind} preset called '{name}'")
        own = self.sections[sec]
        out: dict[str, str] = {}
        for parent in [x.strip() for x in own.get("inherits", "").split(";") if x.strip()]:
            out.update(self.resolve(kind, parent, seen + (sec,)))
        out.update(own)
        return out

    def default(self, kind: str) -> str:
        if self.selected.get(kind) and f"{kind}:{self.selected[kind]}" in self.sections:
            return self.selected[kind]
        if self.engine.name == "PrusaSlicer":
            return {"printer": PRUSA_PRINTER, "print": PRUSA_PRINT,
                    "filament": PRUSA_FILAMENT}[kind]
        names = self.names(kind)
        m5 = [n for n in names if "M5" in n and "M5C" not in n] or names
        if not m5:
            raise SliceFailed(f"no {kind} presets found")
        return m5[0]

    def match(self, kind: str, want: str | None) -> str:
        """A preset by exact name, else by words in it ('reliable', 'petg')."""
        if not want:
            return self.default(kind)
        names = self.names(kind)
        if want in names:
            return want
        words = [w for w in re.split(r"\W+", want.lower()) if w]
        hits = [n for n in names if all(w in n.lower() for w in words)]
        if not hits:
            raise SliceFailed(f"no {kind} preset matching '{want}'")
        return hits[0]


def config(profiles: Profiles, printer: str | None = None, print_: str | None = None,
           filament: str | None = None, supports: bool | None = None,
           infill: int | None = None, brim: bool | None = None,
           settings: dict[str, Any] | None = None, auto: dict[str, str] | None = None,
           saved: dict[str, Any] | None = None) -> tuple[dict[str, str], dict[str, str]]:
    """(flat config, the presets used). In order, later wins: the user's presets, the HS PLA
    temperatures, `auto` (what the model check chose: supports, brim, easy removal), `saved`
    (the user's own overrides from the slicer settings screen), then what this request asked
    for (supports, infill, brim, settings)."""
    used = {"printer": profiles.match("printer", printer),
            "print": profiles.match("print", print_),
            "filament": profiles.match("filament", filament)}
    cfg: dict[str, str] = {}
    for kind in KINDS:
        cfg.update(profiles.resolve(kind, used[kind]))
    for k in META:
        cfg.pop(k, None)
    for words, temps in MY_FILAMENT_TEMPS.items():
        if words in used["filament"].lower():
            cfg.update(temps)
    cfg.update({k: v for k, v in (auto or {}).items() if k in cfg})
    _apply(cfg, saved or {})
    if supports is not None:
        cfg["support_material"] = "1" if supports else "0"
        cfg.setdefault("support_material_auto", "1")
    if infill is not None:
        cfg["fill_density"] = f"{max(0, min(100, int(infill)))}%"
    if brim is not None:
        cfg["brim_width"] = "5" if brim else "0"
    _apply(cfg, settings or {})
    if profiles.engine.name == "PrusaSlicer":
        cfg["binary_gcode"] = "0"     # the M5 reads plain G-code
        # PrusaSlicer 2.9.8's Anker.ini has a bed typo ("235-0"): the M5 bed is 235 x 235 mm
        cfg["bed_shape"] = "0x0,235x0,235x235,0x235"
    return cfg, used


def _apply(cfg: dict[str, str], settings: dict[str, Any]) -> None:
    for k, v in settings.items():
        k = str(k).strip()
        cfg[k] = check_setting(cfg, k, v)


def check_setting(cfg: dict[str, str], k: str, v: Any) -> str:
    """A setting the user may change: it exists, isn't G-code or a host/key, a short value."""
    if k not in cfg:
        raise SliceFailed(f"'{k}' isn't a setting of this slicer")
    if LOCKED.search(k):
        raise SliceFailed(f"'{k}' can only be changed in the slicer app itself")
    sv = str(v).strip()
    if len(sv) > 120 or "\n" in sv or "\r" in sv:
        raise SliceFailed(f"'{k}' value is too long")
    return sv


def load_saved(path: Path) -> dict[str, str]:
    """The user's own slicer overrides (the settings screen), or {}."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def save_saved(path: Path, values: dict[str, Any], cfg: dict[str, str]) -> dict[str, str]:
    """Checks and saves the user's overrides; an empty value removes one."""
    clean = {}
    for k, v in values.items():
        if str(v).strip() == "":
            continue
        clean[str(k)] = check_setting(cfg, str(k), v)
    if len(clean) > 400:
        raise SliceFailed("too many saved settings")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(clean, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(path)
    return clean


def write_ini(cfg: dict[str, str], path: Path) -> None:
    path.write_text("".join(f"{k} = {v}\n" for k, v in sorted(cfg.items())), encoding="utf-8")


def finished(gcode: Path) -> bool:
    """A whole G-code file: the slicer's settings block at the end is closed."""
    if not gcode.is_file() or gcode.stat().st_size < 1000:
        return False
    with gcode.open("rb") as f:
        f.seek(max(0, gcode.stat().st_size - 400))
        return re.search(rb"; \w+_config = end\s*$", f.read()) is not None


def gcode_summary(gcode: Path) -> dict[str, Any]:
    """Time and filament from the comments the slicer writes into the G-code."""
    data = gcode.read_bytes()
    text = (data[:60000] + b"\n" + data[-60000:]).decode("utf-8", "replace")

    def find(pat: str) -> str:
        m = re.search(pat, text, re.I)
        return m.group(1).strip() if m else ""
    grams = find(r";\s*(?:total )?filament used \[g\]\s*=\s*([\d.]+)")
    mm = find(r";\s*filament used \[mm\]\s*=\s*([\d.]+)")
    return {"time": find(r";\s*estimated printing time \(normal mode\)\s*=\s*(.+)"),
            "grams": float(grams) if grams else None,
            "metres": round(float(mm) / 1000, 2) if mm else None,
            "layers": len(re.findall(rb"^;LAYER_CHANGE", data, re.M))}


async def slice_stl(stl: Path, out: Path, timeout: float = TIMEOUT_S, smart: bool = True,
                    **choices: Any) -> dict[str, Any]:
    """Slices `stl` to `out` (.gcode); returns its summary, the engine, the presets, what the
    model check chose and the slicer's warnings. With smart on, the model is checked first:
    too big -> not sliced (and he says by how much); supports and brim on only when needed,
    both set to come off by hand."""
    engine = find_engine()
    if engine is None:
        raise SliceFailed("no slicer found: install eufyMake Studio (or PrusaSlicer in "
                          "JARVIS Files/Tools)")
    if not stl.is_file():
        raise SliceFailed(f"{stl.name} not found")
    profiles = Profiles.load(engine)
    found: printcheck.Check | None = None
    if smart:
        base_cfg, _ = config(profiles, **{k: v for k, v in choices.items()
                                          if k in ("printer", "print_", "filament")})
        try:
            tris = await asyncio.to_thread(printcheck.read_stl, stl)
            found = printcheck.check(tris, printcheck.bed_of(base_cfg))
        except ValueError as e:
            raise SliceFailed(str(e)) from e
        if not found.fits:
            raise SliceFailed("it doesn't fit the printer: " + found.why_not)
        choices["auto"] = found.settings()
    cfg, used = config(profiles, **choices)
    cfg_path = out.with_suffix(".ini")
    write_ini(cfg, cfg_path)
    out.unlink(missing_ok=True)
    out.with_name(out.name + ".tmp").unlink(missing_ok=True)
    proc = await asyncio.create_subprocess_exec(
        str(engine.exe), "--export-gcode", "--load", str(cfg_path), "--output", str(out),
        str(stl), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        cwd=str(engine.exe.parent))
    try:
        log, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except TimeoutError:
        proc.kill()
        raise SliceFailed(f"slicing took longer than {int(timeout)} s") from None
    tmp = out.with_name(out.name + ".tmp")
    if proc.returncode == 0 and not out.is_file() and finished(tmp):
        tmp.replace(out)    # eufyMake's console writes .tmp and doesn't always rename it
    text = log.decode("utf-8", "replace")
    said = printcheck.problems(text)
    if proc.returncode != 0 or not out.is_file():
        if not said:
            said = [ln for ln in text.splitlines()
                    if ln.strip() and "[trace]" not in ln and "plubgin" not in ln][-4:]
        raise SliceFailed("the slicer said: " + " | ".join(said)[:500])
    chosen = {"supports": cfg.get("support_material") == "1",
              "brim": cfg.get("brim_width", "0") not in ("0", "0.0", ""),
              "size_mm": list(found.size) if found else None,
              "why": found.notes if found else []}
    return {**gcode_summary(out), "engine": engine.name, "presets": used, "warnings": said,
            "check": chosen}

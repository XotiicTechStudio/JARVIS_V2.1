"""Slicing for the AnkerMake M5 with PrusaSlicer's engine (the command-line console, no window).

PrusaSlicer ships the AnkerMake vendor profile (resources/profiles/Anker.ini): we resolve its
"AnkerMake M5 (0.4 mm nozzle)" printer, one of its print qualities and one of its filaments
(following `inherits`) into one flat config, apply the few choices JARVIS may change
(supports, infill, brim), and slice an STL to G-code. AnkerMake Studio is itself based on
PrusaSlicer, so this is the same engine with the same M5 settings.
"""

from __future__ import annotations

import asyncio
import configparser
import os
import re
import shutil
from pathlib import Path
from typing import Any

PRINTER = "AnkerMake M5 (0.4 mm nozzle)"
QUALITY = {"fine": "0.10 mm HIGHDETAIL (0.4 mm nozzle) @ANKER",
           "normal": "0.20 mm NORMAL (0.4 mm nozzle) @ANKER",
           "draft": "0.30 mm SUPERDRAFT (0.4 mm nozzle) @ANKER"}
FILAMENT = {"pla": "Generic PLA @ANKER", "pla+": "Generic PLA+ @ANKER",
            "petg": "Generic PETG @ANKER", "abs": "Generic ABS @ANKER"}
META = {"inherits", "renamed_from", "compatible_printers", "compatible_printers_condition",
        "compatible_prints", "compatible_prints_condition", "printer_model", "printer_variant",
        "default_print_profile", "default_filament_profile", "alias", "printer_vendor"}
TIMEOUT_S = 600.0


class SliceFailed(RuntimeError):
    pass


def tools_dir() -> Path:
    return Path(os.environ.get("JARVIS_TOOLS") or r"D:\JARVIS Files\Tools")


def find_slicer() -> Path | None:
    env = os.environ.get("JARVIS_PRUSASLICER")
    for p in ([Path(env)] if env else []) + [
            tools_dir() / "PrusaSlicer" / "prusa-slicer-console.exe",
            Path(r"C:\Program Files\Prusa3D\PrusaSlicer\prusa-slicer-console.exe")]:
        if p.is_file():
            return p
    w = shutil.which("prusa-slicer") or shutil.which("prusa-slicer-console")
    return Path(w) if w else None


def load_vendor(slicer: Path) -> configparser.RawConfigParser:
    ini = slicer.parent / "resources" / "profiles" / "Anker.ini"
    cp = configparser.RawConfigParser(strict=False, delimiters=("=",), comment_prefixes=("#",),
                                      inline_comment_prefixes=None, interpolation=None)
    cp.optionxform = str  # type: ignore[assignment,method-assign]  # keys are case-sensitive
    cp.read(ini, encoding="utf-8")
    return cp


def resolve(cp: configparser.RawConfigParser, section: str,
            seen: tuple[str, ...] = ()) -> dict[str, str]:
    """A profile's settings with everything it inherits (parents first, later ones win)."""
    if section in seen:
        raise SliceFailed(f"profile loop at {section}")
    if not cp.has_section(section):
        raise SliceFailed(f"profile {section} not found")
    own = dict(cp.items(section))
    out: dict[str, str] = {}
    for parent in [p.strip() for p in own.get("inherits", "").split(";") if p.strip()]:
        kind = section.split(":", 1)[0]
        out.update(resolve(cp, f"{kind}:{parent}", seen + (section,)))
    out.update(own)
    return out


def m5_config(slicer: Path, quality: str = "normal", filament: str = "pla",
              supports: bool = False, infill: int | None = None,
              brim: bool = False) -> dict[str, str]:
    if quality not in QUALITY:
        raise SliceFailed(f"quality must be one of {', '.join(QUALITY)}")
    quality, filament = quality.lower(), filament.lower()
    if filament not in FILAMENT:
        raise SliceFailed(f"filament must be one of {', '.join(FILAMENT)}")
    cp = load_vendor(slicer)
    cfg: dict[str, str] = {}
    for sec in (f"printer:{PRINTER}", f"print:{QUALITY[quality]}",
                f"filament:{FILAMENT[filament]}"):
        cfg.update(resolve(cp, sec))
    for k in META:
        cfg.pop(k, None)
    cfg["support_material"] = "1" if supports else "0"
    cfg["support_material_auto"] = "1"
    if infill is not None:
        cfg["fill_density"] = f"{max(0, min(100, int(infill)))}%"
    cfg["brim_width"] = "5" if brim else "0"
    cfg["binary_gcode"] = "0"     # the M5 reads plain G-code
    # Anker.ini (PrusaSlicer 2.9.8) has a typo for the M5 bed ("235-0"): the real bed is a
    # 235 x 235 mm square
    cfg["bed_shape"] = "0x0,235x0,235x235,0x235"
    return cfg


def write_ini(cfg: dict[str, str], path: Path) -> None:
    path.write_text("".join(f"{k} = {v}\n" for k, v in sorted(cfg.items())), encoding="utf-8")


def gcode_summary(gcode: Path) -> dict[str, Any]:
    """Time and filament from the comments PrusaSlicer writes at the end of the file."""
    tail = gcode.read_bytes()[-60000:].decode("utf-8", "replace")

    def find(pat: str) -> str:
        m = re.search(pat, tail)
        return m.group(1).strip() if m else ""
    grams = find(r";\s*(?:total )?filament used \[g\]\s*=\s*([\d.]+)")
    metres = find(r";\s*filament used \[mm\]\s*=\s*([\d.]+)")
    return {"time": find(r";\s*estimated printing time \(normal mode\)\s*=\s*(.+)"),
            "grams": float(grams) if grams else None,
            "metres": round(float(metres) / 1000, 2) if metres else None,
            "layers": len(re.findall(r"^;LAYER_CHANGE", gcode.read_text("utf-8", "replace"),
                                     re.M))}


async def slice_stl(stl: Path, out: Path, timeout: float = TIMEOUT_S,
                    **choices: Any) -> dict[str, Any]:
    """Slices `stl` to `out` (.gcode) for the M5; returns its summary."""
    slicer = find_slicer()
    if slicer is None:
        raise SliceFailed("PrusaSlicer isn't installed in JARVIS Files/Tools")
    if not stl.is_file():
        raise SliceFailed(f"{stl.name} not found")
    cfg_path = out.with_suffix(".ini")
    write_ini(m5_config(slicer, **choices), cfg_path)
    out.unlink(missing_ok=True)
    proc = await asyncio.create_subprocess_exec(
        str(slicer), "--export-gcode", "--load", str(cfg_path), "--output", str(out),
        str(stl), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        log, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except TimeoutError:
        proc.kill()
        raise SliceFailed(f"slicing took longer than {int(timeout)} s") from None
    if proc.returncode != 0 or not out.is_file():
        text = log.decode("utf-8", "replace").strip().splitlines()
        raise SliceFailed("the slicer said: " + " | ".join(text[-4:])[:400])
    return gcode_summary(out)

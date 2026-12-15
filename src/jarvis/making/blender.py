"""Finds Blender and builds a checked model spec with it, in the background (no window)."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).with_name("blender_build.py")
TIMEOUT_S = 180.0


class BuildFailed(RuntimeError):
    pass


def find_blender() -> str | None:
    """JARVIS_BLENDER, then the usual places (the Microsoft Store launcher too), then PATH."""
    env = os.environ.get("JARVIS_BLENDER")
    if env and Path(env).is_file():
        return env
    if sys.platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        tries = [local / "Microsoft/WindowsApps/blender-launcher.exe"]
        for root in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")), local / "Programs"):
            tries += sorted((root / "Blender Foundation").glob("Blender*/blender.exe"),
                            reverse=True)
        for t in tries:
            if t.is_file():
                return str(t)
    elif sys.platform == "darwin":
        mac = Path("/Applications/Blender.app/Contents/MacOS/Blender")
        if mac.is_file():
            return str(mac)
    return shutil.which("blender")


async def build(spec: dict[str, Any], out: Path, blender: str | None = None,
                timeout: float = TIMEOUT_S) -> dict[str, Any]:
    """Builds into `out` (model.stl, model.blend, preview.png, spec.json); returns the stats."""
    exe = blender or find_blender()
    if exe is None:
        raise BuildFailed("Blender isn't installed (free from blender.org or the Microsoft "
                          "Store); JARVIS builds models with it")
    out.mkdir(parents=True, exist_ok=True)
    spec_path = out / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=1), encoding="utf-8")
    result = out / "result.json"
    result.unlink(missing_ok=True)
    proc = await asyncio.create_subprocess_exec(
        exe, "-b", "--factory-startup", "--disable-autoexec", "--python", str(SCRIPT), "--",
        str(spec_path), str(out), stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL, cwd=str(out))
    try:
        await asyncio.wait_for(proc.wait(), timeout)
    except TimeoutError:
        proc.kill()
        raise BuildFailed(f"Blender took longer than {int(timeout)} s") from None
    # the Store launcher can return before Blender itself is done: wait for its result file
    for _ in range(int(timeout * 4)):
        if result.is_file():
            break
        await asyncio.sleep(0.25)
    if not result.is_file():
        raise BuildFailed("Blender finished without a result")
    await asyncio.sleep(0.2)
    data: dict[str, Any] = json.loads(result.read_text(encoding="utf-8"))
    if not data.get("ok"):
        raise BuildFailed(str(data.get("error") or "the build failed"))
    return data

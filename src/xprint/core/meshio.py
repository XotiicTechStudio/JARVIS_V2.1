"""Reads models for the build plate: STL (JARVIS's reader), OBJ and 3MF (here, numpy only).
Every file is checked: size limit, triangle limit, finite numbers. Triangles come back as an
(n, 3, 3) float64 array in millimetres."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET  # noqa: S405 - 3MF XML; entities are rejected below

import numpy as np

from jarvis.making.printcheck import MAX_TRIANGLES, read_stl, write_stl

MAX_FILE_BYTES = 300 * 1024 * 1024
MAX_XML_BYTES = 600 * 1024 * 1024
FORMATS = (".stl", ".obj", ".3mf")
PROD_PATH = "{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}path"

__all__ = ["FORMATS", "MeshError", "load", "write_stl"]


class MeshError(ValueError):
    pass


def load(path: Path) -> np.ndarray:
    ext = path.suffix.lower()
    if ext not in FORMATS:
        raise MeshError(f"{path.name}: XPRINT opens STL, OBJ and 3MF files")
    if not path.is_file():
        raise MeshError(f"{path.name} doesn't exist")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise MeshError(f"{path.name} is over {MAX_FILE_BYTES // 2**20} MB")
    try:
        tris = {".stl": read_stl, ".obj": read_obj, ".3mf": read_3mf}[ext](path)
    except MeshError:
        raise
    except (ValueError, OSError, KeyError, zipfile.BadZipFile, ET.ParseError) as e:
        raise MeshError(f"{path.name} can't be read: {e}") from e
    return checked(tris, path.name)


def checked(tris: np.ndarray, name: str) -> np.ndarray:
    tris = np.asarray(tris, dtype=np.float64)
    if tris.ndim != 3 or tris.shape[1:] != (3, 3) or len(tris) == 0:
        raise MeshError(f"{name} has no triangles")
    if len(tris) > MAX_TRIANGLES:
        raise MeshError(f"{name} has over {MAX_TRIANGLES:,} triangles")
    if not np.isfinite(tris).all():
        raise MeshError(f"{name} has broken (infinite) points")
    return tris


def read_obj(path: Path) -> np.ndarray:
    """v x y z / f a b c [d ...] (polygons become triangle fans, negative indices allowed)."""
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                p = line.split()
                verts.append((float(p[1]), float(p[2]), float(p[3])))
            elif line.startswith("f "):
                idx = []
                for tok in line.split()[1:]:
                    i = int(tok.split("/")[0])
                    idx.append(i - 1 if i > 0 else len(verts) + i)
                for k in range(1, len(idx) - 1):
                    faces.append((idx[0], idx[k], idx[k + 1]))
                if len(faces) > MAX_TRIANGLES:
                    raise MeshError(f"{path.name} has over {MAX_TRIANGLES:,} triangles")
    if not verts or not faces:
        raise MeshError(f"{path.name} has no faces")
    v = np.array(verts, dtype=np.float64)
    f = np.array(faces, dtype=np.int64)
    if f.min() < 0 or f.max() >= len(v):
        raise MeshError(f"{path.name} points at vertices that don't exist")
    return v[f]


def _ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _matrix(text: str | None) -> np.ndarray:
    m = np.eye(4)
    if text:
        n = [float(x) for x in text.split()]
        if len(n) != 12:
            raise MeshError("bad 3MF transform")
        m[:3, :3] = np.array(n[:9]).reshape(3, 3).T
        m[:3, 3] = n[9:]
    return m


def read_3mf(path: Path) -> np.ndarray:
    """All build items of a 3MF (core spec), with their transforms and components."""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".model")]
        if not names:
            raise MeshError(f"{path.name} has no 3D model inside")
        objects: dict[tuple[str, str], ET.Element] = {}
        builds: list[tuple[str, ET.Element]] = []
        for name in names:
            info = z.getinfo(name)
            if info.file_size > MAX_XML_BYTES:
                raise MeshError(f"{path.name}: model part too large")
            raw = z.read(name)
            if re.search(rb"<!DOCTYPE|<!ENTITY", raw[:4096]):
                raise MeshError(f"{path.name}: refused (XML entities)")
            root = ET.fromstring(raw)  # noqa: S314 - entities refused above
            key = "/" + name.lstrip("/")
            for el in root.iter():
                if _ns(el.tag) == "object":
                    objects[(key, el.get("id", ""))] = el
                elif _ns(el.tag) == "build":
                    builds.append((key, el))
    out: list[np.ndarray] = []

    def emit(key: str, oid: str, m: np.ndarray, depth: int) -> None:
        if depth > 16:
            raise MeshError("3MF components nest too deep")
        obj = objects.get((key, oid))
        if obj is None:
            raise MeshError(f"3MF object {oid} is missing")
        for el in obj:
            kind = _ns(el.tag)
            if kind == "mesh":
                vs = [(float(v.get("x", 0)), float(v.get("y", 0)), float(v.get("z", 0)))
                      for v in el.iter() if _ns(v.tag) == "vertex"]
                ts = [(int(t.get("v1", -1)), int(t.get("v2", -1)), int(t.get("v3", -1)))
                      for t in el.iter() if _ns(t.tag) == "triangle"]
                if not vs or not ts:
                    continue
                v = np.array(vs)
                f = np.array(ts)
                if f.min() < 0 or f.max() >= len(v):
                    raise MeshError("3MF triangle points at a missing vertex")
                vh = np.c_[v, np.ones(len(v))] @ m.T
                out.append(vh[:, :3][f])
            elif kind == "components":
                for c in el:
                    if _ns(c.tag) == "component":
                        ck = c.get(PROD_PATH) or key
                        emit(ck, c.get("objectid", ""), m @ _matrix(c.get("transform")),
                             depth + 1)

    for key, build in builds:
        for item in build:
            if _ns(item.tag) == "item":
                ik = item.get(PROD_PATH) or key
                emit(ik, item.get("objectid", ""), _matrix(item.get("transform")), 0)
    if not out:
        raise MeshError(f"{path.name} has no printable objects")
    return np.concatenate(out)

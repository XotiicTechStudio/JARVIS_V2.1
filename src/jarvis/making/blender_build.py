"""Runs INSIDE Blender (blender -b --factory-startup --python this -- spec.json out_dir).

Builds the checked spec (see spec.py) into one mesh: added parts are unioned, cut parts are
subtracted. Sets it on the bed (z = 0, centred), then writes model.stl (mm), model.blend,
preview.png (three-quarter view) and stats.json (size, volume, triangles, watertight).
Only reads the spec file: no code from the language model ever runs here.
"""

import json
import math
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector


def main(spec_path: str, out: str) -> dict:
    spec = json.load(open(spec_path, encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 0.001      # 1 Blender unit = 1 mm
    scene.unit_settings.length_unit = "MILLIMETERS"

    adds: list = []
    cuts: list = []
    for p in spec["parts"]:
        ob = make_part(p)
        ob.rotation_euler = [math.radians(a) for a in p["rotate"]]
        ob.location = Vector(p["at"]) + ob.location
        bpy.context.view_layer.update()
        (cuts if p["op"] == "cut" else adds).append(ob)

    base = adds[0]
    for other in adds[1:]:
        boolean(base, other, "UNION")
    for c in cuts:
        boolean(base, c, "DIFFERENCE")
    base.name = spec["slug"]
    if spec.get("bevel"):
        m = base.modifiers.new("bevel", "BEVEL")
        m.width = spec["bevel"]
        m.segments = 3
        m.limit_method = "ANGLE"
        apply(base, m)

    # on the bed: lowest point at z = 0, centred on x/y
    bpy.context.view_layer.update()
    pts = [base.matrix_world @ v.co for v in base.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    base.location -= Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    base.select_set(True)
    bpy.context.view_layer.objects.active = base
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    mat = bpy.data.materials.new("jarvis")
    h = spec.get("color", "#d23a4f").lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    mat.diffuse_color = (*rgb, 1)
    base.data.materials.append(mat)

    stats = measure(base)
    export_stl(base, f"{out}/model.stl")
    bpy.ops.wm.save_as_mainfile(filepath=f"{out}/model.blend")
    render(base, rgb, stats["size"], f"{out}/preview.png")
    return stats


def make_part(p: dict):
    s, ops = p["shape"], bpy.ops.mesh
    if s == "box":
        ops.primitive_cube_add(size=1)
        ob = bpy.context.active_object
        ob.scale = (p["x"], p["y"], p["z"])
    elif s == "cylinder":
        ops.primitive_cylinder_add(radius=p["radius"], depth=p["height"],
                                   vertices=p["segments"])
    elif s == "sphere":
        ops.primitive_uv_sphere_add(radius=p["radius"], segments=p["segments"],
                                    ring_count=max(8, p["segments"] // 2))
    elif s == "cone":
        ops.primitive_cone_add(radius1=p["radius"], radius2=p["top_radius"], depth=p["height"],
                               vertices=p["segments"])
    elif s == "torus":
        ops.primitive_torus_add(major_radius=p["radius"], minor_radius=p["tube"],
                                major_segments=p["segments"], minor_segments=24)
    elif s == "text":
        bpy.ops.object.text_add()
        ob = bpy.context.active_object
        ob.data.body = p["text"]
        ob.data.size = p["size"]
        ob.data.extrude = p["depth"] / 2
        ob.data.align_x = "CENTER"
        ob.data.align_y = "CENTER"
        bpy.ops.object.convert(target="MESH")
    ob = bpy.context.active_object
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return ob


def apply(ob, mod) -> None:
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=mod.name)


def boolean(base, other, op: str) -> None:
    m = base.modifiers.new("b", "BOOLEAN")
    m.operation = op
    m.object = other
    for solver in ("EXACT", "MANIFOLD", "FLOAT"):
        try:
            m.solver = solver
            break
        except TypeError:
            continue
    apply(base, m)
    bpy.data.objects.remove(other, do_unlink=True)


def measure(ob) -> dict:
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    tris = len(bm.faces)
    watertight = all(e.is_manifold for e in bm.edges) and len(bm.edges) > 0
    # how much of it rests flat on the bed (faces at z = 0 facing down), in mm2
    mw = ob.matrix_world
    rot = mw.to_3x3()
    bed = sum(f.calc_area() for f in bm.faces
              if all((mw @ v.co).z < 0.01 for v in f.verts) and (rot @ f.normal).z < -0.99)
    vol = abs(bm.calc_volume(signed=False)) if watertight else 0.0
    bm.free()
    d = ob.dimensions
    return {"size": [round(d.x, 2), round(d.y, 2), round(d.z, 2)], "triangles": tris,
            "watertight": watertight, "volume_cm3": round(vol / 1000, 2),
            "bed_contact_mm2": round(bed, 1)}


def export_stl(ob, path: str) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    try:
        bpy.ops.wm.stl_export(filepath=path, export_selected_objects=True, global_scale=1.0,
                              ascii_format=False, apply_modifiers=True)
    except AttributeError:   # very old Blender
        bpy.ops.export_mesh.stl(filepath=path, use_selection=True)


def render(ob, rgb, size, path: str) -> None:
    scene = bpy.context.scene
    big = max(size) or 10.0
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = big * 1.9
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    target = Vector((0, 0, size[2] / 2))
    cam.location = target + Vector((1, -1, 0.8)).normalized() * big * 4
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_data.clip_end = big * 20
    scene.camera = cam
    world = bpy.data.worlds.new("w")
    world.color = (0.03, 0.035, 0.05)
    scene.world = world
    scene.render.resolution_x = scene.render.resolution_y = 900
    scene.render.filepath = path
    scene.render.image_settings.file_format = "PNG"
    try:
        scene.render.engine = "BLENDER_WORKBENCH"
        sh = scene.display.shading
        sh.light = "STUDIO"
        sh.color_type = "SINGLE"
        sh.single_color = rgb
        sh.show_cavity = True
        sh.show_shadows = True
        bpy.ops.render.render(write_still=True)
    except Exception:   # no GPU context: Cycles on the CPU, few samples
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 16
        sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        sun.rotation_euler = (0.8, 0.2, 0.6)
        scene.collection.objects.link(sun)
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    result_path = f"{args[1]}/result.json"
    try:
        result = {"ok": True, **main(args[0], args[1])}
    except Exception as exc:
        result = {"ok": False, "error": f"{exc.__class__.__name__}: {exc}",
                  "trace": traceback.format_exc()[-1500:]}
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(result, f)

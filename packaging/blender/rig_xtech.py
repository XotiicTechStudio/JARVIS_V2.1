# Rigs and animates the user's XTECH robot (XTECH_Complete.glb) in Blender 5.x.
# Run inside Blender: exec(open(r"D:\CODE\JARVIS_V2.1\packaging\blender\rig_xtech.py").read())
# Works in its own scene "JARVIS_Robot" so the open scene is left alone. Writes:
#   src/worlds/web/models/xtech-rigged.glb   (mesh + skeleton + animations, used by the Worlds)
#   D:\JARVIS Build\blender\xtech-robot.blend (the editable source)
# Rigid weights per body part (it's a robot: plates don't stretch), small blends at the joints.
import json
import math
import os

import bmesh  # noqa: F401  (kept for manual tweaks in the console)
import bpy
import numpy as np
from mathutils import Quaternion, Vector

SRC = r"C:\Users\Xotiics PC\Downloads\XTECH_Complete.glb"
OUT = r"D:\CODE\JARVIS_V2.1\src\worlds\web\models\xtech-rigged.glb"
BLEND = r"D:\JARVIS Build\blender\xtech-robot.blend"
REPORT = r"C:\Users\Xotiics PC\AppData\Local\Temp\claude\s\953415830034\scratchpad\bl\rig.json"
DECIMATE = 0.4
FPS = 30

home = bpy.context.window.scene
scn = bpy.data.scenes.get("JARVIS_Robot") or bpy.data.scenes.new("JARVIS_Robot")
bpy.context.window.scene = scn
for o in list(scn.objects):
    bpy.data.objects.remove(o, do_unlink=True)
scn.render.fps = FPS

# --- import and clean the mesh ------------------------------------------------------------
bpy.ops.import_scene.gltf(filepath=SRC)
mesh = next(o for o in scn.objects if o.type == "MESH")
for o in list(scn.objects):
    if o is not mesh and o.type == "EMPTY":
        mw = mesh.matrix_world.copy()
        mesh.parent = None
        mesh.matrix_world = mw
        bpy.data.objects.remove(o, do_unlink=True)
mesh.name = "XTECH"
with bpy.context.temp_override(object=mesh, active_object=mesh, selected_objects=[mesh], selected_editable_objects=[mesh]):
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    dec = mesh.modifiers.new("decimate", "DECIMATE")
    dec.ratio = DECIMATE
    bpy.ops.object.modifier_apply(modifier=dec.name)
    bpy.ops.object.shade_smooth()

# put the feet on the floor and the body on the Z axis
co = np.empty(len(mesh.data.vertices) * 3, np.float32)
mesh.data.vertices.foreach_get("co", co)
co = co.reshape(-1, 3)
cx = float(np.median(co[:, 0]))
cy = float((co[:, 1].min() + co[:, 1].max()) / 2)
z0 = float(co[:, 2].min())
co -= np.array([cx, cy, z0], np.float32)
mesh.data.vertices.foreach_set("co", co.ravel())
mesh.data.update()
H = float(co[:, 2].max())
front = -1.0 if co[co[:, 2] < .03 * H][:, 1].mean() < 0 else 1.0   # toes point to the front

# smaller textures: the 4.5 MB base colour becomes 1024 px
for img in bpy.data.images:
    if img.size[0] > 1024:
        img.scale(1024, 1024)

# --- skeleton -------------------------------------------------------------------------------
def P(x, h, y=0.0):
    return Vector((x, y * front, h * H))

J = {
    "hips": (P(0, .50), P(0, .58)), "spine": (P(0, .58), P(0, .70)), "chest": (P(0, .70), P(0, .83)),
    "neck": (P(0, .83), P(0, .875, -.01)), "head": (P(0, .875, -.01), P(0, 1.0, -.01)),
}
for s, n in ((1, "L"), (-1, "R")):
    J[f"upper_arm.{n}"] = (P(s * .225, .79), P(s * .275, .635))
    J[f"forearm.{n}"] = (P(s * .275, .635), P(s * .31, .50))
    J[f"hand.{n}"] = (P(s * .31, .50), P(s * .31, .41))
    J[f"thigh.{n}"] = (P(s * .11, .50), P(s * .135, .27))
    J[f"shin.{n}"] = (P(s * .135, .27), P(s * .135, .07))
    J[f"foot.{n}"] = (P(s * .135, .07), P(s * .14, .01, .12))
PARENT = {"spine": "hips", "chest": "spine", "neck": "chest", "head": "neck"}
for n in "LR":
    PARENT.update({f"upper_arm.{n}": "chest", f"forearm.{n}": f"upper_arm.{n}", f"hand.{n}": f"forearm.{n}",
                   f"thigh.{n}": "hips", f"shin.{n}": f"thigh.{n}", f"foot.{n}": f"shin.{n}"})

arm_data = bpy.data.armatures.new("XTECH_rig")
rig = bpy.data.objects.new("XTECH_rig", arm_data)
scn.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
eb = {}
for name, (a, b) in J.items():
    e = arm_data.edit_bones.new(name)
    e.head, e.tail = a, b
    e.roll = 0
    eb[name] = e
for c, p in PARENT.items():
    eb[c].parent = eb[p]
    eb[c].use_connect = False
bpy.ops.object.mode_set(mode="OBJECT")

# --- rigid weights by body part ---------------------------------------------------------------
h = co[:, 2] / H
ax = np.abs(co[:, 0])
side = np.where(co[:, 0] >= 0, "L", "R")
thr = np.where(h < .53, .235, np.where(h < .62, .205, np.where(h < .74, .175, .19)))
is_arm = (h > .395) & (h < .83) & (ax > thr)
is_leg = (~is_arm) & (h < .53) & ~((h > .40) & (ax < .05))


def ramp(x, a, b):  # 0 below a, 1 above b
    return np.clip((x - a) / (b - a), 0, 1)


W = {n: np.zeros(len(h), np.float32) for n in J}
d = .02
for n in "LR":
    m = is_arm & (side == n)
    up = ramp(h, .635 - d, .635 + d)
    lo = ramp(h, .50 - d, .50 + d)
    W[f"upper_arm.{n}"] += m * up
    W[f"forearm.{n}"] += m * (1 - up) * lo
    W[f"hand.{n}"] += m * (1 - lo)
    m = is_leg & (side == n)
    up = ramp(h, .27 - d, .27 + d)
    lo = ramp(h, .07 - d, .07 + d)
    W[f"thigh.{n}"] += m * up
    W[f"shin.{n}"] += m * (1 - up) * lo
    W[f"foot.{n}"] += m * (1 - lo)
m = ~(is_arm | is_leg)
a1, a2, a3, a4 = ramp(h, .58 - d, .58 + d), ramp(h, .70 - d, .70 + d), ramp(h, .83 - .01, .83 + .01), ramp(h, .865, .885)
W["hips"] += m * (1 - a1)
W["spine"] += m * a1 * (1 - a2)
W["chest"] += m * a2 * (1 - a3)
W["neck"] += m * a3 * (1 - a4)
W["head"] += m * a4
for name, w in W.items():
    vg = mesh.vertex_groups.new(name=name)
    for i in np.nonzero(w > 1e-3)[0]:
        vg.add([int(i)], float(w[i]), "REPLACE")
mesh.parent = rig
mod = mesh.modifiers.new("rig", "ARMATURE")
mod.object = rig

# --- animations -------------------------------------------------------------------------------
# rot(bone, axis, degrees): a rotation about an armature axis (X = robot's left, Y = back
# for front=-1, Z = up), turned into the bone's own frame. +X tips the top forward / the
# bottom of a hanging limb backward.
AX = {"X": Vector((1, 0, 0)), "Y": Vector((0, -front, 0)), "Z": Vector((0, 0, 1))}
REST = {b.name: b.matrix_local.to_3x3() for b in arm_data.bones}


def q(bone, spec):
    out = Quaternion()
    for axis, deg in spec:
        r = Quaternion(AX[axis], math.radians(deg)).to_matrix()
        out = (REST[bone].inverted() @ r @ REST[bone]).to_quaternion() @ out
    return out


def mirror(spec):  # same pose on the other side: Y and Z turns flip
    return [(a, -v if a in "YZ" else v) for a, v in spec]


def action(name, frames, keys, loop=True):
    """keys: list of (frame, {bone: [(axis, deg), ...]}, hips_lift)."""
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create()
    rig.animation_data.action = act
    bones = sorted({b for _, pose, *_ in keys for b in pose} | {"hips"})
    for f, pose, *lift in keys + ([(frames, keys[0][1], *keys[0][2:])] if loop else []):
        for b in bones:
            pb = rig.pose.bones[b]
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = q(b, pose.get(b, []))
            pb.keyframe_insert("rotation_quaternion", frame=f)
        pb = rig.pose.bones["hips"]
        pb.location = Vector((0, (lift[0] if lift else 0) * H, 0))
        pb.keyframe_insert("location", frame=f)
    for b in rig.pose.bones:
        b.rotation_quaternion = Quaternion()
        b.location = Vector()
    return act


def both(l_spec, side_l="L"):
    return {f"{k}.L": v for k, v in l_spec.items()} | {f"{k}.R": mirror(v) for k, v in l_spec.items()}


arms_down = {"upper_arm": [("Y", 4)], "forearm": [("X", -8)]}
SIT_LEGS = {"thigh.L": [("X", -88)], "thigh.R": [("X", -88)], "shin.L": [("X", 88)], "shin.R": [("X", 88)],
            "foot.L": [("X", -4)], "foot.R": [("X", -4)]}
TYPE_ARMS = {"upper_arm": [("X", -28), ("Y", -6)], "forearm": [("X", -62), ("Z", 8)], "hand": [("X", 8)]}

for a in list(bpy.data.actions):
    if a.name in ("Idle", "Walk", "Type", "Sit", "SitType", "Think", "Cheer", "Sad", "Wave", "Sleep"):
        bpy.data.actions.remove(a)

action("Idle", 60, [
    (0, both(arms_down) | {"chest": [("X", 0)], "head": [("Z", -4)]}),
    (30, both({"upper_arm": [("Y", 5)], "forearm": [("X", -11)]}) | {"chest": [("X", -2)], "head": [("Z", 5), ("X", -2)]}),
])
walk = []
for i, ph in enumerate((0, 1, 0, 1)):
    s = 1 if i % 2 == 0 else -1
    walk.append((i * 8, {
        "thigh.L": [("X", -24 * s)], "thigh.R": [("X", 24 * s)],
        "shin.L": [("X", 8 if s > 0 else 30)], "shin.R": [("X", 30 if s > 0 else 8)],
        "upper_arm.L": [("X", 18 * s), ("Y", 5)], "upper_arm.R": [("X", -18 * s), ("Y", -5)],
        "forearm.L": [("X", -20)], "forearm.R": [("X", -20)],
        "spine": [("Z", 4 * s)], "chest": [("X", 3)],
    }, .01 if i % 2 else -.005))
action("Walk", 32, walk[:4])
action("Type", 20, [
    (0, both(TYPE_ARMS) | {"head": [("X", 14)], "hand.L": [("X", 14)], "hand.R": [("X", 2)]}),
    (5, both(TYPE_ARMS) | {"head": [("X", 14), ("Z", 3)], "hand.L": [("X", 2)], "hand.R": [("X", 14)]}),
    (10, both(TYPE_ARMS) | {"head": [("X", 13)], "hand.L": [("X", 12)], "hand.R": [("X", 4)]}),
    (15, both(TYPE_ARMS) | {"head": [("X", 14), ("Z", -3)], "hand.L": [("X", 3)], "hand.R": [("X", 13)]}),
])
sit_arms = {"upper_arm": [("X", -20), ("Y", 4)], "forearm": [("X", -45)]}
action("Sit", 60, [
    (0, SIT_LEGS | both(sit_arms) | {"head": [("Z", -5)], "spine": [("X", -3)]}),
    (30, SIT_LEGS | both(sit_arms) | {"head": [("Z", 6), ("X", 3)], "spine": [("X", -2)], "chest": [("X", -2)]}),
])
action("SitType", 20, [
    (0, SIT_LEGS | both(TYPE_ARMS) | {"spine": [("X", 6)], "head": [("X", 12)], "hand.L": [("X", 16)], "hand.R": [("X", 2)]}),
    (5, SIT_LEGS | both(TYPE_ARMS) | {"spine": [("X", 6)], "head": [("X", 12), ("Z", 4)], "hand.L": [("X", 2)], "hand.R": [("X", 16)]}),
    (10, SIT_LEGS | both(TYPE_ARMS) | {"spine": [("X", 7)], "head": [("X", 11)], "hand.L": [("X", 14)], "hand.R": [("X", 3)]}),
    (15, SIT_LEGS | both(TYPE_ARMS) | {"spine": [("X", 6)], "head": [("X", 12), ("Z", -4)], "hand.L": [("X", 3)], "hand.R": [("X", 15)]}),
])
think = {"upper_arm.R": [("X", -38), ("Z", -20)], "forearm.R": [("X", -125)], "hand.R": [("X", -10)],
         "upper_arm.L": [("X", -15), ("Y", 4)], "forearm.L": [("X", -70), ("Z", -30)]}
action("Think", 60, [
    (0, think | {"head": [("Y", 10), ("X", 6)]}),
    (30, think | {"head": [("Y", 12), ("X", 2), ("Z", 6)]}),
])
cheer_up = {"upper_arm.L": [("Y", -160)], "upper_arm.R": [("Y", 160)], "forearm.L": [("Y", -10)], "forearm.R": [("Y", 10)]}
cheer_mid = {"upper_arm.L": [("Y", -140)], "upper_arm.R": [("Y", 140)], "forearm.L": [("Y", -30)], "forearm.R": [("Y", 30)]}
action("Cheer", 24, [
    (0, cheer_up | {"head": [("X", -12)], "chest": [("X", -6)]}, .0),
    (6, cheer_mid | {"head": [("X", -8)], "thigh.L": [("X", -10)], "thigh.R": [("X", -10)], "shin.L": [("X", 20)], "shin.R": [("X", 20)]}, .04),
    (12, cheer_up | {"head": [("X", -12)], "chest": [("X", -6)]}, .0),
    (18, cheer_mid | {"head": [("X", -8)]}, .03),
])
sad = both({"upper_arm": [("Y", 2), ("X", 6)], "forearm": [("X", -4)]}) | {"head": [("X", 32)], "chest": [("X", 12)], "spine": [("X", 6)]}
action("Sad", 80, [
    (0, sad | {"head": [("X", 32), ("Z", -6)]}, -.005),
    (40, sad | {"head": [("X", 34), ("Z", 6)]}, -.01),
])
wave_a = {"upper_arm.R": [("Y", 150)], "forearm.R": [("Y", 25)], "upper_arm.L": [("Y", 4)], "forearm.L": [("X", -8)]}
wave_b = {"upper_arm.R": [("Y", 150)], "forearm.R": [("Y", -20)], "upper_arm.L": [("Y", 4)], "forearm.L": [("X", -8)]}
action("Wave", 24, [
    (0, wave_a | {"head": [("Z", -8)]}),
    (6, wave_b | {"head": [("Z", -8)]}),
    (12, wave_a | {"head": [("Z", -8)]}),
    (18, wave_b | {"head": [("Z", -8)]}),
])
# asleep on its back: the hips tip the whole body back to flat, arms by its sides, slow breathing
lie = {"hips": [("X", -90)], "upper_arm.L": [("Y", -6)], "upper_arm.R": [("Y", 6)],
       "forearm.L": [("X", -6)], "forearm.R": [("X", -6)], "foot.L": [("X", 20)], "foot.R": [("X", 20)]}
action("Sleep", 120, [
    (0, lie | {"chest": [("X", 0)], "head": [("Z", 14), ("X", -4)]}),
    (60, lie | {"chest": [("X", -3)], "head": [("Z", 16), ("X", -6)]}),
])
rig.animation_data.action = bpy.data.actions["Idle"]

# --- glowing visor: make the emissive strong enough to bloom ----------------------------------
for mat in mesh.data.materials:
    if mat and mat.node_tree:
        for nd in mat.node_tree.nodes:
            if nd.type == "BSDF_PRINCIPLED" and "Emission Strength" in nd.inputs:
                nd.inputs["Emission Strength"].default_value = 2.0

# --- export -----------------------------------------------------------------------------------
os.makedirs(os.path.dirname(BLEND), exist_ok=True)
for o in scn.objects:
    o.select_set(o in (mesh, rig))
bpy.ops.export_scene.gltf(
    filepath=OUT, use_selection=True, export_format="GLB", export_animations=True,
    export_animation_mode="ACTIONS", export_image_format="JPEG", export_jpeg_quality=85,
    export_skins=True, export_apply=False, export_yup=True,
)
bpy.ops.wm.save_as_mainfile(filepath=BLEND, copy=True)
json.dump({
    "verts": len(mesh.data.vertices), "H": H, "front": front, "bones": len(arm_data.bones),
    "unweighted": int((sum(W.values()) < 1e-3).sum()), "actions": [a.name for a in bpy.data.actions],
    "out_mb": round(os.path.getsize(OUT) / 1e6, 2),
}, open(REPORT, "w"))
bpy.context.window.scene = home
print("RIG OK", REPORT)

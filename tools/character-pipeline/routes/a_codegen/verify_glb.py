"""Check a built knight: raw glTF skin data plus a fresh Blender re-import against the rig table it was built for.

usage: verify_glb.py <knight.glb> <rigs/table.json>
"""
import json
import struct
import sys

import bpy
import numpy as np

glb, table = sys.argv[1:3]
rig = {b["name"]: b for b in json.load(open(table))["bones"]}
raw = open(glb, "rb").read()
n = struct.unpack("<I", raw[12:16])[0]
js = json.loads(raw[20:20 + n])
binary = raw[20 + n + 8:]
CT = {5120: "b", 5121: "B", 5122: "<h", 5123: "<H", 5125: "<I", 5126: "<f"}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
bad = []


def check(name, ok, val=""):
    print(("ok   " if ok else "FAIL ") + name, val)
    if not ok:
        bad.append(name)


def acc(i):
    a = js["accessors"][i]
    bv = js["bufferViews"][a["bufferView"]]
    return np.frombuffer(binary, CT[a["componentType"]], a["count"] * NC[a["type"]],
                         bv.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(a["count"], -1)


check("no required extensions (Draco, meshopt, quantization)", not js.get("extensionsRequired"), js.get("extensionsUsed", []))
check("no animations expected", "animations" not in js)
tris = 0
for m in js["meshes"]:
    for p in m["primitives"]:
        at = p["attributes"]
        tris += js["accessors"][p["indices"]]["count"] // 3
        w, j = acc(at["WEIGHTS_0"]).astype(float), acc(at["JOINTS_0"])
        check("at most 4 influences", "WEIGHTS_1" not in at, f"used per vertex: max {int((w > 0).sum(1).max())}")
        check("weights normalised", abs(w.sum(1) - 1).max() < 1e-4, f"max error {abs(w.sum(1) - 1).max():.1e}")
        check("no unweighted vertices", w.sum(1).min() > 0.99)
        uv = acc(at["TEXCOORD_0"])
        check("uv inside 0..1", uv.min() >= 0 and uv.max() <= 1)
        print("     vertices after split:", len(w), "attributes:", sorted(at))
print("     triangles:", tris)
for im in js["images"]:
    print("     image", im["name"], im["mimeType"], js["bufferViews"][im["bufferView"]]["byteLength"], "bytes")
for m in js["materials"]:
    print("     material", json.dumps(m))
names = [js["nodes"][i]["name"] for i in js["skins"][0]["joints"]]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
mesh = max((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
ab = arm.data.bones
check("same bone names", set(rig) == {b.name for b in ab}, f"{len(ab)} bones, {len(names)} skin joints")
check("same parents", all((ab[n].parent.name if ab[n].parent else None) == b["parent"] for n, b in rig.items()))
far = max(np.abs(np.array(ab[n].head_local) - b["head"]).max() for n, b in rig.items())
check("same joint positions", far < 1e-4, f"max difference {far:.1e} m")
axes = lambda b: (np.subtract(b["tail"], b["head"]) / np.linalg.norm(np.subtract(b["tail"], b["head"])), np.array(b["z_axis"]))
bent = max(np.degrees(np.linalg.norm(np.array(ab[n].matrix_local.col[c][:3]) - v)) for n, b in rig.items() for c, v in zip((1, 2), axes(b)))
check("same bone axes", bent < 0.1, f"max difference {bent:.3f} deg")
V = np.array([mesh.matrix_world @ v.co for v in mesh.data.vertices])
check("feet on the ground", abs(V[:, 2].min()) < 0.005, f"min z {V[:, 2].min():.4f}")
print("     bounding box", V.min(0).round(3), V.max(0).round(3))
foot = V[V[:, 2] < 0.05]
check("faces -Y (toes further from the ankle than the heel)", -foot[:, 1].min() > foot[:, 1].max(), f"foot y {foot[:, 1].min():.3f}..{foot[:, 1].max():.3f}")
sym = V[:, 0].min() + V[:, 0].max()
check("left/right extent symmetric", abs(sym) < 1e-3, f"{sym:.5f}")
print("RESULT", "FAILED: " + ", ".join(bad) if bad else "all checks passed")
sys.exit(bool(bad))

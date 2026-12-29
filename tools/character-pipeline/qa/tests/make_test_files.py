#!/usr/bin/env python3
"""Builds one contract-shaped character and a set of deliberately broken copies, to prove that each check fires.

    python3 tests/make_test_files.py <AnimationLibrary_Godot_Standard.gltf> <out dir>

The good file is the CC0 Quaternius mannequin with clips renamed to the contract. Nothing here is shipped.
"""

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from glblib import Glb, compose  # noqa: E402

CLIPS = {"idle": "Idle_Loop", "walk": "Walk_Loop", "run": "Jog_Fwd_Loop", "jump_start": "Jump_Start",
         "fall": "Jump_Loop", "land": "Jump_Land", "attack_1": "Sword_Attack"}


def contract_file(source):
    """The UAL library cut down to the contract: 7 clips, clean tracks, weapon_r."""
    glb = Glb(source)
    doc = glb.doc
    old_names = {old: new for new, old in CLIPS.items()}
    doc["animations"] = [a for a in doc["animations"] if a["name"] in old_names]
    for a in doc["animations"]:
        a["name"] = old_names[a["name"]]
        a["channels"] = [c for c in a["channels"] if c["target"]["path"] == "rotation"
                         or c["target"]["path"] == "translation" and glb.names[c["target"]["node"]] in ("root", "DEF-hips")]
    # weapon_r: the hand's fingers point along its +Y and the thumb side is +Z, so the blade leaves along +Z.
    hand = glb.index["DEF-hand.R"]
    turn, shift = [np.sqrt(0.5), 0, 0, np.sqrt(0.5)], [-0.03, 0.085, 0.0]
    doc["nodes"].append({"name": "weapon_r", "translation": shift, "rotation": turn})
    doc["nodes"][hand].setdefault("children", []).append(len(doc["nodes"]) - 1)
    skin = doc["skins"][0]
    bind = np.linalg.inv(glb.inverse_bind(skin)[skin["joints"].index(hand)]) @ compose(shift, turn, [1, 1, 1])
    matrices = np.concatenate([glb.inverse_bind(skin), np.linalg.inv(bind)[None]]).transpose(0, 2, 1).reshape(-1, 16)
    skin["joints"].append(len(doc["nodes"]) - 1)
    skin["inverseBindMatrices"] = glb.add_accessor(matrices, "MAT4")
    return glb


def sword(path, axis=1):
    """A stand-in blade, guard and grip made of three boxes."""
    corners = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
    faces = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                      [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    doc = {"asset": {"version": "2.0", "generator": "make_test_files.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"name": "sword", "mesh": 0}], "meshes": [{"name": "sword", "primitives": []}],
           "materials": [{"name": "steel", "pbrMetallicRoughness": {"baseColorFactor": [.75, .76, .78, 1], "metallicFactor": 1, "roughnessFactor": .3}},
                         {"name": "brass", "pbrMetallicRoughness": {"baseColorFactor": [.8, .6, .25, 1], "metallicFactor": 1, "roughnessFactor": .4}},
                         {"name": "leather", "pbrMetallicRoughness": {"baseColorFactor": [.12, .06, .03, 1], "metallicFactor": 0, "roughnessFactor": .8}}],
           "buffers": [], "bufferViews": [], "accessors": []}
    glb = Glb.__new__(Glb)
    glb.doc, glb.buffers, glb.path = doc, [], Path(path)
    for material, low, high in ((0, (-.022, .08, -.004), (.022, .82, .004)), (1, (-.09, .055, -.012), (.09, .08, .012)),
                                (2, (-.015, -.055, -.012), (.015, .055, .012)), (1, (-.022, -.095, -.02), (.022, -.055, .02))):
        points = (np.array(low) + corners * (np.array(high) - low))[faces].reshape(-1, 3)
        normal = np.repeat(np.cross(points[1::3] - points[::3], points[2::3] - points[::3]), 3, 0)
        points, normal = np.roll(points, axis - 1, 1), np.roll(normal, axis - 1, 1)
        doc["meshes"][0]["primitives"].append({"material": material, "attributes": {
            "POSITION": glb.add_accessor(points, "VEC3"),
            "NORMAL": glb.add_accessor(normal / np.linalg.norm(normal, axis=1, keepdims=True), "VEC3")}})
    glb.write(path)


def channel(doc, glb, clip, bone, path):
    animation = next(a for a in doc["animations"] if a["name"] == clip)
    found = next(c for c in animation["channels"] if c["target"] == {"node": glb.names.index(bone), "path": path})
    return animation, found, animation["samplers"][found["sampler"]]


# --- one defect per function; each edits a fresh copy of the good file --------------------------------

def missing_clip(g):
    g.doc["animations"] = [a for a in g.doc["animations"] if a["name"] != "land"]


def five_influences(g):
    for p in g.doc["meshes"][0]["primitives"]:
        half = g.add_accessor(g.accessor(p["attributes"]["WEIGHTS_0"]) / 2, "VEC4")
        p["attributes"].update({"WEIGHTS_0": half, "WEIGHTS_1": half, "JOINTS_1": p["attributes"]["JOINTS_0"]})


def bad_weights(g):
    for p in g.doc["meshes"][0]["primitives"]:
        w = g.accessor(p["attributes"]["WEIGHTS_0"]) * 0.8
        w[:20] = 0
        p["attributes"]["WEIGHTS_0"] = g.add_accessor(w, "VEC4")


def limb_translation(g):
    a, _, s = channel(g.doc, g, "walk", "DEF-forearm.L", "rotation")
    count = g.doc["accessors"][s["input"]]["count"]
    values = np.repeat(g.rest_t[g.index["DEF-forearm.L"]][None], count, 0) + np.linspace(0, 0.1, count)[:, None]
    a["samplers"].append({"input": s["input"], "output": g.add_accessor(values, "VEC3")})
    a["channels"].append({"sampler": len(a["samplers"]) - 1, "target": {"node": g.index["DEF-forearm.L"], "path": "translation"}})


def scale_track(g):
    a, _, s = channel(g.doc, g, "run", "DEF-head", "rotation")
    count = g.doc["accessors"][s["input"]]["count"]
    a["samplers"].append({"input": s["input"], "output": g.add_accessor(np.full((count, 3), 1.2), "VEC3")})
    a["channels"].append({"sampler": len(a["samplers"]) - 1, "target": {"node": g.index["DEF-head"], "path": "scale"}})


def wrong_facing(g):
    g.doc["nodes"][g.index["Rig"]]["rotation"] = [0, 1, 0, 0]


def feet_below_ground(g):
    g.doc["nodes"][g.index["Rig"]]["translation"] = [0, -0.1, 0]


def draco_flag(g):
    g.doc["extensionsUsed"] = g.doc["extensionsRequired"] = ["KHR_draco_mesh_compression"]


def quantized(g):
    g.doc["extensionsUsed"] = g.doc["extensionsRequired"] = ["KHR_mesh_quantization"]


def loop_pop(g):
    """run: the last fifth of the left thigh's motion drifts 25 degrees away, so the loop snaps back."""
    _, _, s = channel(g.doc, g, "run", "DEF-thigh.L", "rotation")
    q = g.accessor(s["output"]).astype(float).copy()
    n = len(q)
    for i in range(n * 4 // 5, n):
        half = np.radians(25) / 2 * (i - n * 4 // 5 + 1) / (n - n * 4 // 5)
        q[i] = multiply(q[i], [np.sin(half), 0, 0, np.cos(half)])
    s["output"] = g.add_accessor(q, "VEC4")


def frame_pop(g):
    """attack_1: one single frame of the left arm is 60 degrees off."""
    _, _, s = channel(g.doc, g, "attack_1", "DEF-upper_arm.L", "rotation")
    q = g.accessor(s["output"]).astype(float).copy()
    q[len(q) // 2] = multiply(q[len(q) // 2], [np.sin(np.pi / 6), 0, 0, np.cos(np.pi / 6)])
    s["output"] = g.add_accessor(q, "VEC4")


def nan_key(g):
    _, _, s = channel(g.doc, g, "idle", "DEF-head", "rotation")
    q = g.accessor(s["output"]).copy()
    q[3] = np.nan
    s["output"] = g.add_accessor(q, "VEC4")


def bone_renamed(g):
    g.doc["nodes"][g.index["DEF-shin.L"]]["name"] = "shin_l"


def root_motion(g):
    a, _, s = channel(g.doc, g, "walk", "root", "rotation")
    longest = max((x["input"] for x in a["samplers"]), key=lambda i: g.doc["accessors"][i]["count"])
    count = g.doc["accessors"][longest]["count"]
    a["channels"] = [c for c in a["channels"] if c["target"] != {"node": g.index["root"], "path": "translation"}]
    a["samplers"].append({"input": longest, "output": g.add_accessor(np.outer(np.linspace(0, 1.8, count), [0, 0, 1]), "VEC3")})
    a["channels"].append({"sampler": len(a["samplers"]) - 1, "target": {"node": g.index["root"], "path": "translation"}})


def bent_rest(g):
    """A-pose instead of T-pose: the left upper arm rests 40 degrees lower (mesh binding adjusted too)."""
    node, i = g.doc["nodes"][g.index["DEF-upper_arm.L"]], g.index["DEF-upper_arm.L"]
    before = g.global_matrices()
    node["rotation"] = multiply(node["rotation"], [0, 0, np.sin(np.radians(20)), np.cos(np.radians(20))]).tolist()
    g.rest_r[i] = node["rotation"]
    skin = g.doc["skins"][0]
    inverse = g.inverse_bind(skin)
    inverse = np.linalg.inv(g.global_matrices()[skin["joints"]]) @ before[skin["joints"]] @ inverse
    skin["inverseBindMatrices"] = g.add_accessor(inverse.transpose(0, 2, 1).reshape(-1, 16), "MAT4")


def no_weapon_bone(g):
    g.doc["nodes"][g.index.get("weapon_r", len(g.doc["nodes"]) - 1)]["name"] = "grip"


def extra_loop_frame(g):
    """walk: the last key is repeated one frame later, the classic Blender export mistake (a hitch, not a pop)."""
    a = next(a for a in g.doc["animations"] if a["name"] == "walk")
    for s in a["samplers"]:
        t, v = g.accessor(s["input"]), g.accessor(s["output"])
        if len(t) > 2:
            s["input"] = g.add_accessor(np.append(t, t[-1] + 1 / 24), "SCALAR")
            s["output"] = g.add_accessor(np.concatenate([v, v[-1:]]), "VEC4" if v.shape[1] == 4 else "VEC3")


DEFECTS = [missing_clip, five_influences, bad_weights, limb_translation, scale_track, wrong_facing, feet_below_ground,
           draco_flag, quantized, loop_pop, frame_pop, nan_key, bone_renamed, root_motion, bent_rest, no_weapon_bone,
           extra_loop_frame]


def multiply(a, b):
    """Quaternion product a * b, (x, y, z, w)."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return np.array([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz])


def main():
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    contract_file(source).write(out / "good.glb")
    sword(out / "sword.glb")
    sword(out / "sword_sideways.glb", axis=0)
    for defect in DEFECTS:
        g = Glb(out / "good.glb")
        defect(g)
        g.write(out / f"{defect.__name__}.glb")
    data = (out / "good.glb").read_bytes()
    (out / "truncated.glb").write_bytes(data[:len(data) // 2])
    print(json.dumps(sorted(p.name for p in out.glob("*.glb"))))


if __name__ == "__main__":
    main()

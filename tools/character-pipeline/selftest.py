"""Checks of the shared code on synthetic variants of the canonical rig (a few seconds, no Blender).

    python selftest.py
"""

import json
import tempfile
from pathlib import Path

import numpy as np

import assemble_character
from charlib import gltf_io as g
from charlib import measure, rigdef

HERE = Path(__file__).resolve().parent
CLIPS = HERE / "clip_sets/clips_library.glb"


def variant(path, leg=1.0, turn=False):
    """Save the mannequin with longer legs and/or arbitrarily re-oriented bone axes."""
    model = g.Gltf.load(rigdef.RIG_FILE)
    nodes, skin = model.data["nodes"], model.data["skins"][0]
    rig = g.Rig.from_gltf(model)
    rng = np.random.default_rng(3)
    rest_t = rig.rest_t.copy()
    for side in "LR":
        for bone in ("shin", "foot"):
            rest_t[rig.index[f"DEF-{bone}.{side}"]] *= leg
    extra = (leg - 1) * np.linalg.norm(rig.rest_t[[rig.index["DEF-shin.L"], rig.index["DEF-foot.L"]]], axis=1).sum()
    rest_t[rig.index["DEF-hips"], 2] += extra
    pos, rot = g.Rig(rig.names, rig.parents, rest_t, rig.rest_q, rig.base).rest_global()
    if turn:
        rot = g.qmul(rot, g.qnorm(rng.normal(size=rot.shape)))
    ibm = []
    for j, name in enumerate(rig.names):
        p = rig.parents[j]
        pq, pt = (np.array([0, 0, 0, 1.0]), np.zeros(3)) if p < 0 else (rot[p], pos[p])
        node = nodes[model.node(name)]
        node["translation"] = g.qrot(g.qinv(pq), pos[j] - pt).tolist()
        node["rotation"] = g.qmul(g.qinv(pq), rot[j]).tolist()
    for joint in skin["joints"]:
        j = rig.index[nodes[joint]["name"]]
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = g.qto_matrix(rot[j]), pos[j]
        inverse = np.linalg.inv(m)
        inverse[3] = (0, 0, 0, 1)
        ibm.append(inverse.T.reshape(16))
    skin["inverseBindMatrices"] = model.add(np.array(ibm, np.float32), "MAT4")
    model.save(path)


def joints(path, clip):
    model = g.Gltf.load(path)
    rig = g.Rig.from_gltf(model)
    c = g.read_clip(model, clip, rig)
    pos, _ = rig.fk(c.q, c.t)
    return pos[:, [rig.index[n] for n in sorted(rig.names) if n != "weapon_r"]], rig, c


def main():
    bad = 0

    def check(name, ok, text=""):
        nonlocal bad
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {text}")

    quiet = {"log": lambda *_: None}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        assemble_character.assemble(rigdef.RIG_FILE, [CLIPS], tmp / "same.glb", **quiet)
        for clip in ("run", "attack_1", "land"):
            a, b = joints(CLIPS, clip)[0], joints(tmp / "same.glb", clip)[0]
            check(f"{clip}: same rig copies exactly", np.abs(a - b).max() < 1e-5, f"{1000 * np.abs(a - b).max():.4f} mm")

        variant(tmp / "axes.glb", turn=True)
        assemble_character.assemble(tmp / "axes.glb", [CLIPS], tmp / "axes_out.glb", **quiet)
        for clip in ("run", "attack_1"):
            a, b = joints(CLIPS, clip)[0], joints(tmp / "axes_out.glb", clip)[0]
            check(f"{clip}: other bone axes, same motion", np.abs(a - b).max() < 1e-3, f"{1000 * np.abs(a - b).max():.3f} mm")
        tips = [measure.blade(*joints(f, "attack_1")[1:])[1] for f in (tmp / "same.glb", tmp / "axes_out.glb")]
        check("weapon_r: same blade path on other bone axes", np.abs(tips[0] - tips[1]).max() < 1e-3)

        variant(tmp / "tall.glb", leg=1.10)
        assemble_character.assemble(tmp / "tall.glb", [CLIPS], tmp / "tall_out.glb", **quiet)
        for clip in ("idle", "walk", "run"):
            _, rig, c = joints(tmp / "tall_out.glb", clip)
            low = measure.foot_points(rig, c)[:, :, :2, 1].min() * 100
            check(f"{clip}: 10 % longer legs still reach the ground", -4 < low < 3, f"lowest sole point {low:+.1f} cm")
        _, rig, _ = joints(tmp / "tall_out.glb", "idle")
        check("weapon_r added", "weapon_r" in rig.index)

        # the grip follows the length of the hand; both values were chosen by eye in Godot
        for table, wanted in (("canonical_ual", 0.098), ("agent_rig", 0.078)):
            bones = {b["name"]: np.array(b["head"]) for b in json.loads((HERE / f"rigs/{table}.json").read_text())["bones"]}
            got = rigdef.grip_distance(bones[rigdef.HAND], [bones[k] for k in rigdef.KNUCKLES])
            check(f"grip on {table}", abs(got - wanted) < 1e-6, f"{100 * got:.1f} cm from the wrist")

        # putting the same clips on a finished character again must change nothing (build_all.py --reattach)
        assemble_character.assemble(tmp / "tall_out.glb", [CLIPS], tmp / "again.glb", **quiet)
        check("re-attaching clips is idempotent", (tmp / "tall_out.glb").read_bytes() == (tmp / "again.glb").read_bytes())

        model = g.Gltf.load(tmp / "same.glb")
        paths = {(c["target"]["path"], model.data["nodes"][c["target"]["node"]]["name"] in g.TRANSLATED)
                 for a in model.data["animations"] for c in a["channels"]}
        check("only rotation tracks, translation on root/hips", paths == {("rotation", True), ("rotation", False),
                                                                         ("translation", True)})
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()

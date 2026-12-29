"""Reads a rig table (../rigs/*.json) and turns it into the solver's rig and into an empty skeleton file.

A rig table lists, parents first, `name`, `parent`, `head`, `tail` and `z_axis` per bone in Blender space (metres, Z up,
the character faces -Y, its left is +X, arms in a T-pose).  Nothing else is needed to build clips: no Blender, no
third-party file.
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
from charlib import gltf_io as g  # noqa: E402
import rigpose  # noqa: E402

DEFAULT_RIG = HERE.parent / "rigs/canonical_ual.json"
WEAPON = "weapon_r"
# Blender space -> glTF space.  Bones keep their own local axes, so rotations are only multiplied from the left.
TO_GLTF = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)


def read_table(path=DEFAULT_RIG):
    """[{name, parent, head, rot}] with rot = the bone's local axes as columns (Y runs from head to tail)."""
    out = []
    for b in json.loads(Path(path).read_text())["bones"]:
        if b["name"] == WEAPON:   # placed below from the grip, so that every rig holds the sword the same way
            continue
        y = rigpose.unit(np.array(b["tail"], float) - b["head"])
        z = np.array(b["z_axis"], float)
        z = rigpose.unit(z - y * (y @ z))
        out.append(dict(name=b["name"], parent=b["parent"], head=np.array(b["head"], float), rot=np.column_stack([np.cross(y, z), y, z])))
    return out


def load_rig(path=DEFAULT_RIG):
    return rigpose.Rig(read_table(path))


def skeleton_gltf(rig, armature="Rig"):
    """A glTF with the joints, one skin and `weapon_r`, no mesh: what the clips are written into."""
    gltf = g.Gltf.empty("3d-game-demos character-pipeline/anim_codegen")
    nodes = gltf.data["nodes"]
    bones = [(n, rig.parent[n], rig.head[n], rig.rest[n]) for n in rig.names]
    hand = "DEF-hand.R"
    edge, blade = rigpose.EDGE_REST, rigpose.BLADE_REST
    bones.append((WEAPON, hand, rig.head[hand] + rigpose.GRIP_OFFSET, np.column_stack([edge, blade, np.cross(edge, blade)])))
    world, at, binds = {}, {}, []
    for name, parent, head, rot in bones:
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = TO_GLTF @ rot, TO_GLTF @ head
        world[name] = m
        local = m if parent is None else np.linalg.inv(world[parent]) @ m
        at[name] = len(nodes)
        nodes.append({"name": name, "translation": [round(float(v), 7) for v in local[:3, 3]],
                      "rotation": [float(np.float32(v)) for v in g.qfrom_matrix(local[:3, :3])]})
        if parent is not None:
            nodes[at[parent]].setdefault("children", []).append(at[name])
        bind = np.linalg.inv(m)
        bind[3] = (0, 0, 0, 1)
        binds.append(bind.T.ravel())
    nodes.append({"name": armature, "children": [at["root"]]})
    gltf.data["scenes"][0]["nodes"] = [len(nodes) - 1]
    gltf.data["skins"] = [{"name": armature, "joints": list(at.values()),
                           "inverseBindMatrices": gltf.add(np.array(binds, np.float32), "MAT4")}]
    return gltf


def to_clip(rig, skeleton, name, D, P, fps, loop):
    """Solver output (rotation away from rest per bone, joint positions) as a glTF clip.  skeleton: charlib's Rig of the
    file above."""
    bones = skeleton.names
    q = np.broadcast_to(skeleton.rest_q, (len(D), len(bones), 4)).copy()
    t = np.broadcast_to(skeleton.rest_t, (len(D), len(bones), 3)).copy()
    index = {n: i for i, n in enumerate(rig.names)}
    hips = index["DEF-hips"]
    for j, bone in enumerate(bones):
        if bone == WEAPON:
            continue
        i, parent = index[bone], rig.parent[bone]
        R = rig.rest[bone]
        if parent is None:
            q[:, j] = g.qfrom_matrix(np.einsum("ij,njk,kl->nil", TO_GLTF, D[:, i], R))
        else:
            up = np.einsum("nij,jk->nik", D[:, index[parent]], rig.rest[parent])
            q[:, j] = g.qfrom_matrix(np.einsum("nji,njk,kl->nil", up, D[:, i], R))
        if bone == "DEF-hips":
            t[:, j] = (P[:, hips] - rig.head["root"]) @ rig.rest["root"]
    return g.Clip(name, fps, g.qcontinuous(q), t, bones, loop)


def from_clip(rig, clip):
    """The reverse: a glTF clip on this rig -> (D, P) arrays in rig.names order, Blender space."""
    head = np.array([rig.head[n] for n in rig.names])
    rest = np.array([rig.rest[n] for n in rig.names])
    index = {n: i for i, n in enumerate(rig.names)}
    D, P = np.zeros((len(clip), len(head), 3, 3)), np.zeros((len(clip), len(head), 3))
    local = g.qto_matrix(clip.q)
    for i, n in enumerate(rig.names):
        j = clip.bones.index(n)
        if rig.parent[n] is None:
            D[:, i], P[:, i] = TO_GLTF.T @ local[:, j] @ rest[i].T, clip.t[:, j] @ TO_GLTF
            continue
        p = index[rig.parent[n]]
        up = D[:, p] @ rest[p]
        D[:, i] = up @ local[:, j] @ rest[i].T
        if n == "DEF-hips":
            P[:, i] = P[:, p] + np.einsum("nij,nj->ni", up, clip.t[:, j])
        else:
            P[:, i] = P[:, p] + D[:, p] @ (head[i] - head[p])
    return D, P

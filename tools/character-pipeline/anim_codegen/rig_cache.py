"""Reads the canonical rig + mannequin from the UAL gltf (via bpy) into plain numpy, cached as .npz in a work dir.

`load_rig()` never touches animation data. `load_reference()` samples the UAL actions and is used ONLY by the comparison
tools (preview.py, measure.py), never by the clip generator.
"""
import os
import numpy as np

SCRATCH = "/tmp/claude-0/s/749146654476/scratchpad/characters-work"
UAL = os.environ.get("UAL_GLTF", SCRATCH + "/dl/ual/glTF/AnimationLibrary_Godot_Standard.gltf")
WORK = os.environ.get("ANIM_CODEGEN_WORK", SCRATCH + "/w04")

REFERENCE = {"idle": "Idle_Loop", "walk": "Walk_Loop", "run": "Jog_Fwd_Loop", "jump_start": "Jump_Start",
             "fall": "Jump_Loop", "land": "Jump_Land", "attack_1": "Sword_Attack"}


def import_ual():
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=UAL)
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    return bpy.data.objects["Rig"], bpy.data.objects["Mannequin"]


def load_rig():
    path = os.path.join(WORK, "rig.npz")
    if not os.path.exists(path):
        arm, me = import_ual()
        bones = [b for b in arm.data.bones]
        names = [b.name for b in bones]
        mesh = me.data
        mesh.calc_loop_triangles()
        W = np.zeros((len(mesh.vertices), len(names)), np.float32)
        gi = {g.index: names.index(g.name) for g in me.vertex_groups if g.name in names}
        for i, v in enumerate(mesh.vertices):
            for g in v.groups:
                if g.group in gi:
                    W[i, gi[g.group]] = g.weight
        W /= W.sum(1, keepdims=True)
        os.makedirs(WORK, exist_ok=True)
        np.savez(path, names=names, parents=[b.parent.name if b.parent else "" for b in bones],
                 heads=[list(b.head_local) for b in bones],
                 rots=[[list(r) for r in b.matrix_local.to_3x3().normalized()] for b in bones],
                 verts=[list(v.co) for v in mesh.vertices],
                 tris=[list(t.vertices) for t in mesh.loop_triangles], weights=W)
    z = np.load(path)
    from rigpose import Rig
    rig = Rig([dict(name=str(n), parent=str(p) or None, head=h, rot=r)
               for n, p, h, r in zip(z["names"], z["parents"], z["heads"], z["rots"])])
    return rig, dict(verts=z["verts"], tris=z["tris"], weights=z["weights"])


def load_reference():
    """{contract clip: dict(fps, D (frames, bones, 3, 3), P (frames, bones, 3))} sampled from the UAL actions."""
    path = os.path.join(WORK, "reference.npz")
    if not os.path.exists(path):
        import bpy
        arm, _ = import_ual()
        sc = bpy.context.scene
        out = {}
        for ours, name in REFERENCE.items():
            a = bpy.data.actions[name]
            arm.animation_data_create()
            arm.animation_data.action = a
            arm.animation_data.action_slot = a.slots[0]
            Ds, Ps = [], []
            for f in range(int(round(a.frame_range[0])), int(round(a.frame_range[1])) + 1):
                sc.frame_set(f)
                Ds.append([np.array(arm.pose.bones[b.name].matrix.to_3x3().normalized())
                           @ np.array(b.matrix_local.to_3x3().normalized()).T for b in arm.data.bones])
                Ps.append([list(arm.pose.bones[b.name].matrix.translation) for b in arm.data.bones])
            out[ours + "_D"], out[ours + "_P"] = np.array(Ds), np.array(Ps)
        out["fps"] = sc.render.fps / sc.render.fps_base
        np.savez(path, **out)
    z = np.load(path)
    return {k: dict(fps=float(z["fps"]), D=z[k + "_D"], P=z[k + "_P"], source=REFERENCE[k]) for k in REFERENCE}


def skin(rig, mesh, D, P):
    """Linear blend skinning. D, P: arrays in rig.names order for one pose."""
    if "idx" not in mesh:   # keep the 4 strongest influences per vertex, as the exported file does
        w = mesh["weights"]
        ix = np.argsort(-w, axis=1)[:, :4]
        ww = np.take_along_axis(w, ix, 1).astype(float)
        mesh["idx"], mesh["w4"] = ix, ww / ww.sum(1, keepdims=True)
        mesh["H"] = np.array([rig.head[n] for n in rig.names])
    v, ix = mesh["verts"], mesh["idx"]
    out = np.zeros_like(v)
    for k in range(ix.shape[1]):
        b = ix[:, k]
        out += mesh["w4"][:, k, None] * (np.einsum("nij,nj->ni", D[b], v - mesh["H"][b]) + P[b])
    return out


if __name__ == "__main__":
    load_rig()
    load_reference()

"""Contact sheets. Skins the mannequin in numpy, lines the poses up in one scene and renders them with one Cycles call.

  python preview.py sheet walk [--frames 9] [--out x.png] [--ref] [--views side,q]     one clip (or its UAL counterpart)
  python preview.py compare walk --out x.png                                            ours above, UAL below
  python preview.py pose walk 12 --out x.png --views front,side,back,q                  one frame, large
"""
import argparse
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rig_cache
import rigpose
import motion

VIEWS = {"side": 90, "left": -90, "front": 0, "q": 40, "ql": -40, "back": 180, "bq": 145, "top": 0}
COL = {"L": (.12, .28, .62), "R": (.75, .28, .08), "C": (.55, .55, .57), "S": (.85, .85, .9), "H": (.35, .22, .10)}


def sword_mesh():
    """Stand-in sword in the right hand's rest frame, relative to the DEF-hand.R head. ~0.95 m, thin box blade."""
    b, e = rigpose.BLADE_REST, rigpose.EDGE_REST
    n = np.cross(b, e)
    o = rigpose.GRIP_OFFSET
    vs, fs, cs = [], [], []

    def box(b0, b1, he, hn, col, taper=1.0):
        k = len(vs)
        for bb, s in ((b0, 1), (b1, taper)):
            for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                vs.append(o + b * bb + e * he * x * s + n * hn * y)
        for q in ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            fs.append((k + q[0], k + q[1], k + q[2])); fs.append((k + q[0], k + q[2], k + q[3]))
            cs.extend([col] * 2)
    box(-.085, .06, .013, .011, "H")
    box(-.115, -.085, .02, .02, "S")
    box(.06, .08, .09, .012, "S")
    box(.08, .80, .024, .005, "S", .45)
    return np.array(vs), np.array(fs), cs


def render(rows, out, px=230, pitch_x=1.15, row_h=2.35, tilt=7, samples=10, ortho=True):
    """rows: list of rows; each row a list of (verts, tris, colour names per tri, view angle)."""
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    V, F, C = [], [], []
    off = 0
    ncol = max(len(r) for r in rows)
    for j, row in enumerate(rows):
        z0 = -(j * row_h)
        for i, (v, f, cols, ang) in enumerate(row):
            a = np.radians(ang)
            # turn the figure (faces -Y) so that the camera at -Y sees it from `ang` degrees to its right
            R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
            V.append(v @ R.T + [i * pitch_x, 0, z0]); F.append(f + off); C.extend(cols)
            off += len(v)
    V, F = np.concatenate(V), np.concatenate(F)
    me = bpy.data.meshes.new("figs")
    me.from_pydata(V.tolist(), [], F.tolist())
    names = list(COL)
    for k in names:
        m = bpy.data.materials.new(k); m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*COL[k], 1); b.inputs["Roughness"].default_value = .6
        me.materials.append(m)
    me.polygons.foreach_set("material_index", [names.index(c) for c in C])
    me.polygons.foreach_set("use_smooth", [c not in "SH" for c in C])
    sc.collection.objects.link(bpy.data.objects.new("figs", me))
    g = bpy.data.materials.new("g"); g.use_nodes = True
    g.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.33, .40, .30, 1)
    for j in range(len(rows)):
        bpy.ops.mesh.primitive_cube_add(size=1, location=((ncol - 1) * pitch_x / 2, 0, -j * row_h - .02), scale=(ncol * pitch_x, 1.7, .04))
        bpy.context.object.data.materials.append(g)
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (.80, .85, .93, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = .75
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sun.data.energy = 2.6; sun.data.angle = .08
    sun.rotation_euler = (np.radians(38), 0, np.radians(-30)); sc.collection.objects.link(sun)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    W, H = ncol * pitch_x, len(rows) * row_h
    cam.data.type = "ORTHO"; cam.data.ortho_scale = max(W, H)
    t = np.radians(tilt)
    ctr = np.array([(ncol - 1) * pitch_x / 2, 0, -(len(rows) - 1) * row_h / 2 + row_h / 2 - .18])
    cam.location = ctr + np.array([0, -np.cos(t), np.sin(t)]) * 30
    cam.rotation_euler = (np.radians(90) - t, 0, 0); cam.data.clip_end = 100
    sc.render.engine = "CYCLES"; sc.cycles.samples = samples; sc.cycles.use_denoising = False; sc.cycles.max_bounces = 3
    sc.render.threads_mode = "FIXED"; sc.render.threads = 2
    sc.render.resolution_x, sc.render.resolution_y = int(W * px), int(H * px)
    sc.view_settings.view_transform = "Standard"
    if out.endswith(".jpg"):
        sc.render.image_settings.file_format = "JPEG"; sc.render.image_settings.quality = 85
    sc.render.filepath = os.path.abspath(out)
    bpy.ops.render.render(write_still=True)


class Skinner:
    def __init__(self):
        self.rig, self.mesh = rig_cache.load_rig()
        dom = self.mesh["weights"].argmax(1)
        side = np.array(["L" if n.endswith(".L") else "R" if n.endswith(".R") else "C" for n in self.rig.names])
        self.cols = list(side[dom[self.mesh["tris"][:, 0]]])
        self.hand = self.rig.names.index("DEF-hand.R")
        self.sw = sword_mesh()

    def figure(self, D, P, view, sword=True, shift=0.0):
        v = rig_cache.skin(self.rig, self.mesh, D, P)
        f, c = self.mesh["tris"], self.cols
        if sword:
            sv, sf, sc = self.sw
            f = np.concatenate([f, sf + len(v)]); c = c + sc
            v = np.concatenate([v, sv @ D[self.hand].T + P[self.hand]])
        return (v + [0, -shift, 0], f, c, VIEWS[view])


def get(sk, name, ref=False):
    if ref:
        return rig_cache.load_reference()[name]
    return motion.sample(sk.rig, motion.CLIPS[name])


def rows_for(sk, s, frames, views, sword=True):
    return [[sk.figure(s["D"][f], s["P"][f], v, sword) for f in frames] for v in views]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["sheet", "compare", "pose"])
    ap.add_argument("clip"); ap.add_argument("frame", nargs="?", type=int, default=0)
    ap.add_argument("--frames", type=int, default=9); ap.add_argument("--range", default=None)
    ap.add_argument("--out", default="sheet.png"); ap.add_argument("--ref", action="store_true")
    ap.add_argument("--views", default="side,q"); ap.add_argument("--px", type=int, default=170)
    ap.add_argument("--no-sword", action="store_true")
    a = ap.parse_args()
    sk = Skinner(); views = a.views.split(",")
    if a.mode == "pose":
        s = get(sk, a.clip, a.ref)
        render([[sk.figure(s["D"][a.frame], s["P"][a.frame], v, not a.no_sword) for v in views]], a.out, px=a.px * 2, pitch_x=1.5)
        return
    if a.mode == "sheet":
        s = get(sk, a.clip, a.ref); n = len(s["D"]) - 1
        lo, hi = (int(x) for x in a.range.split("-")) if a.range else (0, n)
        fr = np.unique(np.round(np.linspace(lo, hi, a.frames)).astype(int))
        print("frames", fr.tolist(), "of", n, "fps", s["fps"])
        render(rows_for(sk, s, fr, views, not a.no_sword), a.out, px=a.px)
        return
    rows = []
    for ref in (False, True):
        s = get(sk, a.clip, ref); n = len(s["D"]) - 1
        fr = np.round(np.linspace(0, n, a.frames)).astype(int)
        for v in views:
            rows += rows_for(sk, s, fr, [v])
    render(rows, a.out, px=a.px)


if __name__ == "__main__":
    main()

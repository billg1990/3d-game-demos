"""Stage 2b: what stays of the MakeHuman body (face, neck, gloved hands), the CC0 eyes, and an authored beard/brows."""
import numpy as np
from geo import *

D = np.deg2rad
FRONT, LEFT, UP = np.array([0, -1.0, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0])


def decimate(p, ratio):
    """Blender's collapse decimator; keeps UVs and skin weights."""
    import bpy
    me = bpy.data.meshes.new("dec"); me.from_pydata(p.P.tolist(), [], p.faces)
    uv = me.uv_layers.new(name="UVMap"); uv.data.foreach_set("uv", np.array([c for l in p.luv for c in l], np.float32).ravel())
    ob = bpy.data.objects.new("dec", me); bpy.context.scene.collection.objects.link(ob)
    names = sorted(p.W)
    for b in names:
        g = ob.vertex_groups.new(name=b)
        for i in np.nonzero(p.W[b] > 1e-4)[0]: g.add([int(i)], float(p.W[b][i]), "REPLACE")
    m = ob.modifiers.new("d", "DECIMATE"); m.ratio = ratio; m.use_symmetry = False
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()); q = ev.to_mesh()
    P = np.array([v.co[:] for v in q.vertices]); F = [list(f.vertices) for f in q.polygons]
    L = [[tuple(q.uv_layers[0].data[i].uv) for i in f.loop_indices] for f in q.polygons]
    W = {b: np.zeros(len(P)) for b in names}
    for v in q.vertices:
        for g in v.groups: W[names[g.group]][v.index] = g.weight
    ev.to_mesh_clear(); bpy.data.objects.remove(ob); bpy.data.meshes.remove(me)
    p.P, p.faces, p.luv, p.W = P, F, L, W
    return p


def submesh(name, co, faces, uvs, keep, mat, W):
    idx = [i for i, f in enumerate(faces) if all(keep[v] for v in f)]
    used = sorted({v for i in idx for v in faces[i]}); mp = {v: j for j, v in enumerate(used)}
    p = Part(name, co[used], [[mp[v] for v in faces[i]] for i in idx], [[tuple(c) for c in uvs[i]] for i in idx], (1, 1), mat)
    p.W = {b: w[used] for b, w in W.items() if w[used].max() > 1e-3}
    return p


def head_part(H, co, W, lm, helm_end):
    gw = H["W"]; b = gw["body"] > 0
    hidden = np.zeros(len(co), bool)
    d = co - lm["center"]; r = np.linalg.norm(d, axis=1); ph = np.arccos(np.clip(d[:, 2] / np.maximum(r, 1e-9), -1, 1))
    az = np.arctan2(d[:, 0], -d[:, 1])
    e = helm_end(az)
    hidden |= ph < e - D(13)
    hidden |= gw["ears"] > 0.5
    keep = b & ((W["DEF-head"] + W["DEF-neck"]) > 0.35) & ~hidden & (co[:, 2] > 1.47)
    # only the face/scalp island of the MakeHuman UV map: drops the mouth cavity, which nobody can see
    sel = [i for i, l in enumerate(H["uvs"]) if min(c[0] for c in l) > 0.62 and min(c[1] for c in l) > 0.16]
    p = submesh("head", co, [H["faces"][i] for i in sel], [H["uvs"][i] for i in sel], keep, "skin", W)
    return decimate(p, 0.72)


def hand_part(H, co, W):
    gw = H["W"]; b = gw["body"] > 0
    h = sum(W[k] for k in W if k.endswith(".L") and any(t in k for t in ("hand", "f_", "thumb")))
    keep = b & (h > 0.03) & (co[:, 0] > 0.5)
    p = submesh("glove.L", co, H["faces"], H["uvs"], keep, "leather", W)
    # nails off, a little leather thickness
    me_n = np.zeros_like(p.P)
    for f in p.faces:
        a = p.P[f]; n = np.cross(a[1] - a[0], a[2] - a[0]) + (np.cross(a[2] - a[0], a[3] - a[0]) if len(f) == 4 else 0)
        me_n[f] += n
    nb = [set() for _ in p.P]
    for f in p.faces:
        for i in range(len(f)):
            nb[f[i]].add(f[i - 1]); nb[f[i - 1]].add(f[i])
    q = p.P.copy()
    for _ in range(3):
        q = np.array([q[i] * .5 + q[sorted(nb[i])].mean(0) * .5 for i in range(len(q))])
    p.P = q + unit(me_n) * 0.0032
    decimate(p, 0.45)
    # UV islands -> metres
    e3 = []; e2 = []
    for f, l in zip(p.faces, p.luv):
        for i in range(len(f)):
            e3.append(np.linalg.norm(p.P[f[i]] - p.P[f[i - 1]])); e2.append(np.hypot(*np.subtract(l[i], l[i - 1])))
    k = np.sum(e3) / np.sum(e2)
    U = np.array([c for l in p.luv for c in l]); lo, hi = U.min(0), U.max(0)
    p.luv = [[((c[0] - lo[0]) * k, (hi[1] - c[1]) * k) for c in l] for l in p.luv]
    p.size = tuple((hi - lo) * k); p.edge = dict(v0=-9, v1=99, u0=-9, u1=99, closed=True)
    return p


def load_obj(path):
    vt, f, ft, nv = [], [], [], 0
    for line in open(path, errors="replace"):
        s = line.split()
        if not s: continue
        if s[0] == "v": nv += 1
        elif s[0] == "vt": vt.append((float(s[1]), float(s[2])))
        elif s[0] == "f":
            a = [q.split("/") for q in s[1:]]; f.append([int(q[0]) - 1 for q in a]); ft.append([int(q[1]) - 1 for q in a])
    return nv, vt, f, ft


def eyes_part(H, co, W, folder):
    """MakeHuman 'low-poly' eyes: the .mhclo says which base-mesh helper vertex each eye vertex sits on."""
    nv, vt, f, ft = load_obj(folder / "low-poly.obj")
    ref = []; on = False
    for line in open(folder / "low-poly.mhclo", errors="replace"):
        s = line.split()
        if s[:1] == ["verts"]: on = True; continue
        if on:
            if len(s) == 1 and s[0].isdigit(): ref.append(int(s[0]))
            elif s: break
    assert len(ref) == nv, (len(ref), nv)
    p = Part("eyes", co[ref].copy(), f, [[vt[i] for i in t] for t in ft], (1, 1), "eyes")
    p.W = {"DEF-head": np.ones(nv)}
    return p


def hair_parts(body, lm):
    out = []
    lo, hi = lm["lips"]; mouth_z = (lo[2] + hi[2]) / 2; cw = hi[0]
    c = np.array([0, lm["nose"][1] + 0.085, mouth_z - 0.004]); chin = lm["chin"]
    # ---- beard: rows run from the cheek/lip line down under the jaw
    az = D(np.linspace(-98, 98, 41)); a = np.abs(np.rad2deg(az))
    up = np.interp(a, [0, 10, 17, 24, 30, 45, 62, 80, 98], [-13, -12, -5, 10, 16, 18, 26, 40, 48])   # elevation of the upper edge
    dn = np.interp(a, [0, 30, 60, 98], [-88, -84, -72, -46])
    n = 13; t = np.linspace(0, 1, n)[:, None]
    el = D(up + (dn - up) * t); AZ = np.broadcast_to(az, el.shape)
    d = np.cos(el)[..., None] * (np.cos(AZ)[..., None] * FRONT + np.sin(AZ)[..., None] * LEFT) + np.sin(el)[..., None] * UP
    r = np.array([[body.radius("head", c, v, 0.3, np.nan) for v in row] for row in d]); r = fill_nan(r)
    r = gaussian_filter1d(gaussian_filter1d(r, 1.0, axis=1, mode="nearest"), 0.8, axis=0, mode="nearest")
    front = np.exp(-(a / 34) ** 2)
    thick = (0.006 + 0.012 * front) * np.sin(np.pi * np.clip(t * 0.94 + 0.03, 0, 1)) ** 0.6 - 0.0025 * (t < 0.01) - 0.004 * (t > 0.99)
    strand = 0.0022 * np.cos(az * 24)[None, :] * np.sin(np.pi * t)
    P = c + (r + thick + strand)[..., None] * d
    # a short pointed tuft below the chin
    k = front * np.sin(np.pi * np.clip(t * 1.05, 0, 1)) ** 1.5 * ss01(0.15, 0.7, t)
    P = P + k[..., None] * np.array([0, -0.010, -0.036]) * (1 + 0.12 * np.cos(az * 24))[None, :, None]
    p = loft("beard", P, "beard", closed=False, outward=c); p.W = {"DEF-head": np.ones(len(p.P))}; p.scale = 1.6; out.append(p)
    # ---- moustache: two tapering strokes
    def stroke(name, pts, rad, mat, n=14, m=8, flat=0.6, scale=2.0):
        pts = np.array(pts, float); s = np.linspace(0, 1, len(pts)); q = np.linspace(0, 1, n)
        C = np.column_stack([np.interp(q, s, pts[:, i]) for i in range(3)]); C = gaussian_filter1d(C, 1.0, axis=0, mode="nearest")
        R = np.interp(q, np.linspace(0, 1, len(rad)), rad)
        X, Y = path_frames(C, FRONT); th = np.linspace(0, 2 * np.pi, m, endpoint=False)
        P = C[:, None] + R[:, None, None] * (np.cos(th)[None, :, None] * X[:, None] * flat + np.sin(th)[None, :, None] * Y[:, None])
        p = loft(name, P, mat); p.W = {"DEF-head": np.ones(len(p.P))}; p.scale = scale; return p
    def onface(x, z, off):
        o = np.array([x, lm["nose"][1] + 0.10, z]); return o + FRONT * (body.radius("head", o, FRONT, 0.3, 0.09) + off)
    zt = hi[2] + 0.0065
    out.append(stroke("moustache.L", [onface(0.001, zt + .001, .0015), onface(.012, zt, .003), onface(cw * .75, zt - .004, .003), onface(cw * 1.05, mouth_z - .003, .003), onface(cw * 1.18, mouth_z - .020, .004)],
                      [.004, .0078, .0080, .0062, .0015], "beard"))
    ez = lm["eye"]["L"][2]; ex = lm["eye"]["L"][0]
    out.append(stroke("brow.L", [onface(ex - .020, ez + .0145, .000), onface(ex - .006, ez + .0185, .0005), onface(ex + .010, ez + .0200, .0005), onface(ex + .024, ez + .0135, -.0005)],
                      [.0030, .0046, .0040, .0010], "beard", n=10, m=6, flat=0.55, scale=1.5))
    return out + [mirror(p) for p in out if p.name.endswith(".L")]


def ss01(a, b, x):
    return smooth(a, b, x)

#!/usr/bin/env python3
"""Route B: MPFB2/MakeHuman body + scripted armour -> warrior_b.glb on the canonical UAL skeleton. No network.

    MPFB_DIR=<dir made by setup_mpfb.py> python build_warrior_b.py --ual <AnimationLibrary_Godot_Standard.gltf> --out <dir>
"""
import argparse, hashlib, json, os, sys, time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--mpfb", default=os.environ.get("MPFB_DIR"))
ap.add_argument("--ual", required=True, help="canonical rig: Quaternius UAL glTF (CC0)")
ap.add_argument("--out", required=True)
ap.add_argument("--atlas", type=int, default=2048)
ap.add_argument("--ao-samples", type=int, default=16)
ap.add_argument("--threads", type=int, default=2)
args = ap.parse_args()
MPFB = Path(args.mpfb).resolve(); OUT = Path(args.out).resolve(); OUT.mkdir(parents=True, exist_ok=True)
os.environ["HOME"] = str(MPFB / "home")                 # private Blender config that holds the MPFB extension
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import numpy as np
import bpy
from PIL import Image
from scipy.ndimage import gaussian_filter
import body as B, outfit, face, paint

T0 = time.time()
def log(*a): print(f"[{time.time() - T0:6.1f}s]", *a, flush=True)

SKIN = MPFB / "assets/hm08-mh_system_CC0/assets/skins/middleage_caucasian_male/middleage_lightskinned_male_diffuse.png"
EYES = MPFB / "assets/hm08-mh_system_CC0/assets/eyes"


def new_mesh(name, parts, mats, uv_of):
    """Join parts into one object. mats: material name per part.mat; uv_of(part) -> per-face list of atlas UVs."""
    V, F, L, M, sharp = [], [], [], [], []
    W = {}; n = 0; tot = sum(len(p.P) for p in parts)
    slots = []
    for p in parts:
        m = mats(p)
        if m not in slots: slots.append(m)
        V.append(p.P); F += [[i + n for i in f] for f in p.faces]; L += uv_of(p); M += [slots.index(m)] * len(p.faces)
        for b, w in p.W.items():
            W.setdefault(b, np.zeros(tot))[n:n + len(p.P)] = w
        n += len(p.P)
    V = np.concatenate(V)
    me = bpy.data.meshes.new(name); me.from_pydata(V.tolist(), [], F)
    uv = me.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", np.array([c for f in L for c in f], dtype=np.float32).ravel())
    me.polygons.foreach_set("material_index", M); me.polygons.foreach_set("use_smooth", [True] * len(F))
    for m in slots: me.materials.append(m)
    me.set_sharp_from_angle(angle=np.deg2rad(48))
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    # at most 4 influences, normalised
    names = sorted(W); A = np.stack([W[b] for b in names], 1); A[A < 0.01] = 0
    o = np.argsort(-A, axis=1, kind="stable"); 
    for r in range(len(A)): A[r, o[r, 4:]] = 0
    A /= A.sum(1, keepdims=True)
    for j, b in enumerate(names):
        idx = np.nonzero(A[:, j])[0]
        if len(idx):
            g = ob.vertex_groups.new(name=b)
            for i in idx: g.add([int(i)], float(A[i, j]), "REPLACE")
    return ob


def image_material(name, base, orm=None, normal=None, rough=0.6, spec=0.5, double=True):
    m = bpy.data.materials.new(name); m.use_nodes = True; m.use_backface_culling = not double
    nt = m.node_tree; bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough; bsdf.inputs["Metallic"].default_value = 0
    def tex(path, data):
        n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(str(path)); n.image.name = Path(path).stem
        if data: n.image.colorspace_settings.name = "Non-Color"
        return n
    nt.links.new(tex(base, False).outputs["Color"], bsdf.inputs["Base Color"])
    if orm:
        s = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(tex(orm, True).outputs["Color"], s.inputs["Color"])
        nt.links.new(s.outputs["Green"], bsdf.inputs["Roughness"]); nt.links.new(s.outputs["Blue"], bsdf.inputs["Metallic"])
        g = bpy.data.node_groups.get("glTF Material Output")
        if g is None:
            g = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
            g.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
        o = nt.nodes.new("ShaderNodeGroup"); o.node_tree = g; nt.links.new(s.outputs["Red"], o.inputs["Occlusion"])
    if normal:
        nm = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(tex(normal, True).outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def bake_ao(ob, size, samples, dist):
    """Cycles AO of `ob` (everything else in the scene occludes) into a float array, row 0 = top."""
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = samples; sc.cycles.seed = 0
    sc.cycles.use_adaptive_sampling = False
    sc.render.threads_mode = "FIXED"; sc.render.threads = args.threads
    if sc.world is None: sc.world = bpy.data.worlds.new("w")
    sc.world.light_settings.distance = dist
    img = bpy.data.images.new("ao", size, size, float_buffer=True, is_data=True)
    img.pixels.foreach_set(np.full(size * size * 4, -1.0, np.float32))
    m = bpy.data.materials.new("bake"); m.use_nodes = True
    n = m.node_tree.nodes.new("ShaderNodeTexImage"); n.image = img; m.node_tree.nodes.active = n
    old = list(ob.data.materials); mi = np.zeros(len(ob.data.polygons), np.int32); ob.data.polygons.foreach_get("material_index", mi)
    ob.data.materials.clear(); ob.data.materials.append(m)
    bpy.context.view_layer.update()
    for o in sc.objects: o.select_set(False)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob
    sc.render.bake.margin = 0; sc.render.bake.use_clear = False
    bpy.ops.object.bake(type="AO", use_clear=False, margin=0)
    a = np.zeros(size * size * 4, np.float32); img.pixels.foreach_get(a)
    a = a.reshape(size, size, 4)[::-1, :, 0].copy()
    ob.data.materials.clear()
    for x in old: ob.data.materials.append(x)
    ob.data.polygons.foreach_set("material_index", mi)
    ok = a >= 0; assert ok.mean() > 0.05 and a[ok].std() > 0.01, "AO bake produced a constant image"
    # denoise + dilate over untouched texels
    w = gaussian_filter(ok.astype(float), 1.1 * size / 2048 + .4); s = gaussian_filter(np.where(ok, a, 0), 1.1 * size / 2048 + .4)
    f = np.where(w > 1e-3, s / np.maximum(w, 1e-3), np.nan)
    for sg in (3, 8, 24):
        bad = np.isnan(f)
        if not bad.any(): break
        w = gaussian_filter((~bad).astype(float), sg); s = gaussian_filter(np.where(bad, 0, f), sg)
        f = np.where(bad & (w > 1e-3), s / np.maximum(w, 1e-3), f)
    return np.clip(np.nan_to_num(f, nan=1.0), 0, 1)


def save_jpg(a, path, q):
    Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(path, quality=q, subsampling=0, optimize=True)


# --------------------------------------------------------------------------------------------- 1. body and rig
bpy.ops.wm.read_factory_settings(use_empty=True)
H = B.mpfb_human()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=args.ual)
arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
for o in list(bpy.context.scene.objects):
    if o is not arm: bpy.data.objects.remove(o)
for a in list(bpy.data.actions): bpy.data.actions.remove(a)
arm.animation_data_clear()
can = B.canonical_bones(arm)
co, W, lm, fit = B.finish_body(H, can)
dum = B.dummy(H, co, W)
log("body fitted")

# --------------------------------------------------------------------------------------------- 2. parts
parts, ex = outfit.build(dum, {k: v[0] for k, v in can.items()}, lm)
hand = face.hand_part(H, co, W)
parts += [hand, outfit.mirror(hand)] + face.hair_parts(dum, lm)
SCALE = dict(pelvis=.35, torso_mail=.55, skirt=.8, sole=.4, trouser=.7, sleeve_up=.9, sleeve_fore=.9, crest_holder=.7, cuirass=1.05,
             tabard_front=1.1, tabard_back=1.1, boot_shaft=.8, helm=1.25, crest=1.2, nasal=1.3, cowl=1.1, buckle=1.3)
for p in parts:
    p.scale *= SCALE.get(p.name.split(".")[0], 1.0)
headp = face.head_part(H, co, W, lm, ex["helm_end"])
eyep = face.eyes_part(H, co, W, EYES / "low-poly")
log("parts", len(parts), "triangles", sum(p.tris() for p in parts) + headp.tris() + eyep.tris())

# --------------------------------------------------------------------------------------------- 3. textures
N = args.atlas; own = [p for p in parts if not p.mirror_of]
ppm, rects = paint.pack([(p.size[0] * p.scale, p.size[1] * p.scale) for p in own], N, max(2, N // 512))
log(f"atlas {N}px, {ppm:.0f} px per metre, fill {sum(r[2] * r[3] for r in rects) / N / N:.2f}")
base = np.ones((N, N, 3)) * .3; rough = np.full((N, N), .8); metal = np.zeros((N, N)); nrm = np.zeros((N, N, 3)); nrm[..., 2] = 1
place = {}
for k, (p, (x, y, w, h, rot)) in enumerate(zip(own, rects)):
    d = ppm * p.scale
    shape = (w, h) if rot else (h, w)
    a, ht, ro, me = paint.tile(p.mat, p, shape, d, seed=1000 + k)
    if rot: a, ht, ro, me = a.transpose(1, 0, 2), ht.T, ro.T, me.T
    n = paint.normal_from_height(ht, d)
    g = max(1, N // 1024)                                               # bleed into the gutter
    pad = lambda q: np.pad(q, ((g, g), (g, g)) + ((0, 0),) * (q.ndim - 2), mode="edge")
    s = np.s_[y - g:y + h + g, x - g:x + w + g]
    base[s], rough[s], metal[s], nrm[s] = pad(a), pad(np.broadcast_to(ro, ht.shape)), pad(np.broadcast_to(me, ht.shape)), pad(n)
    place[p.name] = (x, y, rot, d)

def atlas_uv(p):
    x, y, rot, d = place[p.mirror_of or p.name]
    out = []
    for f in p.luv:
        out.append([((x + (v if rot else u) * d) / N, 1 - (y + (u if rot else v) * d) / N) for u, v in f])
    return out

# skin: crop MakeHuman's 2048 px map to the face, 1024 px
U = np.array([c for f in headp.luv for c in f]); lo, hi = U.min(0) - .004, U.max(0) + .004
size = max(hi - lo); lo = (lo + hi) / 2 - size / 2
src = Image.open(SKIN).convert("RGB"); sw = src.width
SK = 1024 if N >= 2048 else 512
box = (lo[0] * sw, (1 - lo[1] - size) * sw, (lo[0] + size) * sw, (1 - lo[1]) * sw)
skin = np.asarray(src.transform((SK, SK), Image.EXTENT, box, Image.BICUBIC), float) / 255
from PIL import ImageDraw                                 # keep only texels the head uses; everything else becomes flat skin tone
mask = Image.new("L", (SK, SK), 0); dr = ImageDraw.Draw(mask)
for f in headp.luv: dr.polygon([((c[0] - lo[0]) / size * SK, (1 - (c[1] - lo[1]) / size) * SK) for c in f], fill=255)
mk = np.clip(gaussian_filter(np.asarray(mask, float) / 255, 3) * 8, 0, 1)[..., None]
skin = skin * mk + np.array([.80, .62, .50]) * (1 - mk)
skin_uv = lambda p: [[tuple((np.array(c) - lo) / size) for c in f] for f in p.luv]

tmp = OUT / "textures"; tmp.mkdir(exist_ok=True)
stub = {k: bpy.data.materials.new("stub_" + k) for k in ("gear", "skin", "eyes")}
ob_own = new_mesh("own", own, lambda p: stub["gear"], atlas_uv)
ob_mir = new_mesh("mir", [p for p in parts if p.mirror_of], lambda p: stub["gear"], atlas_uv)
ob_head = new_mesh("headonly", [headp], lambda p: stub["skin"], skin_uv)
ob_eyes = new_mesh("eyesonly", [eyep], lambda p: stub["eyes"], lambda p: [[tuple(c) for c in f] for f in p.luv])
up2 = lambda q: np.asarray(Image.fromarray(q.astype(np.float32)).resize((q.shape[1] * 2, q.shape[0] * 2), Image.BILINEAR), float)
ao = up2(bake_ao(ob_own, N // 2, args.ao_samples, 0.35)); log("AO baked: gear")          # AO is smooth: half size is enough
ao_s = up2(bake_ao(ob_head, SK // 2, args.ao_samples, 0.12)); log("AO baked: skin")
for o in (ob_own, ob_mir, ob_head, ob_eyes): bpy.data.objects.remove(o)

cav = np.clip(ao, 0, 1)
dirt = np.clip(1 - cav, 0, 1)[..., None]
base = base * (1 - .62 * dirt ** 1.2) * (1 - dirt * np.array([0, .03, .06]))
rough = np.clip(rough + .22 * dirt[..., 0], .05, 1)
save_jpg(base, tmp / "gear_basecolor.jpg", 88)
save_jpg(np.stack([.35 + .65 * cav, rough, metal], -1), tmp / "gear_orm.jpg", 85)
save_jpg(nrm * .5 + .5, tmp / "gear_normal.jpg", 88)
# stylise the skin: calmer pores, warmer, AO multiplied in
soft = np.stack([gaussian_filter(skin[..., i], 1.2 * SK / 1024) for i in range(3)], -1)
sk = soft * np.array([1.0, .93, .86]); sk = sk * (1 - .55 * (1 - ao_s[..., None]) * np.array([.75, 1.0, 1.05]))
save_jpg(sk, tmp / "skin_basecolor.jpg", 90)
eye = Image.open(next((EYES / "materials").glob("brown_eye.png"))).convert("RGB").resize((256, 256), Image.LANCZOS)
eye.save(tmp / "eyes_basecolor.jpg", quality=92, subsampling=0)
log("textures written")

# --------------------------------------------------------------------------------------------- 4. final mesh, rig, export
M = dict(gear=image_material("warrior_gear", tmp / "gear_basecolor.jpg", tmp / "gear_orm.jpg", tmp / "gear_normal.jpg"),
         skin=image_material("warrior_skin", tmp / "skin_basecolor.jpg", rough=.62, double=False),
         eyes=image_material("warrior_eyes", tmp / "eyes_basecolor.jpg", rough=.18, double=False))
key = lambda p: p.mat if p.mat in ("skin", "eyes") else "gear"
uvf = lambda p: atlas_uv(p) if key(p) == "gear" else skin_uv(p) if key(p) == "skin" else [[tuple(c) for c in f] for f in p.luv]
ob = new_mesh("warrior_b", parts + [headp, eyep], lambda p: M[key(p)], uvf)
for m in list(bpy.data.materials):
    if m.name.startswith(("stub_", "bake")) or m.users == 0: bpy.data.materials.remove(m)
ob.parent = arm
mod = ob.modifiers.new("Armature", "ARMATURE"); mod.object = arm
arm.name = "Rig"
bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); arm.select_set(True)
glb = OUT / "warrior_b.glb"
bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_animations=False, export_yup=True,
                          export_apply=False, export_skins=True, export_influence_nb=4, export_tangents=False,
                          export_image_format="AUTO", export_draco_mesh_compression_enable=False, export_def_bones=False,
                          export_extras=False, export_rest_position_armature=True)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "warrior_b.blend"), compress=True)
per = {}
for p in parts + [headp, eyep]: per[p.name] = per.get(p.name, 0) + p.tris()
rep = dict(sha256=hashlib.sha256(glb.read_bytes()).hexdigest(), bytes=glb.stat().st_size, seconds=round(time.time() - T0, 1),
           triangles=dict(total=sum(p.tris() for p in parts) + headp.tris() + eyep.tris(), makehuman_head=headp.tris(),
                          makehuman_hands=2 * hand.tris(), makehuman_eyes=eyep.tris()),
           px_per_metre=round(ppm), triangles_per_part=per, macro=B.MACRO, targets=B.TARGETS,
           joint_lengths_mpfb_vs_canonical={k: [round(float(x), 4) for x in v] for k, v in fit.items() if k.endswith(".L")})
rep["triangles"]["authored"] = rep["triangles"]["total"] - sum(v for k, v in rep["triangles"].items() if k != "total")
(OUT / "build_report.json").write_text(json.dumps(rep, indent=1))
log("done", rep["sha256"][:16], rep["bytes"], rep["triangles"])

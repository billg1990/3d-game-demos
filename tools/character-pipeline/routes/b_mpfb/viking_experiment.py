#!/usr/bin/env python3
"""Side experiment: the same MakeHuman body dressed by MPFB's clothes loader with an off-the-shelf CC0 pack
(hm08-RP_Viking_set_CC0). Render only; nothing from this script is shipped.

    MPFB_DIR=<dir> python viking_experiment.py out.jpg        (needs setup_mpfb.py --with-viking)
"""
import math, os, subprocess, sys, time
from pathlib import Path
MPFB = Path(os.environ["MPFB_DIR"]).resolve(); os.environ["HOME"] = str(MPFB / "home")
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.dont_write_bytecode = True
import bpy
from mathutils import Vector
import body as B

out = Path(sys.argv[1]).resolve()
V = MPFB / "assets/hm08-RP_Viking_set_CC0/assets"; S = MPFB / "assets/hm08-mh_system_CC0/assets"
bpy.ops.wm.read_factory_settings(use_empty=True)
import addon_utils
addon_utils.enable("bl_ext.user_default.mpfb", default_set=True, persistent=True)
HS = B._dyn("mpfb.services.humanservice", "HumanService"); TS = B._dyn("mpfb.services.targetservice", "TargetService")
LS = B._dyn("mpfb.services.locationservice", "LocationService"); HOP = B._dyn("mpfb.entities.objectproperties", "HumanObjectProperties")
bm = HS.create_human()
for k, v in B.MACRO.items(): HOP.set_value(k, v, entity_reference=bm)
TS.reapply_macro_details(bm)
for name, w in B.TARGETS.items():
    folder, t = name.split("/")
    for n in ([t.replace("*-", "l-"), t.replace("*-", "r-")] if "*" in t else [t]):
        TS.load_target(bm, os.path.join(LS.get_mpfb_data("targets"), folder, n + ".target.gz"), weight=w)
t0 = time.time()
HS.set_character_skin(str(S / "skins/middleage_caucasian_male/middleage_caucasian_male.mhmat"), bm, skin_type="MAKESKIN")
for rel, kind in [("clothes/tunic_viking/tunicviking.mhclo", "Clothes"), ("clothes/pants_viking/pantsviking.mhclo", "Clothes"),
                  ("clothes/boots_viking/bootsviking.mhclo", "Clothes"), ("clothes/beard_viking/beardviking.mhclo", "Clothes"),
                  ("clothes/moustache_viking/moustacheviking.mhclo", "Clothes"), ("hair/scalp_viking/scalpviking.mhclo", "Hair"),
                  ("eyebrows/eyebrows_vkg/eyebrowvkg.mhclo", "Eyebrows")]:
    try:
        HS.add_mhclo_asset(str(V / rel), bm, asset_type=kind, material_type="MAKESKIN")
    except Exception as e:
        print("FAILED", rel, repr(e))
HS.add_mhclo_asset(str(S / "eyes/low-poly/low-poly.mhclo"), bm, asset_type="Eyes", material_type="MAKESKIN")
print("dressed in", round(time.time() - t0, 1), "s:", [(o.name, len(o.data.polygons)) for o in bpy.context.scene.objects if o.type == "MESH"])

sc = bpy.context.scene
sc.render.engine = "CYCLES"; sc.cycles.samples = 16; sc.cycles.use_denoising = False; sc.cycles.transparent_max_bounces = 16
sc.render.threads_mode = "FIXED"; sc.render.threads = 2; sc.render.resolution_x, sc.render.resolution_y = 420, 640
sc.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (.72, .8, .92, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .7
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sun.data.energy = 3.2; sun.rotation_euler = (math.radians(50), 0, math.radians(-35)); sc.collection.objects.link(sun)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 60
fs = []
for i, (z, az, dist) in enumerate([(.95, 0, 4.0), (.95, 40, 4.0), (.95, 180, 4.0), (1.70, 25, 1.2)]):
    t = Vector((0, 0, z)); a = math.radians(az); cam.location = t + Vector((math.sin(a), -math.cos(a), .08)) * dist
    cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
    f = f"{out}.{i}.png"; sc.render.filepath = f; bpy.ops.render.render(write_still=True); fs.append(f)
subprocess.run(["convert", *fs, "+append", "-quality", "85", str(out)], check=True)
for f in fs: os.remove(f)

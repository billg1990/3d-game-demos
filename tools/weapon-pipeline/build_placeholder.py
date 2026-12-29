"""DEPRECATED - not used by anything. The manager's first probe (blockout + three crude clips). `build.py` replaced it;
kept only because it could not be removed in the session that made it. Safe to delete."""
import json, math, sys
from pathlib import Path
import bpy
from mathutils import Quaternion, Vector
sys.path.insert(0, str(Path(__file__).parent))
import rifle_spec as S
import blockout

out = Path(sys.argv[1])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = S.FPS
N = blockout.build()

def ease(t):
    return t * t * (3 - 2 * t)

def qx(deg):
    return Quaternion((1, 0, 0), math.radians(deg))

mag_axis = Quaternion((1, 0, 0), math.radians(-S.MAG_RAKE_DEG)) @ Vector((0, 0, -1))
REST = {k: (Vector(N[k].location), Quaternion((1, 0, 0, 0))) for k in S.ANIMATED_NODES}

def pose_idle(t):
    return {S.BODY: (Vector((0, 0, 0.0012 * math.sin(2 * math.pi * t / 4.0))), qx(0.25 * math.sin(2 * math.pi * t / 4.0)))}

def pose_fire(t):
    k = math.exp(-t / 0.035) * min(t / 0.012, 1.0)
    cyc = max(0.0, 1 - abs(t - 0.045) / 0.04)
    return {S.BODY: (Vector((0, -0.022 * k, 0.004 * k)), qx(2.2 * k)),
            S.BOLT: (Vector((0, -S.BOLT_TRAVEL * cyc, 0)), qx(0)),
            S.CHARGING_HANDLE: (Vector((0, -S.HANDLE_TRAVEL * cyc, 0)), qx(0)),
            S.TRIGGER: (Vector(), qx(S.TRIGGER_PULL_DEG * max(0.0, 1 - t / 0.09)))}

def seg(t, a, b):
    return ease(min(max((t - a) / (b - a), 0.0), 1.0))

EVENTS = {"mag_out": 0.45, "mag_in": 1.35, "charge": 1.80, "ready": 2.20}
def pose_reload(t):
    tilt = seg(t, 0.0, 0.3) - seg(t, 1.95, 2.25)
    out_ = seg(t, 0.35, 0.75) - seg(t, 1.0, 1.4)
    rack = seg(t, 1.65, 1.82) - seg(t, 1.85, 1.93)
    return {S.BODY: (Vector((-0.035 * tilt, -0.02 * tilt, 0.075 * tilt)), qx(16 * tilt) @ Quaternion((0, 1, 0), math.radians(38 * tilt))),
            S.MAGAZINE: (mag_axis * 0.42 * out_, qx(-14 * out_)),
            S.BOLT: (Vector((0, -S.BOLT_TRAVEL * rack, 0)), qx(0)),
            S.CHARGING_HANDLE: (Vector((0, -S.HANDLE_TRAVEL * rack, 0)), qx(0))}

CLIPS = {S.CLIP_IDLE: (4.0, pose_idle), S.CLIP_FIRE: (0.25, pose_fire), S.CLIP_RELOAD: (2.3, pose_reload)}
for name, (duration, fn) in CLIPS.items():
    frames = round(duration * S.FPS)
    for node in S.ANIMATED_NODES:
        obj = N[node]
        obj.animation_data_create()
        action = bpy.data.actions.new(f"{name}__{node}")
        obj.animation_data.action = action
        for f in range(frames + 1):
            dloc, dq = fn(f / S.FPS).get(node, (Vector(), Quaternion((1, 0, 0, 0))))
            obj.location = REST[node][0] + dloc
            obj.rotation_quaternion = dq
            obj.keyframe_insert("location", frame=f)
            obj.keyframe_insert("rotation_quaternion", frame=f)
        slot = obj.animation_data.action_slot
        obj.animation_data.action = None
        track = obj.animation_data.nla_tracks.new()
        track.name = name
        strip = track.strips.new(name, 0, action)
        strip.action_slot = slot
        track.mute = True
        obj.location, obj.rotation_quaternion = REST[node][0], (1, 0, 0, 0)

out.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_yup=True, export_apply=True,
    export_animations=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True,
    export_optimize_animation_size=False, export_tangents=False, export_cameras=False, export_lights=False,
    export_draco_mesh_compression_enable=False, export_extras=False)
meta = {
    "placeholder": True, "name": S.NAME,
    "axes": {"forward": "-Z", "up": "+Y", "right": "+X", "units": "metres", "origin": "top of the pistol grip, centre plane"},
    "nodes": {"root": S.ROOT, "animated": list(S.ANIMATED_NODES), "empties": list(S.EMPTIES)},
    "clips": {S.CLIP_IDLE: {"duration": 4.0, "loop": True},
              S.CLIP_FIRE: {"duration": 0.25, "loop": False, "events": {"shot": 0.0, "eject": 0.05}},
              S.CLIP_RELOAD: {"duration": 2.3, "loop": False, "events": EVENTS}},
    "viewModel": {"position": list(S.VIEW_POSITION_GLTF), "rotationEulerXYZDeg": list(S.VIEW_ROTATION_DEG_GLTF),
                  "fovDeg": S.VIEW_FOV_DEG, "near": S.VIEW_NEAR},
    "ejectDirection": [S.EJECT_DIR[0], S.EJECT_DIR[2], -S.EJECT_DIR[1]],
    "hands": False,
}
out.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2) + "\n")
print("wrote", out, out.stat().st_size)

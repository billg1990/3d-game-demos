"""Shared helpers for the route C converters (Blender 5.3 as a Python module).

The converters never edit source animation curves. They play the source clip, read the pose of every bone at 30 fps and
write a clean new action (rotations everywhere, translations only where asked, no scale). That one step makes bone removal,
renaming, trimming and rescaling safe, whatever the source file looked like.
"""
import hashlib, json, math, struct
import bpy
from mathutils import Matrix, Quaternion, Vector

FPS = 30


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = FPS      # before any import: the glTF importer converts seconds to frames with it


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def import_glb(path):
    """-> (armature, meshes, {clip name: action}); drops the importer's stray 'Icosphere' bone shape."""
    objs, acts = set(bpy.data.objects), set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in objs]
    for o in [o for o in new if o.name.startswith("Icosphere")]:
        new.remove(o); bpy.data.objects.remove(o)
    arm = next((o for o in new if o.type == "ARMATURE"), None)
    if arm and arm.animation_data:
        for t in list(arm.animation_data.nla_tracks):
            arm.animation_data.nla_tracks.remove(t)
        arm.animation_data.action = None
    clips = {}
    for a in bpy.data.actions:
        if a not in acts:
            clips[a.name[:-4] if a.name[-4:-3] == "." and a.name[-3:].isdigit() else a.name] = a
    return arm, [o for o in new if o.type == "MESH"], clips


def clear_pose(arm):
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix()
    bpy.context.view_layer.update()


def sample(arm, action, t0=0.0, t1=None, absolute=False):
    """-> list of {bone: basis matrix}, one per 1/30 s from t0 to t1 inclusive (seconds of the source clip).

    basis = pose relative to the bone's own rest (what Blender keys). absolute=True returns the parent-relative
    matrix instead (what a glTF track stores), for transfers between rigs with different rest poses.
    """
    ad = arm.animation_data_create(); ad.action = action; ad.action_slot = action.slots[0]
    end = action.frame_range[1] / FPS if t1 is None else t1
    n = max(1, round((end - t0) * FPS)); out = []
    for i in range(n + 1):
        f = t0 * FPS + i
        bpy.context.scene.frame_set(math.floor(f), subframe=f - math.floor(f))
        fr = {}
        for pb in arm.pose.bones:
            m = pb.matrix_basis.copy()
            if absolute:
                r = pb.bone.matrix_local
                m = (pb.parent.bone.matrix_local.inverted() @ r if pb.parent else r) @ m
            fr[pb.name] = m
        out.append(fr)
    clear_pose(arm)
    return out


def write_clip(arm, name, frames, bones, loc_bones=(), scale=1.0):
    """Key basis matrices as a new action on its own NLA track (the exporter turns each track into one glTF clip)."""
    act = bpy.data.actions.new(name)
    ad = arm.animation_data_create(); ad.action = act
    n = len(frames)

    def curve(path, i, vals, group):
        fc = act.fcurve_ensure_for_datablock(arm, path, index=i, group_name=group)
        fc.keyframe_points.add(n)
        fc.keyframe_points.foreach_set("co", [c for k in range(n) for c in (k, vals[k])])
        fc.keyframe_points.foreach_set("interpolation", [1] * n)      # 1 = LINEAR
        fc.update()

    for b in bones:
        q, prev = [], None
        for fr in frames:
            r = fr[b].to_quaternion() if b in fr else Quaternion()
            if prev is not None and prev.dot(r) < 0:
                r = -r
            q.append(r); prev = r
        arm.pose.bones[b].rotation_mode = "QUATERNION"
        for i in range(4):
            curve(f'pose.bones["{b}"].rotation_quaternion', i, [v[i] for v in q], b)
        if b in loc_bones:
            for i in range(3):
                curve(f'pose.bones["{b}"].location', i, [fr[b].translation[i] * scale for fr in frames], b)
    slot = ad.action_slot or act.slots[0]
    ad.action = None
    tr = ad.nla_tracks.new(); tr.name = name
    st = tr.strips.new(name, 0, act); st.name = name; st.action_slot = slot
    return act


def rigid_skin(mesh_obj, arm, bone):
    """Turn a bone-parented accessory into a skinned one: bake its rest transform, weight it 100% to the bone."""
    pb = arm.data.bones[bone]
    # importer: object is parented to the bone TAIL, so matrix_world in rest pose is what we want
    mw = arm.matrix_world.inverted() @ mesh_obj.matrix_world
    mesh_obj.parent = None
    mesh_obj.data.transform(mw); mesh_obj.matrix_world = arm.matrix_world.copy()
    mesh_obj.vertex_groups.clear()
    mesh_obj.vertex_groups.new(name=pb.name).add(range(len(mesh_obj.data.vertices)), 1.0, "REPLACE")


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = objs[0]; o.name = name; o.data.name = name
    return o


def bind(mesh, arm):
    for m in list(mesh.modifiers):
        mesh.modifiers.remove(m)
    mesh.parent = arm; mesh.matrix_parent_inverse = Matrix(); mesh.matrix_basis = Matrix()
    md = mesh.modifiers.new("Armature", "ARMATURE"); md.object = arm


def add_bone(arm, name, parent, matrix, length=0.12):
    """Non-deforming bone whose local axes are the columns of `matrix` (armature space)."""
    edit(arm)
    eb = arm.data.edit_bones.new(name)
    eb.head = (0, 0, 0); eb.tail = (0, length, 0)
    eb.matrix = matrix; eb.length = length
    eb.parent = arm.data.edit_bones[parent]; eb.use_connect = False; eb.use_deform = False
    bpy.ops.object.mode_set(mode="OBJECT")


def edit(arm):
    bpy.ops.object.select_all(action="DESELECT")
    arm.hide_set(False); arm.select_set(True); bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")


def export(path, objs, animations=True, image_format="AUTO"):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.hide_set(False); o.select_set(True)
    sc = bpy.context.scene; sc.frame_set(0)
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
        export_animations=animations, export_animation_mode="NLA_TRACKS", export_force_sampling=True,
        export_optimize_animation_size=False, export_skins=True, export_influence_nb=4, export_all_influences=False,
        export_morph=False, export_cameras=False, export_lights=False, export_image_format=image_format, export_jpeg_quality=88,
        export_draco_mesh_compression_enable=False)


# ---- GLB post-processing --------------------------------------------------------------------------------------------

def read_glb(path):
    d = open(path, "rb").read(); n = struct.unpack("<I", d[12:16])[0]
    return json.loads(d[20:20 + n]), d[20 + n + 8:]


def tidy_glb(path, loc_nodes, generator_note):
    """Keep rotation tracks for every bone, translation tracks only for `loc_nodes`, no scale tracks; drop unused data."""
    g, blob = read_glb(path)
    for a in g.get("animations", []):
        a["channels"] = [c for c in a["channels"] if c["target"]["path"] == "rotation" or
                         (c["target"]["path"] == "translation" and g["nodes"][c["target"]["node"]]["name"] in loc_nodes)]
        remap, samplers = {}, []
        for c in a["channels"]:
            if c["sampler"] not in remap:
                remap[c["sampler"]] = len(samplers); samplers.append(a["samplers"][c["sampler"]])
            c["sampler"] = remap[c["sampler"]]
        a["samplers"] = samplers
    used = set()
    for m in g.get("meshes", []):
        for p in m["primitives"]:
            used |= set(p["attributes"].values()) | ({p["indices"]} if "indices" in p else set())
    for s in g.get("skins", []):
        used.add(s["inverseBindMatrices"])
    for a in g.get("animations", []):
        for s in a["samplers"]:
            used |= {s["input"], s["output"]}
    amap, acc = {}, []
    for i, a in enumerate(g["accessors"]):
        if i in used:
            amap[i] = len(acc); acc.append(a)
    g["accessors"] = acc
    for m in g.get("meshes", []):
        for p in m["primitives"]:
            p["attributes"] = {k: amap[v] for k, v in p["attributes"].items()}
            if "indices" in p: p["indices"] = amap[p["indices"]]
    for s in g.get("skins", []):
        s["inverseBindMatrices"] = amap[s["inverseBindMatrices"]]
    for a in g.get("animations", []):
        for s in a["samplers"]:
            s["input"], s["output"] = amap[s["input"]], amap[s["output"]]
    vmap, views, out = {}, [], bytearray()
    for holder in g["accessors"] + g.get("images", []):
        v = holder.get("bufferView")
        if v is None: continue
        if v not in vmap:
            bv = dict(g["bufferViews"][v]); o = bv.get("byteOffset", 0)
            while len(out) % 4: out.append(0)
            bv["byteOffset"] = len(out); out += blob[o:o + bv["byteLength"]]
            vmap[v] = len(views); views.append(bv)
        holder["bufferView"] = vmap[v]
    while len(out) % 4: out.append(0)
    g["bufferViews"] = views; g["buffers"] = [{"byteLength": len(out)}]
    g["asset"]["copyright"] = generator_note
    js = json.dumps(g, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(out)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(out), 0x004E4942) + out)


def report(path):
    g, _ = read_glb(path); acc = g["accessors"]
    tris = sum(acc[p["indices"]]["count"] // 3 for m in g.get("meshes", []) for p in m["primitives"])
    import os
    print(f"{os.path.basename(path)}: {os.path.getsize(path)/1e6:.2f} MB, {tris} triangles, "
          f"{sum(len(m['primitives']) for m in g.get('meshes', []))} surfaces, "
          f"{len(g['skins'][0]['joints']) if g.get('skins') else 0} joints, extensions {g.get('extensionsUsed')}")
    for a in g.get("animations", []):
        paths = {}
        for c in a["channels"]: paths[c["target"]["path"]] = paths.get(c["target"]["path"], 0) + 1
        print(f"   {a['name']:<11} {max(acc[s['input']]['max'][0] for s in a['samplers']):.3f} s  {paths}")

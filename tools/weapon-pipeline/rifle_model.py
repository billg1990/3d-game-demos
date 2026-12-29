"""The detailed FR-27 Kestrel: geometry, one baked texture atlas, glTF node hierarchy, export.

    build(work_dir, texture_size, quality) -> {node name: object}     same contract as blockout.build()
    export_glb(path, animations)                                      export with the right settings

Pipeline (one module per step in `model/`, explained in `model/README.md`):
    parts.py   closed, bevelled solids per part, tagged with node and surface
    layout.py  one UV layout for all parts, sharpest where the first-person camera comes closest
    atlas.py   all parts as one mesh -> layout -> Cycles bakes of GEOMETRY masks only
               (normal, occlusion, position, facing, part ids) and the distance to convex edges
    paint.py   the look, in numpy, from those masks: base colour, ORM, fine normal detail, lens
Baking masks once and painting in numpy (the Substance Painter idea) makes a change of the look a
matter of a minute or two; the bake is cached under `work_dir` and keyed by the mesh.

Qualities: "clay" (no textures), "draft" (few bake samples), "final".
"""
import bpy                                           # first: it provides bmesh and mathutils
import bmesh
from mathutils import Vector

import rifle_spec as S
from model import atlas, paint, parts

NODE_PIVOTS = {S.BODY: (0.0, 0.0, 0.0), S.MAGAZINE: S.MAG_ORIGIN, S.BOLT: S.BOLT_ORIGIN, S.CHARGING_HANDLE: S.HANDLE_ORIGIN,
               S.TRIGGER: S.TRIGGER_PIVOT, S.SELECTOR: S.SELECTOR_ORIGIN}
EMPTY_POSITIONS = {S.MUZZLE: S.MUZZLE_POS, S.EJECT: S.EJECT_POS, S.AIM: S.AIM_POS}


def build(work_dir, texture_size=2048, quality="final"):
    """Build the rifle into the CURRENT (empty) scene and return {node name: object}."""
    made = parts.build_parts()
    glass = next(p.obj for p in made if p.node == parts.GLASS)
    whole = atlas.join([p for p in made if p.node != parts.GLASS], paint.SURFACE_INDEX)
    print("buried triangles removed:", atlas.cull(whole))
    if quality == "clay":
        material = _plain_material("clay", (0.10, 0.105, 0.11), 0.0, 0.5)
    else:
        print("atlas:", atlas.unwrap(whole, work_dir))
        maps = atlas.bake(whole, work_dir, texture_size, quality)
        material = _atlas_material(paint.paint(maps, work_dir))

    root = _node(S.ROOT, None, None, (0, 0, 0))
    nodes = {S.ROOT: root}
    for index, name in enumerate(atlas.NODES):
        mesh = _submesh(whole.data, index, name, NODE_PIVOTS[name])
        mesh.materials.append(material)
        nodes[name] = _node(name, mesh, root if name == S.BODY else nodes[S.BODY], NODE_PIVOTS[name])
    bpy.data.objects.remove(whole)
    for name, position in EMPTY_POSITIONS.items():
        nodes[name] = _node(name, None, nodes[S.BODY], position)
    lens = glass.data
    lens.materials.append(_glass_material(paint.paint_lens(work_dir)))
    bpy.data.objects.remove(glass)
    nodes[parts.GLASS] = _node(parts.GLASS, lens, nodes[S.BODY], (0, 0, 0))
    bpy.context.view_layer.update()
    return nodes


def _node(name, mesh, parent, location):
    obj = bpy.data.objects.new(name, mesh)
    obj.name = name
    bpy.context.scene.collection.objects.link(obj)
    obj.parent, obj.location, obj.rotation_mode = parent, location, "QUATERNION"
    return obj


def _submesh(whole, node_index, name, pivot):
    """The faces of one node, moved so that the pivot is the origin."""
    bm = bmesh.new()
    bm.from_mesh(whole)
    layer = bm.faces.layers.int[atlas.NODE_ATTRIBUTE]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f[layer] != node_index], context="FACES")
    for vert in bm.verts:
        vert.co -= Vector(pivot)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    atlas.restore_normals(mesh)
    for attribute in (*atlas.FACE_ATTRIBUTES, atlas.NORMAL_ATTRIBUTE):
        mesh.attributes.remove(mesh.attributes[attribute])
    return mesh


# ------------------------------------------------------------------- materials


def _principled(name):
    material = bpy.data.materials.new(name)
    material.use_backface_culling = True             # exported as doubleSided = false
    nodes = material.node_tree.nodes
    return material, nodes, material.node_tree.links, next(n for n in nodes if n.type == "BSDF_PRINCIPLED")


def _plain_material(name, color, metallic, roughness):
    material, _, _, bsdf = _principled(name)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value, bsdf.inputs["Roughness"].default_value = metallic, roughness
    return material


def _glass_material(image_path):
    """Coated lens: colour and alpha from a small image, plain alpha blending. Not
    KHR_materials_transmission, which would cost Three.js an extra render of the whole scene."""
    material, nodes, links, bsdf = _principled("optic_glass")
    material.use_backface_culling = False
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = bpy.data.images.load(str(image_path))
    links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(texture.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Metallic"].default_value, bsdf.inputs["Roughness"].default_value = 0.0, 0.05
    return material


def _atlas_material(images):
    """One opaque material for every mesh node; occlusion, roughness and metallic share one image."""
    material, nodes, links, bsdf = _principled("rifle")
    textures = {}
    for key in ("color", "normal", "orm"):
        node = nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(str(images[key]))
        node.image.colorspace_settings.name = "sRGB" if key == "color" else "Non-Color"
        textures[key] = node
    links.new(textures["color"].outputs["Color"], bsdf.inputs["Base Color"])
    normal_map = nodes.new("ShaderNodeNormalMap")
    links.new(textures["normal"].outputs["Color"], normal_map.inputs["Color"])
    links.new(normal_map.outputs["Normal"], bsdf.inputs["Normal"])
    split = nodes.new("ShaderNodeSeparateColor")
    links.new(textures["orm"].outputs["Color"], split.inputs["Color"])
    links.new(split.outputs["Green"], bsdf.inputs["Roughness"])
    links.new(split.outputs["Blue"], bsdf.inputs["Metallic"])
    group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")     # the exporter's hook for occlusion
    group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    holder = nodes.new("ShaderNodeGroup")
    holder.node_tree = group
    links.new(split.outputs["Red"], holder.inputs["Occlusion"])
    return material


# ---------------------------------------------------------------------- export


def export_glb(path, animations=False):
    """Export the current scene: uncompressed GLB, textures as authored.

    No tangents: Three.js derives them in the shader, the picture was the same with and without them
    (6 of 1.4 million pixels differed by more than 4 %), and they would cost 0.55 MB.

    With animations=True the NLA tracks become glTF animations, one per track name."""
    options = {}
    if animations:
        options = dict(export_animation_mode="NLA_TRACKS", export_force_sampling=True, export_optimize_animation_size=False)
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", export_yup=True, export_apply=True, export_animations=animations,
        export_normals=True, export_texcoords=True, export_tangents=False, export_materials="EXPORT", export_image_format="AUTO",
        export_cameras=False, export_lights=False, export_extras=False, export_skins=False, export_morph=False,
        export_draco_mesh_compression_enable=False, export_meshopt_compression_enable=False, **options)

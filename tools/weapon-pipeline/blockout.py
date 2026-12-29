"""Blockout rifle: boxes at the dimensions of rifle_spec.py, with the contract's node hierarchy.

Used as a stand-in model while the detailed model is built, and as the placeholder asset for the game.
    build() -> {node name: bpy object}
"""
import math
import bmesh
import bpy
from mathutils import Matrix, Vector
import rifle_spec as S


def _mesh_obj(name, parts, color, parent, origin=(0, 0, 0)):
    """parts: list of (size xyz, centre xyz in BODY space[, rotation matrix])."""
    bm = bmesh.new()
    for part in parts:
        size, centre = part[0], Vector(part[1]) - Vector(origin)
        rot = part[2] if len(part) > 2 else Matrix.Identity(4)
        made = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        for v in made:
            v.co = centre + (rot @ Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2])))
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mat = bpy.data.materials.new(name + "_mat")
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Metallic"].default_value = 0.6
    bsdf.inputs["Roughness"].default_value = 0.5
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent, obj.location, obj.rotation_mode = parent, origin, "QUATERNION"
    return obj


def _empty(name, location, parent):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent, obj.location, obj.rotation_mode = parent, location, "QUATERNION"
    return obj


def _span(lo_hi):
    return lo_hi[1] - lo_hi[0], (lo_hi[0] + lo_hi[1]) / 2


def _magwell_walls(wall=0.004):
    """Four walls below the receiver, so that a well without its magazine reads as an open pocket."""
    (y0, y1), z0, z1 = S.MAGWELL_Y, S.MAGWELL_MOUTH_Z, S.LOWER_Z[0]
    depth, z = z1 - z0, (z0 + z1) / 2
    half = S.MAG_SECTION[0] / 2 + 0.001
    sides = [((wall, y1 - y0 + 2 * wall, depth), (sign * (half + wall / 2), (y0 + y1) / 2, z)) for sign in (-1, 1)]
    ends = [((2 * half, wall, depth), (0, y, z)) for y in (y0 - wall / 2, y1 + wall / 2)]
    return sides + ends


def build():
    root = _empty(S.ROOT, (0, 0, 0), None)
    ry, rc = _span(S.RECEIVER_Y)
    rz, rzc = _span((S.LOWER_Z[0], S.UPPER_Z[1]))
    hy, hc = _span(S.HANDGUARD_Y)
    hz, hzc = _span(S.HANDGUARD_Z)
    ly, lc = _span(S.RAIL_Y)
    lz, lzc = _span(S.RAIL_Z)
    sy, scy = _span(S.STOCK_Y)
    sz, szc = _span(S.STOCK_Z)
    my, mc = _span(S.MUZZLE_DEVICE_Y)
    oy, oc = _span(S.OPTIC_Y)
    # a positive rotation about +X swings the lower end FORWARD (+Y): the grip leans back, the magazine forward
    rake = Matrix.Rotation(math.radians(-S.GRIP_RAKE_DEG), 4, "X")
    gy, gc = _span(S.GRIP_TOP_Y)
    grip_c = Vector((0, gc, 0)) + rake @ Vector((0, 0, -S.GRIP_LENGTH / 2))
    barrel_len = S.MUZZLE_DEVICE_Y[0] - S.RECEIVER_Y[1]
    body = _mesh_obj(S.BODY, [
        ((2 * S.HALF_W, ry, rz), (0, rc, rzc)),
        ((2 * S.HANDGUARD_HALF_W, hy, hz), (0, hc, hzc)),
        ((2 * S.RAIL_HALF_W, ly, lz), (0, lc, lzc)),
        ((0.036, sy, sz * 0.55), (0, scy, S.STOCK_Z[1] - sz * 0.275)),
        ((0.034, 0.03, sz), (0, S.STOCK_Y[0] + 0.015, szc)),
        ((2 * S.GRIP_HALF_W, gy, S.GRIP_LENGTH), grip_c, rake),
        ((2 * S.BARREL_RADIUS, barrel_len, 2 * S.BARREL_RADIUS), (0, S.RECEIVER_Y[1] + barrel_len / 2, S.BORE_Z)),
        ((2 * S.MUZZLE_DEVICE_RADIUS, my, 2 * S.MUZZLE_DEVICE_RADIUS), (0, mc, S.BORE_Z)),
        ((0.034, oy, 0.012), (0, oc, S.RAIL_Z[1] + 0.006)),
        ((0.004, 0.006, 0.040), (0.017, S.OPTIC_Y[1] - 0.004, S.OPTIC_WINDOW_Z)),
        ((0.004, 0.006, 0.040), (-0.017, S.OPTIC_Y[1] - 0.004, S.OPTIC_WINDOW_Z)),
        ((0.038, 0.006, 0.004), (0, S.OPTIC_Y[1] - 0.004, S.OPTIC_WINDOW_Z + 0.020)),
        ((0.006, 0.077, 0.004), (0, 0.0435, S.TRIGGER_GUARD_Z)),
        *_magwell_walls(),
    ], (0.10, 0.11, 0.12), root)
    mag_rake = Matrix.Rotation(math.radians(S.MAG_RAKE_DEG), 4, "X")
    mag_len = S.MAG_TOP_Z - S.MAG_BOTTOM_Z
    mag_mid = Vector(S.MAG_ORIGIN) + mag_rake @ Vector((0, 0, (S.MAG_TOP_Z + S.MAG_BOTTOM_Z) / 2 - S.MAGWELL_MOUTH_Z))
    mag_top = Vector(S.MAG_ORIGIN) + mag_rake @ Vector((0, 0.004, S.MAG_TOP_Z - S.MAGWELL_MOUTH_Z + 0.004))
    nodes = {
        S.ROOT: root, S.BODY: body,
        S.MAGAZINE: _mesh_obj(S.MAGAZINE, [
            ((S.MAG_SECTION[0], S.MAG_SECTION[1], mag_len), mag_mid, mag_rake),
            ((S.ROUND_DIAMETER, S.ROUND_LENGTH, S.ROUND_DIAMETER), mag_top, mag_rake),
        ], (0.22, 0.20, 0.16), body, S.MAG_ORIGIN),
        S.BOLT: _mesh_obj(S.BOLT, [((0.024, 0.10, 0.024), (0, S.BOLT_ORIGIN[1] - 0.05, S.BORE_Z))],
                          (0.55, 0.55, 0.58), body, S.BOLT_ORIGIN),
        S.CHARGING_HANDLE: _mesh_obj(S.CHARGING_HANDLE, [
            ((S.HANDLE_KNOB_LENGTH, 0.014, 0.012),
             (S.HANDLE_ORIGIN[0] - S.HANDLE_KNOB_LENGTH / 2, S.HANDLE_ORIGIN[1], S.HANDLE_Z))],
            (0.45, 0.25, 0.10), body, S.HANDLE_ORIGIN),
        S.TRIGGER: _mesh_obj(S.TRIGGER, [((0.006, 0.007, 0.030), (0, S.TRIGGER_PIVOT[1], S.TRIGGER_PIVOT[2] - 0.015))],
                             (0.5, 0.5, 0.5), body, S.TRIGGER_PIVOT),
        S.SELECTOR: _mesh_obj(S.SELECTOR, [((0.004, 0.022, 0.007), (S.SELECTOR_ORIGIN[0] - 0.002, S.SELECTOR_ORIGIN[1] + 0.008, S.SELECTOR_ORIGIN[2]))],
                              (0.5, 0.5, 0.5), body, S.SELECTOR_ORIGIN),
        S.MUZZLE: _empty(S.MUZZLE, S.MUZZLE_POS, body),
        S.EJECT: _empty(S.EJECT, S.EJECT_POS, body),
        S.AIM: _empty(S.AIM, S.AIM_POS, body),
    }
    return nodes

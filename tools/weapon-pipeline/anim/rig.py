"""What the choreography may know about the weapon. Every number comes from rifle_spec.py or from the built nodes."""
import math
from types import SimpleNamespace

import bpy  # noqa: F401  (makes mathutils importable)
from mathutils import Matrix, Quaternion, Vector

import rifle_spec as S

IDENTITY = Quaternion((1, 0, 0, 0))
AXIS = {"x": Vector((1, 0, 0)), "y": Vector((0, 1, 0)), "z": Vector((0, 0, 1))}


def rot(axis, degrees):
    return Quaternion(AXIS[axis], math.radians(degrees))


def matrix(location, rotation):
    return Matrix.Translation(location) @ rotation.to_matrix().to_4x4()


def split(m):
    """(location, rotation) of a rigid matrix."""
    return m.to_translation(), m.to_quaternion()


def about(pivot, rotation, offset=Vector()):
    """(location, rotation) that turns a node with its origin at 0 about `pivot`, then moves it by `offset`."""
    return pivot - rotation @ pivot + offset, rotation


def make_rig(nodes):
    """Collect rest positions, mesh points and mechanical axes from the built nodes ({name: object})."""
    rest = {name: Vector(nodes[name].location) for name in S.ANIMATED_NODES}
    points = {name: [Vector(v.co) for v in nodes[name].data.vertices] for name in S.ANIMATED_NODES}
    mag = points[S.MAGAZINE]
    centre = Vector([(min(p[i] for p in mag) + max(p[i] for p in mag)) / 2 for i in range(3)])
    rake = math.radians(S.MAG_RAKE_DEG)
    return SimpleNamespace(
        rest=rest,
        points=points,
        mag_centre=centre,                                            # in the magazine's own frame
        mag_down=Vector((0, math.sin(rake), -math.cos(rake))),        # out of the well; the bottom leans forward
        back=Vector((0, -1, 0)),                                      # bolt and charging handle travel
        trigger_pull=lambda x: rot("x", -S.TRIGGER_PULL_DEG * x),     # x = 0..1; the blade tip moves backward
        selector_turn=lambda degrees: rot("x", degrees),
    )


def camera_from_root():
    """Matrix from the rifle's root space (Blender axes) to the game's view-model camera (looks along -Z)."""
    to_gltf = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
    rx, ry, rz = (Matrix.Rotation(math.radians(d), 4, a) for d, a in zip(S.VIEW_ROTATION_DEG_GLTF, "XYZ"))
    return Matrix.Translation(S.VIEW_POSITION_GLTF) @ rx @ ry @ rz @ to_gltf


def outside_view(points, aspect):
    """True if all camera-space points lie beyond one side of the view frustum, so nothing can be drawn."""
    tan_y = math.tan(math.radians(S.VIEW_FOV_DEG / 2))
    tan_x = tan_y * aspect
    sides = (lambda p: p.x + p.z * tan_x, lambda p: -p.x + p.z * tan_x,
             lambda p: p.y + p.z * tan_y, lambda p: -p.y + p.z * tan_y, lambda p: p.z + S.VIEW_NEAR)
    return any(all(side(p) > 0 for p in points) for side in sides)

"""Geometry of the FR-27 Kestrel: every part as a closed, bevelled solid.

`build_parts()` returns a list of `Part`s in BODY space (the pose with everything at rest).  A part
knows which glTF node it belongs to and which surface it is made of (see `paint.SURFACES`); its texture
resolution follows from the camera positions (see `layout.py`).  Dimensions that matter to the
animation come from `rifle_spec.py`; the rest are local design decisions of this file.

Design language: slate-grey metal, rust-brown polymer (the plumage of a kestrel), and one repeated
shape, the forward-leaning "feather" slot, on handguard, receiver, magazine and stock.
"""
import math
from dataclasses import dataclass

import bpy
from mathutils import Matrix, Vector

import rifle_spec as S
from .kit import bevel, box, cut, extrude, fillet, intersect, lathe, loft, ngon, rect, shade, slanted, union

W = S.HALF_W                                  # receiver half width
MAG_FRAME = Matrix.Translation(S.MAG_ORIGIN) @ Matrix.Rotation(math.radians(S.MAG_RAKE_DEG), 4, "X")
WELL_CLEARANCE = 0.00075                      # gap per side between magazine and well
CAVITY_HALF_W = 0.0170                        # hollow inside of the upper receiver
CAVITY_Y = (-0.050, 0.1955)
CAVITY_Z = (0.0435, 0.0778)
SLOT_HALF_H = 0.0040                          # charging-handle slot
POCKET_DEPTH = 0.0016                         # long pocket on both sides of the upper receiver
GLASS = "optic_glass"
OPTIC_REAR = S.OPTIC_Y[0] - 0.0145            # the optic's control panel reaches further back than its window
GRIP_FRAME = Matrix.Rotation(math.radians(-S.GRIP_RAKE_DEG), 4, "X")


@dataclass
class Part:
    obj: bpy.types.Object
    node: str
    surface: str
    boost: float         # texture resolution relative to what the camera needs; above 1.0 for parts with small print


class Builder:
    def __init__(self):
        self.parts = []

    def add(self, obj, surface, boost=1.0, node=S.BODY, round_by=0.0, segments=1):
        """Finish a solid (bevel + shading) and register it."""
        if round_by:
            bevel(obj, round_by, segments)
        shade(obj)
        self.parts.append(Part(obj, node, surface, boost))
        return obj


def _plane(origin, along, normal):
    """Frame with local x = along, local z = outward normal; for cutters on sloped faces."""
    x, z = Vector(along).normalized(), Vector(normal).normalized()
    y = z.cross(x)
    return Matrix.Translation(origin) @ Matrix((x, y, z)).transposed().to_4x4()


def _mirror(outline):
    """Close a right-half (x >= 0) XZ outline with its mirror image."""
    return outline + [(-x, z) for x, z in reversed(outline) if x > 1e-9]


# -------------------------------------------------------------------- receiver


def _well_cutter():
    hx, hy = S.MAG_SECTION[0] / 2 + WELL_CLEARANCE, S.MAG_SECTION[1] / 2 + WELL_CLEARANCE
    return extrude("well", rect((-hx, -hy), (hx, hy), 0.0030, 2), "z", -0.030, 0.0705, MAG_FRAME)


def _slot_outline():
    lo, hi = S.HANDLE_SLOT_Y
    return rect((lo, S.HANDLE_Z - SLOT_HALF_H), (hi, S.HANDLE_Z + SLOT_HALF_H), SLOT_HALF_H * 0.98, 4)


def upper_receiver(b):
    y0, y1 = S.RECEIVER_Y
    (p0, p1), (q0, q1) = S.EJECTION_PORT_Y, S.EJECTION_PORT_Z
    section = _mirror([(0.0, 0.0400), (W, 0.0400), (W, 0.0800), (0.0125, 0.0922)])
    upper = extrude("upper", section, "y", y0, y1)
    cutters = [
        extrude("rear_top", [(y0 - 0.01, 0.0740), (y0 - 0.01, 0.1), (y0 + 0.0125, 0.1), (y0 + 0.0125, 0.0922), (y0 + 0.001, 0.0755)],
                "x", -0.03, 0.03),
        box("cavity", (-CAVITY_HALF_W, CAVITY_Y[0], CAVITY_Z[0]), (CAVITY_HALF_W, CAVITY_Y[1], CAVITY_Z[1])),
        _well_cutter(),
        extrude("slot", _slot_outline(), "x", -0.030, -CAVITY_HALF_W + 0.002),
        extrude("port", rect((p0, q0), (p1, q1), 0.0035, 3), "x", CAVITY_HALF_W - 0.002, 0.030),
    ]
    # long pocket behind the slot, both sides, with leaning ends
    panel = fillet([(-0.086, 0.0470), (0.0560, 0.0470), (0.0680, 0.0735), (-0.074, 0.0735)], 0.003, 3)
    for side in (-1, 1):
        cutters.append(extrude("panel", panel, "x", *sorted((side * (W - POCKET_DEPTH), side * (W + 0.01)))))
        # feather grooves on the shoulders, in the player's view
        shoulder = _plane((side * 0.01675, 0, 0.0861), (0, 1, 0), (side * 0.0122, 0, 0.0085))
        for i in range(6):
            groove = slanted((0.0985 + 0.0170 * i, 0.0), 0.0085, 0.0085, -0.0050 * side, 0.0012, 1)
            cutters.append(extrude("groove", groove, "z", -0.0014, 0.01, shoulder))
    for i in range(4):                               # milled feathers in the front of the left pocket
        feather = slanted((0.0185 + 0.0112 * i, 0.06025), 0.0064, 0.0185, 0.0084, 0.0016)
        cutters.append(extrude("feather", feather, "x", -0.030, -W + 0.0030))
    b.add(cut(upper, *cutters), "receiver", round_by=0.0006)

    # raised frame around the charging-handle slot
    s0, s1 = S.HANDLE_SLOT_Y
    frame = extrude("slot_frame", rect((s0 - 0.0105, 0.0605), (s1 + 0.0105, 0.0795), 0.0045, 4), "x", -W - 0.0014, -W + 0.0012)
    b.add(cut(frame, extrude("slot", _slot_outline(), "x", -0.030, 0.0)), "receiver", round_by=0.0006, segments=2)
    for y in (s0 - 0.0062, s1 + 0.0062):
        _screw(b, (-W - 0.0013, y, 0.0650), "-x", 0.0021, 0.0008)

    # reinforcing rib along the joint of upper and lower receiver, broken where controls sit
    for side, spans in ((-1, ((-0.0985, 0.0600), (0.0680, 0.2075))), (1, ((-0.0985, 0.0640), (0.1660, 0.2075)))):
        for lo, hi in spans:
            rib = fillet([(lo, 0.0383), (hi - 0.0030, 0.0383), (hi, 0.0440), (lo, 0.0440)], [0.0008, 0.0008, 0.0008, 0.0008], 1)
            b.add(extrude("rib", rib, "x", *sorted((side * (W - 0.0025), side * (W + 0.0010)))), "receiver", round_by=0.0006)

    # left: riveted name plate in the pocket
    plate = fillet([(-0.0660, 0.0510), (-0.0040, 0.0510), (0.0040, 0.0695), (-0.0580, 0.0695)], 0.002, 2)
    b.add(extrude("panel_plate", plate, "x", -W - 0.0001, -W + 0.0025), "metal_black", boost=1.4, round_by=0.0005)
    for y, z in ((-0.0605, 0.0537), (-0.0015, 0.0668)):
        _screw(b, (0, y, z), "-x", 0.0013, W + 0.0007, socket=0.0)

    # right: bolted service plate that carries the forward assist
    plate = fillet([(-0.0790, 0.0500), (0.0530, 0.0500), (0.0622, 0.0705), (-0.0698, 0.0705)], 0.0025, 2)
    plate = extrude("service_plate", plate, "x", W - 0.0025, W + 0.0006)
    slots = [extrude("feather", slanted((-0.0560 + 0.0112 * i, 0.06025), 0.0060, 0.0120, 0.0054, 0.0015), "x", W - 0.0007, 0.03) for i in range(4)]
    b.add(cut(plate, *slots), "metal_black", round_by=0.0005)
    for y, z in ((-0.0725, 0.0540), (0.0490, 0.0540), (-0.0655, 0.0665), (0.0560, 0.0665)):
        _screw(b, (0, y, z), "x", 0.0020, W + 0.0011)
    assist = [(0, 0.0), (0.0082, 0.0), (0.0082, 0.0020), (0.0074, 0.0030), (0.0056, 0.0030), (0.0056, 0.0050), (0, 0.0050)]
    b.add(lathe("assist_seat", assist, (0.0205, 0.0370, 0.0605), "x", 20), "receiver")
    assist = [[(d, y, z) for y, z in _fluted(0.0064 * k, 0.0058 * k, 32, (0.0370, 0.0605))] for d, k in ((0.0250, 0.95), (0.0258, 1.0), (0.0325, 1.0), (0.0334, 0.88))]
    b.add(loft("assist", assist), "steel_dark")

    # right: port frame, brass deflector (steep in front, sloping back), open dust cover
    port = extrude("port_frame", rect((p0 - 0.004, q0 - 0.0035), (p1 + 0.004, q1 + 0.0030), 0.005, 3), "x", W - 0.001, W + 0.001)
    b.add(cut(port, extrude("port", rect((p0, q0), (p1, q1), 0.0035, 3), "x", 0.0, 0.030)), "receiver", round_by=0.0005)
    wedge = extrude("deflector", [(0.0190, 0.0560), (0.0190, 0.0815), (0.0265, 0.0800), (0.0298, 0.0765), (0.0290, 0.0735)], "z", 0.0555, 0.0800)
    wedge = intersect(wedge, extrude("deflector_side", [(0.0180, 0.0530), (0.0180, 0.0830), (0.0235, 0.0800), (0.0305, 0.0730), (0.0305, 0.0610)], "y", 0.04, 0.09))
    b.add(wedge, "receiver", round_by=0.0016, segments=2)
    cover = extrude("dust_cover", rect((0.0860, 0.0290), (0.1590, 0.0455), 0.002, 2), "x", W + 0.0005, W + 0.0024)
    creases = [extrude("crease", rect((0.0905, z), (0.1545, z + 0.0028), 0.0013, 2), "x", W + 0.0016, 0.03) for z in (0.0325, 0.0390)]
    b.add(cut(cover, *creases), "metal_black", round_by=0.0004)
    hinge = [(0, 0.0835), (0.0015, 0.0835), (0.0015, 0.1025), (0.0009, 0.1025), (0.0009, 0.1035), (0.0015, 0.1035), (0.0015, 0.1415), (0.0009, 0.1415),
             (0.0009, 0.1425), (0.0015, 0.1425), (0.0015, 0.1615), (0, 0.1615)]
    b.add(lathe("cover_hinge", hinge, (W + 0.0012, 0, 0.0460), "y", 8), "steel")

    # collar between receiver and handguard, seen through the joint
    collar = _mirror([(0.0, 0.0330), (0.0130, 0.0330), (0.0195, 0.0410), (0.0195, 0.0760), (0.0110, 0.0880)])
    b.add(extrude("collar", collar, "y", 0.2030, 0.2170), "metal_black", round_by=0.0005)


def lower_receiver(b):
    slope = math.tan(math.radians(S.MAG_RAKE_DEG))
    mouth, w = S.MAGWELL_MOUTH_Z, W - 0.0014

    def front(z):                                    # raked outer walls of the magazine well
        return S.MAGWELL_Y[1] + 0.0005 - (z - mouth) * slope

    def back(z):
        return S.MAGWELL_Y[0] - 0.0005 - (z - mouth) * slope

    side = [(-0.1000, 0.0405), (-0.1000, 0.0170), (-0.0800, 0.0040), (-0.0500, 0.0), (back(0.0), 0.0), (back(mouth), mouth),
            (front(mouth), mouth), (front(0.008), 0.008), (0.1740, 0.0180), (0.2080, 0.0215), (0.2080, 0.0405)]
    radii = [0, 0.003, 0.004, 0.006, 0.003, 0, 0, 0.004, 0.005, 0.002, 0]
    lower = extrude("lower", fillet(side, radii, 3), "x", -w, w)
    cutters = [_well_cutter(), box("trigger_slot", (-0.0045, 0.0260, -0.004), (0.0045, 0.0680, 0.0260))]
    for side_x in (-1, 1):
        lo, hi = sorted((side_x * (w - 0.0010), side_x * (w + 0.01)))
        for i in range(3):                           # feathers on the magazine well
            cutters.append(extrude("feather", slanted((0.1105 + 0.0165 * i, 0.0010), 0.0105, 0.0260, -0.0040, 0.0018, 2), "x", *sorted((side_x * (w - 0.0020), side_x * (w + 0.01)))))
        rear = fillet([(-0.0920, 0.0195), (-0.0760, 0.0090), (-0.0420, 0.0090), (-0.0340, 0.0330), (-0.0920, 0.0330)], 0.0025, 2)
        cutters.append(extrude("rear_panel", rear, "x", lo, hi))
    b.add(cut(lower, *cutters), "receiver_lower", round_by=0.0006)

    # flared mouth of the well: a sleeve around the magazine
    hx, hy = w + 0.0024, S.MAG_SECTION[1] / 2 + 0.0082       # large enough to swallow the sharp corners of the well
    flare = loft("flare", [[(x, y, z) for x, y in rect((-hx * k, -hy * j), (hx * k, hy * j), 0.0040, 3)]
                           for z, k, j in ((-0.0020, 1.0, 1.0), (0.0090, 1.0, 1.0), (0.0125, 0.95, 0.985))], MAG_FRAME)
    b.add(cut(flare, _well_cutter()), "receiver_lower", round_by=0.0007, segments=2)

    # trigger guard
    g = S.TRIGGER_GUARD_Z
    radii = [0, 0.004, 0.006, 0.008, 0.006, 0.004, 0]
    outer = [(-0.0040, 0.0020), (0.0, -0.0360), (0.0100, g), (0.0670, g), (0.0800, -0.0340), (0.0935, -0.0140), (0.0930, 0.0020)]
    inner = [(0.0040, 0.0100), (0.0055, -0.0335), (0.0125, g + 0.0038), (0.0650, g + 0.0038), (0.0760, -0.0315), (0.0885, -0.0120), (0.0880, 0.0100)]
    guard = extrude("guard", fillet(outer, radii, 4), "x", -0.0062, 0.0062)
    b.add(cut(guard, extrude("guard_in", fillet(inner, radii, 4), "x", -0.02, 0.02)), "metal_black", round_by=0.0010, segments=2)

    # controls and pins
    _, sy, sz = S.SELECTOR_ORIGIN
    b.add(lathe("selector_boss", [(0, w - 0.002), (0.0088, w - 0.002), (0.0088, w + 0.0009), (0.0082, w + 0.0014), (0, w + 0.0014)],
                (0, sy, sz), "-x", 28), "receiver_lower")
    b.add(lathe("selector_cap", [(0, w - 0.002), (0.0060, w - 0.002), (0.0060, w + 0.0012), (0.0054, w + 0.0018), (0, w + 0.0018)],
                (0, sy, sz), "x", 16), "steel_dark")
    fence = fillet([(0.0660, 0.0085), (0.0905, 0.0085), (0.0905, 0.0300), (0.0850, 0.0372), (0.0705, 0.0372), (0.0660, 0.0310)], 0.003, 2)
    b.add(extrude("catch_seat", fence, "x", -w - 0.0010, -w + 0.002), "receiver_lower", round_by=0.0006)
    catch = fillet([(0.0725, 0.0120), (0.0835, 0.0120), (0.0852, 0.0245), (0.0800, 0.0350), (0.0735, 0.0350), (0.0712, 0.0245)], 0.002, 3)
    catch = extrude("bolt_catch", catch, "x", -w - 0.0040, -w + 0.002)
    ridges = [box("ridge", (-w - 0.01, 0.06, z), (-w - 0.0032, 0.10, z + 0.0012)) for z in (0.0143, 0.0168, 0.0193)]
    b.add(cut(catch, *ridges), "steel_dark", round_by=0.0005)
    _screw(b, (0, 0.0768, 0.0302), "-x", 0.0020, w + 0.0046, socket=0.0)
    fence = [(0, w - 0.002), (0.0088, w - 0.002), (0.0088, w + 0.0018), (0.0082, w + 0.0024), (0.0064, w + 0.0024), (0.0064, w + 0.0002), (0, w + 0.0002)]
    b.add(lathe("release_fence", fence, (0, 0.0790, 0.0150), "x", 20), "receiver_lower")
    button = [(0, w - 0.002), (0.0054, w - 0.002), (0.0054, w + 0.0026), (0.0046, w + 0.0034), (0.0036, w + 0.0034), (0.0030, w + 0.0028), (0, w + 0.0028)]
    b.add(lathe("mag_release", button, (0, 0.0790, 0.0150), "x", 18), "steel_dark")

    # front pivot: a thicker lug on both sides, held by the pivot screw
    lug = fillet([(0.1690, 0.0178), (0.2065, 0.0222), (0.2065, 0.0370), (0.1655, 0.0370)], 0.0028, 2)
    for side_x, axis in ((-1, "-x"), (1, "x")):
        b.add(extrude("pivot_lug", lug, "x", *sorted((side_x * (w - 0.002), side_x * (w + 0.0014)))), "receiver_lower", round_by=0.0006)
        _screw(b, (0, 0.1900, 0.0290), axis, 0.0042, w + 0.0023)
        for y, z in ((0.0300, 0.0200), (0.0580, 0.0240)):
            _screw(b, (0, y, z), axis, 0.0024, w + 0.0008, socket=0.0)
        # push-button sling socket: a flanged cup
        cup = [(0, w - 0.003), (0.0068, w - 0.003), (0.0068, w + 0.0004), (0.0062, w + 0.0010), (0.0046, w + 0.0010), (0.0042, w + 0.0004), (0.0042, w - 0.0026),
               (0, w - 0.0026)]
        b.add(lathe("sling_socket", cup, (0, -0.0535, 0.0212), axis, 20), "steel_dark")

    # rear takedown: a quarter-turn lever on the left, its slotted pin end on the right
    y, z = -0.0850, 0.0262
    arm = fillet([(y - 0.0046, z + 0.0046), (y - 0.0046, z - 0.0046), (y + 0.0030, z - 0.0066), (y + 0.0170, z - 0.0136), (y + 0.0188, z - 0.0100), (y + 0.0056, z + 0.0046)],
                 [0.004, 0.004, 0.003, 0.0016, 0.0016, 0.003], 3)
    ridges = [box("ridge", (-0.03, -0.0006, -0.006), (-w - 0.0016, 0.0006, 0.006), Matrix.Translation((0, y + 0.0098 + 0.0022 * i, z - 0.0080 - 0.0011 * i))
                  @ Matrix.Rotation(math.radians(-27), 4, "X")) for i in range(3)]
    b.add(cut(extrude("takedown", arm, "x", -w - 0.0024, -w + 0.002), *ridges), "steel_dark", round_by=0.0006)
    _screw(b, (0, y, z), "-x", 0.0030, w + 0.0030)
    _screw(b, (0, y, z), "x", 0.0046, w + 0.0010, socket=0.45)


def _screw(b, centre, axis, radius, height, socket=0.5):
    """Round head with a recessed socket (or a plain pin head); `height` is measured from `centre`."""
    c, base = radius * 0.16, height - max(radius * 0.9, 0.0015)
    profile = [(0, base), (radius, base)] + ([(radius, height - c), (radius - c, height)] if radius > 0.0028 else [(radius - c, height)])
    if socket:
        s = radius * socket
        profile += [(s, height), (s, height - radius * 0.6), (0, height - radius * 0.6)]
    else:
        profile += [(0, height)]
    b.add(lathe("screw", profile, centre, axis, 16 if radius > 0.0028 else 12 if radius > 0.0018 else 10), "steel_dark")


# ---------------------------------------------------------- rail, sights, optic


def top_rail(b):
    """Cross-slotted rail in two lengths, with the joint above the receiver / handguard joint."""
    z0, z1 = S.RAIL_Z
    section = _mirror([(0.0, z0 - 0.0015), (0.0078, z0 - 0.0015), (0.0078, z0 + 0.0020), (S.RAIL_HALF_W, z0 + 0.0042),        # 1.0 mm below the slot floors: room for both bevels
                       (S.RAIL_HALF_W, z0 + 0.0060), (0.0079, z1)])
    joint = S.RECEIVER_Y[1]
    for name, lo, hi in (("rail_rear", S.RAIL_Y[0], joint - 0.0012), ("rail_front", joint + 0.0012, S.RAIL_Y[1])):
        rail = extrude(name, section, "y", lo, hi)
        first = math.ceil((lo + 0.004) / 0.010)
        slots = [box("slot", (-0.02, i * 0.010, z0 + 0.0052), (0.02, i * 0.010 + 0.0052, z1 + 0.01))
                 for i in range(first, int((hi - 0.007) / 0.010) + 1) if not OPTIC_REAR < i * 0.010 < S.OPTIC_Y[1] - 0.004]        # none under the optic
        b.add(cut(rail, *slots), "metal_black", round_by=0.0004 if hi == joint - 0.0012 else 0.0)       # the far half gets its rounding from the normal map


def backup_sights(b):
    z = S.RAIL_Z[1]
    for y, front in ((S.REAR_SIGHT_Y, False), (S.FRONT_SIGHT_Y, True)):
        side = [(y - 0.0125, z - 0.0070), (y + 0.0125, z - 0.0070), (y + 0.0125, z + 0.0030), (y + 0.0060, z + 0.0058),
                (y - 0.0060, z + 0.0058), (y - 0.0125, z + 0.0030)]
        base = extrude("sight_base", fillet(side, [0.001, 0.001, 0.002, 0.002, 0.002, 0.002], 2), "x", -0.0132, 0.0132)
        base = cut(base, box("fork", (-0.0068, y - 0.02, z + 0.0012), (0.0068, y + 0.0070, z + 0.02)),
                   box("rail_gap", (-0.0109, y - 0.02, z - 0.02), (0.0109, y + 0.02, z - 0.0002)))
        b.add(base, "metal_black", round_by=0.0006)
        length = 0.0240                              # folded leaf, lying along the rail towards the shooter
        leaf = [(-0.0060, y + 0.0055), (0.0060, y + 0.0055), (0.0060, y + 0.0045 - length * 0.55), (0.0045, y + 0.0055 - length),
                (-0.0045, y + 0.0055 - length), (-0.0060, y + 0.0045 - length * 0.55)]
        leaf = extrude("sight_leaf", fillet(leaf, 0.0015, 2), "z", z + 0.0018, z + 0.0046)
        if front:
            opening = box("notch", (-0.0030, y - 0.0180, z), (0.0030, y - 0.0070, z + 0.01))
        else:
            opening = lathe("peep", [(0, -0.01), (0.0026, -0.01), (0.0026, 0.01), (0, 0.01)], (0, y - 0.0125, z + 0.003), "z", 16)
        ridges = [box("ridge", (-0.02, y + at, z + 0.0040), (0.02, y + at + 0.0010, z + 0.01)) for at in (() if front else (-0.0142, -0.0174))]   # one across the peep, one clear of it
        b.add(cut(leaf, opening, *ridges), "steel_dark", round_by=0.0004)
        if not front:                                # windage drum
            drum = [[(d, p, q) for p, q in _fluted(0.0050 * k, 0.0045 * k, 32, (y - 0.0050, z - 0.0012))] for d, k in ((0.0120, 1.0), (0.0172, 1.0), (0.0180, 0.88))]
            b.add(loft("windage", drum), "steel_dark")
        b.add(lathe("sight_pin", [(0, -0.0150), (0.0020, -0.0150), (0.0025, -0.0145), (0.0025, 0.0145), (0.0020, 0.0150), (0, 0.0150)],
                    (0, y + 0.0020, z + 0.0032), "x", 14), "steel_dark")
        _screw(b, (-0.0128, y - 0.0060, z - 0.0030), "-x", 0.0030, 0.0016)


def optic(b):
    """Open reflex sight: clamped base with a sloped control panel towards the shooter, battery cap,
    emitter pod, armoured window hood. The lens is its own node."""
    y0, y1 = S.OPTIC_Y
    zr, zw = S.RAIL_Z[1], S.OPTIC_WINDOW_Z
    deck = zr + 0.0100
    section = _mirror([(0.0, zr + 0.0003), (0.0111, zr + 0.0003), (0.0111, zr - 0.0070), (0.0160, zr - 0.0070), (0.0180, zr - 0.0010),
                       (0.0180, zr + 0.0060), (0.0152, zr + 0.0110)])
    base = extrude("optic_base", section, "y", OPTIC_REAR, y1 + 0.003)
    side = fillet([(OPTIC_REAR, zr - 0.02), (y1 + 0.003, zr - 0.02), (y1 + 0.003, zr + 0.0125), (y0 + 0.036, zr + 0.0125), (y0 + 0.032, deck),
                   (OPTIC_REAR + 0.0098, deck), (OPTIC_REAR, zr + 0.0015)], [0, 0, 0.001, 0.003, 0.003, 0.0015, 0.001], 2)
    base = intersect(base, extrude("optic_side", side, "x", -0.03, 0.03))
    panel = optic_panel()
    cuts = [extrude("panel_recess", rect((-0.0136, -0.0042), (0.0136, 0.0042), 0.0016, 2), "z", -0.0005, 0.01, panel),
            box("side_groove", (-0.03, y0 + 0.0020, zr + 0.0022), (-0.0172, y1 - 0.0230, zr + 0.0034)),
            box("side_groove", (0.0172, y0 + 0.0020, zr + 0.0022), (0.03, y1 - 0.0230, zr + 0.0034))]
    b.add(cut(base, *cuts), "optic", round_by=0.0007, segments=2)
    for x in (-0.0090, 0.0090):                      # brightness buttons on the control panel
        b.add(extrude("button", rect((x - 0.0036, -0.0033), (x + 0.0036, 0.0033), 0.0016, 3), "z", -0.0010, 0.0007, panel), "rubber", round_by=0.0005, segments=2)
    b.add(extrude("panel_label", rect((-0.0040, -0.0033), (0.0040, 0.0033), 0.0006, 1), "z", -0.0010, 0.0000, panel), "label", boost=1.5)

    # window hood: rounded frame, leaning rear edge, deeper at the foot
    hood = extrude("hood", rect((-0.0205, zr + 0.0080), (0.0205, zw + 0.0195), 0.0075, 6), "y", y1 - 0.030, y1 + 0.0025)
    profile = fillet([(y1 + 0.0035, zr), (y1 + 0.0035, zw + 0.03), (y1 - 0.0175, zw + 0.03), (y1 - 0.0125, zw + 0.0100),
                      (y1 - 0.0150, zw - 0.0060), (y1 - 0.0270, zr + 0.0110), (y1 - 0.0290, zr)], [0, 0, 0, 0.006, 0.006, 0.002, 0], 4)
    hood = intersect(hood, extrude("hood_side", profile, "x", -0.03, 0.03))
    window = rect((-0.0168, zw - 0.0145), (0.0168, zw + 0.0157), 0.0045, 6)
    b.add(cut(hood, extrude("window", window, "y", -0.05, 0.10)), "optic", round_by=0.0008, segments=2)
    rim = extrude("lens_rim", rect((-0.0172, zw - 0.0149), (0.0172, zw + 0.0161), 0.0048, 4), "y", y1 - 0.0062, y1 - 0.0036)
    b.add(cut(rim, extrude("lens_hole", rect((-0.0155, zw - 0.0132), (0.0155, zw + 0.0144), 0.0036, 4), "y", -0.05, 0.10)),
          "metal_black", round_by=0.0004)

    # rubber armour strapped over the hood: a U with grip ribs, screwed on at its feet
    foot = zw - 0.0075
    armor = extrude("armor", rect((-0.0221, foot - 0.02), (0.0221, zw + 0.0211), 0.0088, 6), "y", y1 - 0.0118, y1 - 0.0002)
    cuts = [extrude("armor_in", rect((-0.0202, foot - 0.03), (0.0202, zw + 0.0192), 0.0072, 6), "y", -0.05, 0.10), box("armor_foot", (-0.03, 0, 0), (0.03, 0.1, foot))]
    cuts += [box("armor_rib", (-0.0125, y, zw + 0.0204), (0.0125, y + 0.0014, zw + 0.03)) for y in (y1 - 0.0096, y1 - 0.0067, y1 - 0.0038)]
    b.add(cut(armor, *cuts), "armor", round_by=0.0005)
    for axis in ("-x", "x"):
        _screw(b, (0, y1 - 0.0060, foot + 0.0030), axis, 0.0016, 0.0226)

    # emitter pod with its small window
    pod = fillet([(y0 + 0.0145, zr + 0.0060), (y0 + 0.0325, zr + 0.0060), (y0 + 0.0310, zr + 0.0128), (y0 + 0.0205, zr + 0.0136)], [0, 0, 0.0009, 0.003], 3)
    pod = extrude("pod", pod, "x", -0.0072, 0.0072)
    b.add(cut(pod, box("pod_window", (-0.0042, y0 + 0.0290, zr + 0.0098), (0.0042, y0 + 0.0425, zr + 0.0115))), "optic", round_by=0.0004, segments=2)
    b.add(box("emitter", (-0.0046, y0 + 0.0225, zr + 0.0094), (0.0046, y0 + 0.0293, zr + 0.0124)), "lens_dark")

    # battery cap on the deck: knurled edge, coin slot
    by = OPTIC_REAR + 0.0210
    cap = [[(p, q, d) for p, q in _fluted(0.0080 * k, 0.0076 * k, 48, (0.0, by))] for d, k in ((deck - 0.002, 1.0), (deck + 0.0016, 1.0), (deck + 0.0022, 0.93))]
    cap = cut(loft("battery_cap", cap), extrude("coin", rect((-0.0052, by - 0.0007), (0.0052, by + 0.0007), 0.0006, 2), "z", deck + 0.0012, deck + 0.01))
    b.add(cap, "steel_dark", round_by=0.0003)

    # elevation dial with a seat ring that carries the index marks
    ty, tz = y1 - 0.0110, zr + 0.0030
    turret = extrude("turret", _fluted(0.0070, 0.0064, 40, (ty, tz)), "x", -0.0255, -0.0170)
    b.add(cut(turret, box("coin", (-0.03, ty - 0.0056, tz - 0.0007), (-0.0242, ty + 0.0056, tz + 0.0007))), "metal_black", round_by=0.0004)
    b.add(lathe("turret_seat", [(0, 0.0145), (0.0096, 0.0145), (0.0096, 0.0188), (0.0090, 0.0194), (0, 0.0194)], (0, ty, tz), "-x", 28), "optic")

    # quick-release clamp lever on the left, clamp nut on the right, deck screws
    cy, cz = y0 + 0.0135, zr - 0.0032
    arm = fillet([(cy + 0.0042, cz - 0.0036), (cy + 0.0042, cz + 0.0036), (cy - 0.0060, cz + 0.0030), (OPTIC_REAR + 0.0035, cz + 0.0020), (OPTIC_REAR + 0.0010, cz - 0.0016),
                  (cy - 0.0060, cz - 0.0030)], [0.003, 0.003, 0.004, 0.0012, 0.0012, 0.004], 3)
    lever = extrude("clamp_lever", arm, "x", -0.0212, -0.0160)
    b.add(cut(lever, *[box("ridge", (-0.03, OPTIC_REAR + 0.0050 + 0.0020 * i, 0), (-0.0205, OPTIC_REAR + 0.0060 + 0.0020 * i, 0.2)) for i in range(4)]), "steel_dark", round_by=0.0006)
    _screw(b, (0, cy, cz), "-x", 0.0030, 0.0220)
    _screw(b, (0, cy, zr - 0.0042), "x", 0.0040, 0.0186)
    for x in (-0.0122, 0.0122):
        _screw(b, (x, y0 + 0.0270, deck - 0.0003), "z", 0.0017, 0.0012)

    lens = bpy.data.meshes.new(GLASS)
    outline = rect((-0.0160, zw - 0.0137), (0.0160, zw + 0.0149), 0.0040, 6)
    lens.from_pydata([(x, y1 - 0.0049 + (z - zw) * 0.06, z) for x, z in outline], [], [list(range(len(outline)))])
    low, high = (min(p[0] for p in outline), min(p[1] for p in outline)), (max(p[0] for p in outline), max(p[1] for p in outline))
    lens.uv_layers.new(name="UVMap").data.foreach_set("uv", [(p[k] - low[k]) / (high[k] - low[k]) for p in outline for k in (0, 1)])
    glass = bpy.data.objects.new(GLASS, lens)
    bpy.context.scene.collection.objects.link(glass)
    b.parts.append(Part(glass, GLASS, "glass", 1.0))


def optic_panel():
    """Frame of the optic's sloped control panel: local x to the right, y up the slope, z towards the shooter."""
    rise, run = 0.0085, 0.0098
    centre = (0.0, OPTIC_REAR + run / 2, S.RAIL_Z[1] + 0.0015 + rise / 2)
    return _plane(centre, (1, 0, 0), (0, -rise, run))


def _fluted(high, low, count, centre):
    """Gear-like outline for finger-grip knobs: two points high, two points low."""
    out = []
    for i in range(count):
        a, r = 2 * math.pi * i / count, high if i % 4 < 2 else low
        out.append((centre[0] + r * math.cos(a), centre[1] + r * math.sin(a)))
    return out


# --------------------------------------------------------------- handguard, barrel


def handguard(b):
    y0, y1 = S.HANDGUARD_Y[0] + 0.0022, S.HANDGUARD_Y[1]
    w, (z0, _) = S.HANDGUARD_HALF_W, S.HANDGUARD_Z
    t = 0.0030                                       # wall thickness
    low, high, inset = 0.0735, 0.0912, 0.0122        # the sloped upper side runs from (w, low) to (inset, high)
    outer = _mirror(fillet([(0.0, z0), (0.0125, z0), (w, z0 + 0.0110), (w, low), (inset, high), (0.0, high)], [0, 0.002, 0.003, 0.003, 0, 0], 3))
    inner = _mirror([(0.0, z0 + t), (0.0112, z0 + t), (w - t, z0 + 0.0122), (w - t, low - 0.0013), (0.0105, high - 0.0027)])
    guard = cut(extrude("handguard", outer, "y", y0, y1), extrude("hollow", inner, "y", y0 - 0.01, y1 + 0.01))
    # the muzzle end is cut back at an angle, so the side view is not a plain rectangle
    cutters = [extrude("chin", [(y1 - 0.020, z0 - 0.01), (y1 + 0.01, z0 + 0.0330), (y1 + 0.01, z0 - 0.01)], "x", -0.03, 0.03)]
    for i in range(4):
        cutters.append(extrude("window", slanted((0.2395 + 0.0375 * i, 0.0590), 0.0225, 0.0200, 0.0110, 0.0028, 1), "x", -0.03, 0.03))
        cutters.append(extrude("under", rect((-0.0040, 0.2330 + 0.0340 * i), (0.0040, 0.2530 + 0.0340 * i), 0.0030, 1), "z", z0 - 0.01, z0 + t + 0.002))
    for side in (-1, 1):
        slope = _plane((side * (w + inset) / 2, 0, (low + high) / 2), (0, 1, 0), (side * (high - low), 0, w - inset))
        for i in range(5):
            vent = slanted((0.2320 + 0.0300 * i, 0.0), 0.0170, 0.0068, -0.0040 * side, 0.0020, 1)
            cutters.append(extrude("vent", vent, "z", -0.0080, 0.01, slope))
        lo, hi = sorted((side * (w - 0.0012), side * (w + 0.01)))          # finger groove below the windows
        cutters.append(extrude("groove", rect((y0 + 0.008, 0.0428), (y1 - 0.024, 0.0456), 0.0013, 1), "x", lo, hi))
    b.add(cut(guard, *cutters), "polymer", round_by=0.0007)

    # the end cap closes the front; the heat shield darkens the inside below the windows
    cap = _mirror([(0.0, 0.0470), (0.0130, 0.0470), (w - t - 0.0004, 0.0570), (w - t - 0.0004, 0.0719), (0.0103, 0.0880)])
    b.add(extrude("end_cap", cap, "y", y1 - 0.0050, y1 - 0.0015), "metal_black", round_by=0.0005)
    shield = _mirror([(0.0, 0.0335), (0.0110, 0.0335), (0.0175, 0.0420), (0.0165, 0.0425), (0.0105, 0.0350)]) + [(0.0, 0.0350)]
    b.add(extrude("heat_shield", _shield_order(shield), "y", y0 + 0.002, y1 - 0.022), "steel_dark")
    for y, z in ((y0 + 0.0062, 0.0660), (y1 - 0.0075, 0.0690)):
        for side, axis in ((-1, "-x"), (1, "x")):
            _screw(b, (side * w, y, z), axis, 0.0026, 0.0008)


def _shield_order(points):
    """The U-shaped heat shield: outer path right to left, inner path back again."""
    right = [p for p in points if p[0] > 0]
    lower, upper = right[:2], right[2:]
    outer = [(-lower[1][0], lower[1][1]), (-lower[0][0], lower[0][1]), lower[0], lower[1]]
    inner = [upper[0], upper[1], (-upper[1][0], upper[1][1]), (-upper[0][0], upper[0][1])]
    return outer + inner


def barrel_group(b):
    z, r = S.BORE_Z, S.BARREL_RADIUS
    m0, m1 = S.MUZZLE_DEVICE_Y
    barrel = [(0, 0.1840), (0.0056, 0.1840), (0.0056, 0.1640), (0.0066, 0.1625), (0.0140, 0.1625), (0.0140, 0.1980), (0.0108, 0.2000), (0.0108, 0.2900),
              (0.0094, 0.3000), (0.0094, 0.3900), (r, 0.4210), (r, m0 - 0.0100), (0.0072, m0 - 0.0085), (0.0072, m0 + 0.0020), (0, m0 + 0.0020)]
    b.add(lathe("barrel", barrel, (0, 0, z), "y", 22), "barrel")
    b.add(lathe("gas_tube", [(0, 0.2040), (0.0046, 0.2040), (0.0046, 0.4050), (0, 0.4050)], (0, 0, 0.0765), "y", 14), "steel")

    block = [(0.0, z - 0.0125), (0.0070, z - 0.0125), (0.0130, z - 0.0060), (0.0130, z + 0.0060), (0.0082, z + 0.0190), (0.0082, z + 0.0265), (0.0, z + 0.0265)]
    gas = extrude("gas_block", _mirror(fillet(block, [0, 0.002, 0.003, 0.003, 0.002, 0.003, 0], 3)), "y", 0.3920, 0.4210)
    slope = extrude("gas_slope", [(0.4110, z + 0.0300), (0.4300, z + 0.0300), (0.4300, z + 0.0130)], "x", -0.02, 0.02)
    grooves = [box("ring", (x0, y, z - 0.02), (x1, y + 0.0020, z + 0.0085)) for y in (0.3995, 0.4065) for x0, x1 in ((-0.02, -0.0118), (0.0118, 0.02))]
    b.add(cut(gas, slope, *grooves), "metal_black", round_by=0.0007)
    plug = [(0, 0.4080), (0.0050, 0.4080), (0.0050, 0.4165), (0.0043, 0.4175), (0.0018, 0.4175), (0.0018, 0.4150), (0, 0.4150)]
    b.add(lathe("gas_plug", plug, (0, 0, 0.0765), "y", 16), "steel")

    # muzzle brake: lathed body, three pairs of raked side ports, top ports, deep bore
    R, bore = S.MUZZLE_DEVICE_RADIUS, 0.0046
    device = [(0, m0 + 0.0030), (bore, m0 + 0.0030), (bore, m1 - 0.0022), (bore + 0.0022, m1), (R - 0.0012, m1), (R, m1 - 0.0012), (R, m0 + 0.0170),
              (R - 0.0014, m0 + 0.0150), (R - 0.0014, m0 + 0.0120), (R - 0.0004, m0 + 0.0105), (R - 0.0004, m0 - 0.0040), (R - 0.0022, m0 - 0.0060), (0, m0 - 0.0060)]
    brake = lathe("muzzle_device", device, (0, 0, z), "y", 20)
    ports = [extrude("port", slanted((m0 + 0.0255 + 0.0125 * i, z), 0.0062, 0.0125, 0.0045, 0.0016, 1), "x", -0.03, 0.03) for i in range(3)]
    ports += [extrude("top_port", rect((-0.0016, m0 + 0.0270 + 0.0125 * i), (0.0016, m0 + 0.0335 + 0.0125 * i), 0.0014, 2), "z", z, z + 0.03) for i in range(2)]
    ports += [box("flat", (x - 0.004, m0 - 0.0030, z - 0.02), (x + 0.004, m0 + 0.0085, z + 0.02)) for x in (-R - 0.0028, R + 0.0028)]
    b.add(cut(brake, *ports), "barrel")


# ------------------------------------------------------------------- furniture


def grip(b):
    # (distance down the grip, front y, back y, half width), in the raked grip frame
    stations = [(-0.006, 0.0050, -0.0530, 0.0125), (0.003, 0.0045, -0.0535, 0.0135), (0.012, 0.0015, -0.0480, 0.0142), (0.022, -0.0005, -0.0440, 0.0148),
                (0.034, 0.0010, -0.0430, 0.0152), (0.046, 0.0012, -0.0440, 0.0155), (0.058, -0.0012, -0.0455, 0.0155), (0.070, -0.0010, -0.0465, 0.0153),
                (0.082, 0.0012, -0.0465, 0.0151), (0.092, 0.0024, -0.0460, 0.0150), (0.1005, 0.0040, -0.0465, 0.0152)]
    count, power, rings = 24, 2.0 / 2.9, []          # superellipse: flat cheeks, round spine
    for depth, front, back, half in stations:
        ring = []
        for i in range(count):
            c, s = math.cos(2 * math.pi * i / count), math.sin(2 * math.pi * i / count)
            ring.append((math.copysign(half * abs(c) ** power, c), (front + back) / 2 + math.copysign((front - back) / 2 * abs(s) ** power, s), -depth))
        rings.append(ring)
    b.add(loft("grip", rings, GRIP_FRAME), "polymer")
    b.add(extrude("grip_plate", rect((-0.0158, -0.0472), (0.0158, 0.0050), 0.0085, 5), "z", -S.GRIP_LENGTH, -0.0995, GRIP_FRAME),
          "rubber", round_by=0.0012, segments=2)


def stock(b):
    y0, y1 = S.STOCK_Y
    z0, z1 = S.STOCK_Z
    plate = [(0.0, 0.0200), (0.0140, 0.0200), (0.0185, 0.0300), (0.0185, 0.0700), (0.0110, 0.0800), (0.0, 0.0800)]
    b.add(extrude("end_plate", _mirror(fillet(plate, [0, 0.004, 0.005, 0.006, 0.003, 0], 3)), "y", y1 - 0.0070, y1 + 0.0010),
          "metal_black", round_by=0.0008, segments=2)
    tube = [(0, y1 - 0.170), (0.0140, y1 - 0.170), (0.0140, y1 - 0.0250), (0, y1 - 0.0250)]
    b.add(lathe("buffer_tube", tube, (0, 0, 0.0540), "y", 16), "metal_black")

    # folding hinge: machined block, knuckles with a pin on the left, latch button on the right
    block = _mirror(fillet([(0.0, 0.0265), (0.0120, 0.0265), (0.0168, 0.0325), (0.0168, 0.0680), (0.0108, 0.0765), (0.0, 0.0765)], [0, 0.003, 0.003, 0.004, 0.003, 0], 2))
    block = extrude("hinge_block", block, "y", y1 - 0.0285, y1 - 0.0060)
    joint = extrude("joint", [(y1 - 0.0180, 0.0), (y1 - 0.0180, 0.1), (y1 - 0.0192, 0.1), (y1 - 0.0192, 0.0)], "x", -0.03, -0.0140)
    joint_right = extrude("joint", [(y1 - 0.0180, 0.0), (y1 - 0.0180, 0.1), (y1 - 0.0192, 0.1), (y1 - 0.0192, 0.0)], "x", 0.0140, 0.03)
    saddle = box("saddle", (-0.0060, y1 - 0.0250, 0.0735), (0.0060, y1 - 0.0095, 0.09))
    b.add(cut(block, joint, joint_right, saddle), "receiver", round_by=0.0007)
    knuckle = [(0, 0.0290), (0.0024, 0.0290), (0.0024, 0.0306), (0.0052, 0.0306), (0.0056, 0.0312), (0.0056, 0.0430), (0.0044, 0.0434), (0.0044, 0.0442), (0.0056, 0.0446),
               (0.0056, 0.0580), (0.0044, 0.0584), (0.0044, 0.0592), (0.0056, 0.0596), (0.0056, 0.0708), (0.0052, 0.0714), (0.0024, 0.0714), (0.0024, 0.0730), (0, 0.0730)]
    b.add(lathe("hinge", knuckle, (-0.0178, y1 - 0.0186, 0), "z", 16), "steel_dark")
    latch = extrude("latch", rect((y1 - 0.0250, 0.0440), (y1 - 0.0120, 0.0580), 0.003, 3), "x", 0.0150, 0.0196)
    b.add(cut(latch, *[box("ridge", (0.0190, y1 - 0.03, z), (0.03, y1, z + 0.0012)) for z in (0.0470, 0.0496, 0.0522)]), "steel_dark", round_by=0.0006)
    loop = extrude("sling_loop", fillet([(-0.0120, 0.0220), (-0.0300, 0.0290), (-0.0300, 0.0470), (-0.0120, 0.0520)], [0, 0.005, 0.005, 0], 4), "y", y1 - 0.0058, y1 - 0.0030)
    eye = fillet([(-0.0200, 0.0285), (-0.0268, 0.0315), (-0.0268, 0.0443), (-0.0200, 0.0465)], 0.0025, 3)
    b.add(cut(loop, extrude("loop_eye", eye, "y", -0.2, 0.0)), "steel_dark", round_by=0.0008)

    # polymer shell: collar behind the hinge, chamfered shoulders like the receiver, ribbed front
    collar = _mirror(fillet([(0.0, 0.0235), (0.0130, 0.0235), (0.0186, 0.0300), (0.0186, 0.0700), (0.0120, 0.0795), (0.0, 0.0795)], [0, 0.003, 0.003, 0.004, 0.003, 0], 2))
    b.add(extrude("stock_collar", collar, "y", y1 - 0.0350, y1 - 0.0292), "metal_black", round_by=0.0010)
    side = [(y0 + 0.010, z1 - 0.003), (y0 + 0.010, z0 + 0.002), (y0 + 0.028, z0), (y0 + 0.075, -0.0080), (y0 + 0.140, 0.0180),
            (y1 - 0.0342, 0.0258), (y1 - 0.0342, 0.0770), (y1 - 0.0420, z1 - 0.003)]
    body = extrude("stock", fillet(side, [0.002, 0.002, 0.008, 0.02, 0.02, 0.003, 0.003, 0.004], 3), "x", -0.0180, 0.0180)
    shoulders = _mirror([(0.0, -0.06), (0.0120, -0.06), (0.0180, -0.05), (0.0180, 0.0700), (0.0112, z1 - 0.003), (0.0, z1 - 0.003)])
    body = intersect(body, extrude("shoulders", shoulders, "y", y0, y1))
    window = [(y0 + 0.030, -0.0190), (y0 + 0.068, 0.0070), (y0 + 0.122, 0.0315), (y0 + 0.030, 0.0315)]
    cutters = [extrude("stock_window", fillet(window, [0.005, 0.01, 0.005, 0.005], 3), "x", -0.03, 0.03)]
    for side_x in (-1, 1):
        lo, hi = sorted((side_x * 0.0166, side_x * 0.03))
        for i in range(2):
            cutters.append(extrude("feather", slanted((y0 + 0.100 + 0.024 * i, 0.0580), 0.0130, 0.0230, 0.0090, 0.002, 1), "x", lo, hi))
        for i in range(3):
            cutters.append(extrude("rib", slanted((y1 - 0.0435 - 0.0052 * i, 0.0490), 0.0022, 0.0300, 0.0, 0.0009, 1), "x", lo, hi))
    b.add(cut(body, *cutters), "polymer", round_by=0.0020)
    cheek = [(0.0, z1 - 0.010), (0.0190, z1 - 0.010), (0.0165, z1 + 0.0010), (0.0100, z1 + 0.0045), (0.0, z1 + 0.0045)]
    b.add(extrude("cheek", _mirror(fillet(cheek, [0, 0.001, 0.006, 0.006, 0], 3)), "y", y0 + 0.022, y1 - 0.0560), "rubber", round_by=0.0015, segments=2)
    pad = extrude("butt_pad", rect((-0.0190, z0 - 0.002), (0.0190, z1 + 0.002), 0.010, 4), "y", y0, y0 + 0.0125)
    ribs = [box("rib", (-0.03, y0 - 0.01, z0 + 0.014 + 0.0230 * i), (0.03, y0 + 0.0020, z0 + 0.0225 + 0.0230 * i)) for i in range(5)]
    b.add(cut(pad, *ribs), "rubber")


# ---------------------------------------------------------------- moving parts


def magazine(b):
    """Built in the raked frame of the well: local z = 0 at the mouth, +z into the receiver."""
    def add(obj, surface, **finish):
        return b.add(obj, surface, node=S.MAGAZINE, **finish)

    lean = math.cos(math.radians(S.MAG_RAKE_DEG))
    top, bottom = S.MAG_INSERT_DEPTH / lean, (S.MAG_BOTTOM_Z - S.MAGWELL_MOUTH_Z) / lean
    hx, hy = S.MAG_SECTION[0] / 2, S.MAG_SECTION[1] / 2
    half = S.ROUND_LENGTH / 2
    shell = extrude("mag_shell", rect((-hx, -hy), (hx, hy), 0.0030, 3), "z", -0.0110, top - 0.0035, MAG_FRAME)
    nose = [(0.0080, top + 0.01), (0.0080, top - 0.0030), (0.0200, top - 0.0095), (0.0400, top - 0.0095), (0.0400, top + 0.01)]
    shell = cut(shell, box("mag_cavity", (-0.0100, -half - 0.0008, top - 0.0240), (0.0100, half + 0.0008, top + 0.01), MAG_FRAME),
                extrude("mag_nose", nose, "x", -0.03, 0.03, MAG_FRAME))
    add(shell, "mag_metal", round_by=0.0003)       # its end walls are only 0.7 mm thick
    for side in (-1, 1):                             # feed lips curl over the top round
        lip = [(hx - 0.0004, top - 0.0060), (hx - 0.0004, top - 0.0012), (0.0100, top + 0.0004), (0.0066, top), (0.0061, top - 0.0010), (0.0092, top - 0.0014),
               (0.0100, top - 0.0032), (0.0100, top - 0.0060)]
        add(extrude("feed_lip", [(side * x, z) for x, z in lip], "y", -hy + 0.0010, 0.0060, MAG_FRAME), "mag_metal", round_by=0.0003)
    add(box("mag_back", (-hx + 0.0015, -hy + 0.0004, top - 0.0100), (hx - 0.0015, -hy + 0.0026, top - 0.0005), MAG_FRAME), "mag_metal", round_by=0.0004)

    # polymer sleeve below the well with feather recesses, front ribs and witness holes
    sx, sy = hx + 0.0016, hy + 0.0018
    sleeve = extrude("mag_sleeve", rect((-sx, -sy), (sx, sy), 0.0045, 4), "z", bottom + 0.0030, -0.0075, MAG_FRAME)
    cutters = []
    for side in (-1, 1):
        lo, hi = sorted((side * (sx - 0.0011), side * (sx + 0.01)))
        for i in range(5):
            z = -0.0250 - 0.0190 * i
            feather = fillet([(-0.0130, z - 0.0065), (0.0240, z - 0.0020), (0.0240, z + 0.0100), (-0.0130, z + 0.0055)], 0.0020, 1)
            cutters.append(extrude("feather", feather, "x", lo, hi, MAG_FRAME))
        lo, hi = sorted((side * (sx - 0.0034), side * (sx + 0.01)))
        for i in range(4):
            cutters.append(extrude("witness", ngon(0.0027, 10, (-0.0205, -0.0290 - 0.0210 * i)), "x", lo, hi, MAG_FRAME))
            d = sx - 0.0016
            add(lathe("witness_round", [(0, d - 0.0030), (0.0030, d - 0.0030), (0.0030, d - 0.0012), (0.0018, d - 0.0002), (0, d)],
                      (0, -0.0205, -0.0290 - 0.0210 * i), "x" if side > 0 else "-x", 8, MAG_FRAME), "brass")
    for i in range(7):
        z = -0.0220 - 0.0130 * i
        cutters.append(box("rib", (-0.0075, sy - 0.0012, z - 0.0055), (0.0075, sy + 0.01, z), MAG_FRAME))
    add(cut(sleeve, *cutters), "mag_polymer", round_by=0.0006)
    toe = [(-sy - 0.0010, bottom + 0.0055), (-sy - 0.0010, bottom), (sy + 0.0040, bottom), (sy + 0.0040, bottom + 0.0055), (sy + 0.0010, bottom + 0.0085),
           (-sy - 0.0010, bottom + 0.0085)]
    plate = extrude("mag_floor", fillet(toe, [0, 0.0015, 0.0025, 0.0015, 0.001, 0], 3), "x", -sx - 0.0013, sx + 0.0013, MAG_FRAME)
    lines = [box("floor_line", (-0.03, y, bottom - 0.01), (0.03, y + 0.0020, bottom + 0.0012), MAG_FRAME) for y in (-0.0120, 0.0100)]
    add(cut(plate, *lines), "rubber", round_by=0.0010, segments=2)

    # two staggered cartridges; the lower one fills the view past the top round
    r = S.ROUND_DIAMETER / 2
    q = r - 0.0017                                   # bullet radius
    case = [(0, -half + 0.0006), (0.0021, -half + 0.0006), (0.0021, -half), (r - 0.0004, -half), (r, -half + 0.0004), (r, -half + 0.0012),
            (r - 0.0009, -half + 0.0016), (r - 0.0009, -half + 0.0026), (r, -half + 0.0036), (r - 0.0002, half - 0.0215), (r - 0.0014, half - 0.0180),
            (r - 0.0014, half - 0.0140), (0, half - 0.0140)]
    bullet = [(0, half - 0.0150), (q, half - 0.0150), (q, half - 0.0110), (q * 0.93, half - 0.0075), (q * 0.74, half - 0.0042), (q * 0.46, half - 0.0014),
              (q * 0.22, half), (0, half)]
    for x, drop, tilt in ((-0.0008, 0.0036, 2.0), (0.0042, 0.0118, 0.5)):
        frame = MAG_FRAME @ Matrix.Translation((x, -0.0002, top - drop)) @ Matrix.Rotation(math.radians(tilt), 4, "X")
        add(lathe("case", case, (0, 0, 0), "y", 18, frame), "brass")
        add(lathe("bullet", bullet, (0, 0, 0), "y", 18, frame), "copper")
    add(box("follower", (-0.0098, -half, top - 0.0262), (0.0098, half, top - 0.0205), MAG_FRAME), "rubber")


def bolt(b):
    def add(obj, surface, **finish):
        return b.add(obj, surface, node=S.BOLT, **finish)

    y, z = S.BOLT_ORIGIN[1], S.BORE_Z
    section = [(0.0, z - 0.0118), (0.0080, z - 0.0118), (0.0128, z - 0.0060), (0.0128, z + 0.0075), (0.0085, z + 0.0125), (0.0, z + 0.0125)]
    carrier = extrude("carrier", _mirror(fillet(section, [0, 0.002, 0.003, 0.003, 0.002, 0], 3)), "y", y - 0.1130, y - 0.0130)
    cutters = [extrude("serration", slanted((y - 0.0780 + 0.0055 * i, z), 0.0026, 0.0130, 0.0040), "x", 0.0116, 0.02) for i in range(7)]
    cutters.append(extrude("relief", rect((y - 0.0400, z - 0.0040), (y - 0.0180, z + 0.0040), 0.0035, 3), "x", 0.0112, 0.02))
    add(cut(carrier, *cutters), "steel", round_by=0.0006)
    head = [(0, y - 0.0160), (0.0095, y - 0.0160), (0.0095, y - 0.0080), (0.0080, y - 0.0075), (0.0080, y - 0.0050), (0.0090, y - 0.0045), (0.0090, y - 0.0005),
            (0.0085, y), (0.0050, y), (0.0050, y - 0.0016), (0, y - 0.0016)]
    add(lathe("bolt_head", head, (0, 0, z), "y", 24), "steel")
    add(box("extractor", (0.0070, y - 0.0220, z - 0.0022), (0.0102, y - 0.0004, z + 0.0022)), "steel_dark", round_by=0.0005)


def charging_handle(b):
    """Slide strip behind the slot (closes it when forward), stem through the slot, fluted knob."""
    def add(obj, surface, **finish):
        return b.add(obj, surface, node=S.CHARGING_HANDLE, **finish)

    x, y, z = S.HANDLE_ORIGIN
    tip = -x + S.HANDLE_KNOB_LENGTH
    add(box("strip", (-0.0164, y - 0.0980, z - 0.0052), (-0.0146, y + 0.0110, z + 0.0050)), "steel", round_by=0.0004)
    add(extrude("stem", rect((y - 0.0055, z - 0.0031), (y + 0.0055, z + 0.0031), 0.0025, 3), "x", x - 0.0065, -0.0155), "steel", round_by=0.0004)
    rings = [[(-d, p, q) for p, q in _fluted(0.0076 * k, 0.0069 * k, 40, (y, z))]
             for d, k in ((tip - 0.0145, 0.86), (tip - 0.0130, 0.94), (tip - 0.0030, 1.0), (tip - 0.0008, 0.95), (tip, 0.86))]
    dish = lathe("dish", [(0, tip - 0.0012), (0.0030, tip - 0.0012), (0.0042, tip + 0.0002), (0.0042, tip + 0.01), (0, tip + 0.01)], (0, y, z), "-x", 24)
    add(cut(loft("knob", rings), dish), "metal_black", round_by=0.0003)
    collar = [(0, -x + 0.0024), (0.0062, -x + 0.0024), (0.0068, -x + 0.0030), (0.0068, tip - 0.0145), (0.0058, tip - 0.0135), (0, tip - 0.0135)]
    add(lathe("knob_collar", collar, (0, y, z), "-x", 28), "accent")


def trigger(b):
    _, y, z = S.TRIGGER_PIVOT
    front = [(0.0040, 0.0040), (0.0036, -0.0060), (0.0012, -0.0140), (0.0010, -0.0210), (0.0040, -0.0290)]      # concave face for the finger
    rear = [(0.0010, -0.0302), (-0.0030, -0.0220), (-0.0040, -0.0140), (-0.0044, -0.0060), (-0.0050, 0.0040)]
    blade = fillet([(y + p, z + q) for p, q in front + rear], [0, 0.004, 0.006, 0.006, 0.0012, 0.002, 0.006, 0.006, 0.004, 0], 2)
    b.add(extrude("trigger_blade", blade, "x", -0.0034, 0.0034), "steel_dark", node=S.TRIGGER, round_by=0.0010, segments=2)


def selector(b):
    _, y, z = S.SELECTOR_ORIGIN
    hub = [(0, 0.0180), (0.0062, 0.0180), (0.0062, 0.0238), (0.0054, 0.0246), (0.0020, 0.0246), (0.0020, 0.0236), (0, 0.0236)]
    b.add(lathe("selector_hub", hub, (0, y, z), "-x", 28), "steel_dark", node=S.SELECTOR)
    arm = [(y - 0.0040, z - 0.0046), (y + 0.0165, z - 0.0030), (y + 0.0190, z + 0.0010), (y + 0.0165, z + 0.0034), (y - 0.0040, z + 0.0046)]
    lever = extrude("selector_arm", fillet(arm, [0, 0.002, 0.002, 0.002, 0], 3), "x", -0.0240, -0.0212)
    shelf = [(y + 0.0090, z - 0.0034), (y + 0.0172, z - 0.0027), (y + 0.0186, z + 0.0010), (y + 0.0166, z + 0.0032), (y + 0.0090, z + 0.0036)]
    ridges = [box("ridge", (-0.03, y + 0.0105 + 0.0022 * i, z - 0.01), (-0.0260, y + 0.0115 + 0.0022 * i, z + 0.01)) for i in range(3)]
    shelf = cut(extrude("selector_shelf", fillet(shelf, 0.0012, 2), "x", -0.0268, -0.0230), *ridges)
    b.add(union(lever, shelf), "steel_dark", node=S.SELECTOR, round_by=0.0005)


def build_parts():
    b = Builder()
    for make in (upper_receiver, lower_receiver, top_rail, backup_sights, optic, handguard, barrel_group, grip, stock,
                 magazine, bolt, charging_handle, trigger, selector):
        make(b)
    return b.parts

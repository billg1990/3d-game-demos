"""Small original low-poly spacecraft, about 11 m long, nose along Blender +Y (glTF -Z)."""

import math

from mathutils import Matrix, Vector

from bl_common import Kit, make_material, place

SECTION = 12  # points per fuselage ring


def materials():
    return {
        "hull": make_material("hull_white", (0.66, 0.67, 0.68), 0.15, 0.42),
        "dark": make_material("hull_dark", (0.060, 0.066, 0.078), 0.45, 0.50),
        "accent": make_material("accent_orange", (0.78, 0.20, 0.035), 0.10, 0.42),
        "metal": make_material("engine_metal", (0.42, 0.42, 0.44), 1.0, 0.38),
        "glass": make_material("canopy_glass", (0.010, 0.018, 0.034), 0.0, 0.05),
        "glow": make_material("engine_glow", (0.02, 0.05, 0.08), 0.0, 0.5,
                              emission=(0.25, 0.68, 1.0), strength=3.0),
    }


def section(y, half_width, half_height, z, square):
    """Superellipse ring; square=1 is an ellipse, larger is boxier."""
    ring = []
    for i in range(SECTION):
        a = 2 * math.pi * (i + 0.5) / SECTION
        c, s = math.cos(a), math.sin(a)
        ring.append((half_width * math.copysign(abs(c) ** (1 / square), c), y,
                     z + half_height * math.copysign(abs(s) ** (1 / square), s)))
    return ring


def build_fuselage(kit):
    stations = [  # y, half width, half height, z, squareness
        (5.60, 0.10, 0.07, -0.16, 1.0), (5.25, 0.30, 0.19, -0.14, 1.1), (4.30, 0.56, 0.36, -0.08, 1.3),
        (4.12, 0.60, 0.39, -0.07, 1.3), (2.60, 0.86, 0.60, 0.02, 1.5), (0.80, 1.02, 0.76, 0.08, 1.7),
        (0.55, 1.03, 0.77, 0.08, 1.7), (-2.60, 1.06, 0.78, 0.08, 1.8), (-2.85, 0.98, 0.70, 0.08, 1.8),
        (-3.10, 0.98, 0.70, 0.08, 1.8), (-4.10, 0.80, 0.58, 0.08, 1.8),
    ]
    _, faces = kit.loft([section(*s) for s in stations], "hull")
    accent, dark = kit.slot["accent"], kit.slot["dark"]
    for k in range(len(stations) - 1):
        for i in range(SECTION):
            face = faces[k * SECTION + i]
            below = 6 <= i <= 10
            if k in (2, 5):
                face.material_index = accent
            elif below or k in (0, 8, 9):
                face.material_index = dark
    for cap in faces[-2:]:
        cap.material_index = dark
    # dorsal spine and belly keel with raised modules
    kit.box((0.62, 3.0, 0.30), "dark", Matrix.Translation((0, -1.45, 0.90)), 0.07)
    for y in (-0.55, -1.40, -2.25):
        kit.box((0.44, 0.62, 0.12), "hull", Matrix.Translation((0, y, 1.09)), 0.035)
    kit.box((0.9, 3.4, 0.22), "metal", Matrix.Translation((0, -1.1, -0.72)), 0.06)
    for y in (0.0, -1.1, -2.2):
        kit.box((0.62, 0.7, 0.12), "dark", Matrix.Translation((0, y, -0.86)), 0.03)
    # central rocket
    aft = place((0, -4.05, 0.08), (0, -1, 0))
    kit.lathe([(0.44, -0.05), (0.36, 0.12), (0.46, 0.40), (0.54, 0.72), (0.49, 0.72), (0.38, 0.36),
               (0, 0.30)], "metal", aft, 20)
    kit.lathe([(0.37, 0.30), (0.37, 0.37), (0, 0.42)], "glow", aft, 20)


def build_canopy(kit):
    rings = []
    for y, w, h, z in ((3.95, 0.05, 0.03, 0.27), (3.55, 0.34, 0.22, 0.29), (2.85, 0.50, 0.42, 0.34),
                       (2.05, 0.54, 0.50, 0.42), (1.35, 0.46, 0.44, 0.52), (0.95, 0.30, 0.28, 0.62)):
        rings.append([(w * math.cos(a), y, z + h * math.sin(a))
                      for a in (math.pi * i / 8 for i in range(9))])
    kit.loft(rings, "glass")
    for k in (2, 4):  # canopy frames: thin arches just outside the glass
        rows = []
        for dy, grow in ((-0.05, 0.0), (-0.05, 0.035), (0.05, 0.035), (0.05, 0.0)):
            centre = Vector((0, 0, rings[k][0][2]))
            rows.append([(p[0] * (1 + grow / 0.4), p[1] + dy, centre.z + (p[2] - centre.z) * (1 + grow / 0.4))
                         for p in rings[k]])
        arch = [[rows[r][i] for r in range(4)] for i in range(9)]
        kit.loft(arch, "hull")
    kit.box((0.36, 1.5, 0.26), "hull", Matrix.Translation((0, 0.42, 0.86)), 0.08)


def airfoil(x, z, lead, trail, thickness):
    chord = lead - trail
    return [(x, lead, z), (x, lead - 0.22 * chord, z + thickness / 2),
            (x, trail + 0.25 * chord, z + thickness / 2), (x, trail, z),
            (x, trail + 0.25 * chord, z - thickness / 2), (x, lead - 0.22 * chord, z - thickness / 2)]


def build_side(kit, s):
    wing = [airfoil(s * 0.85, 0.00, 1.10, -3.30, 0.34), airfoil(s * 2.05, -0.12, -0.45, -3.55, 0.25),
            airfoil(s * 2.25, -0.14, -0.70, -3.60, 0.24), airfoil(s * 4.00, -0.38, -2.70, -4.05, 0.11)]
    _, faces = kit.loft(wing, "hull")
    for i in range(6):
        faces[6 + i].material_index = kit.slot["accent"]
        if i in (0, 5):  # leading edge
            faces[i].material_index = faces[12 + i].material_index = kit.slot["dark"]
    # wing-tip pod with running light, trailing-edge flap
    pod = place((s * 4.02, -1.95, -0.38), (0, -1, 0))
    kit.lathe([(0, -0.55), (0.06, -0.35), (0.11, 0.0), (0.12, 1.75), (0.07, 2.25), (0, 2.28)], "dark", pod, 10)
    kit.lathe([(0.115, 0.30), (0.135, 0.34), (0.135, 0.50), (0.115, 0.54)], "accent", pod, 10)
    kit.box((1.15, 0.16, 0.07), "dark", Matrix.Translation((s * 2.95, -3.80, -0.24))
            @ Matrix.Rotation(s * 0.135, 4, "Y") @ Matrix.Rotation(-s * 0.26, 4, "Z"), 0.02)

    # engine nacelle on a stub above the wing root
    kit.box((0.75, 1.9, 0.26), "dark", Matrix.Translation((s * 1.25, -2.55, 0.30)), 0.06)
    nacelle = place((s * 1.72, -0.95, 0.42), (0, -1, 0))
    kit.lathe([(0, 0.34), (0.36, 0.30), (0.39, 0.02), (0.44, 0.0), (0.53, 0.14), (0.58, 0.55),
               (0.58, 1.30)], "hull", nacelle, 18)
    kit.lathe([(0.24, 0.26), (0.10, 0.10), (0, 0.04)], "dark", nacelle, 14)
    kit.lathe([(0.595, 1.22), (0.595, 1.50)], "accent", nacelle, 18)
    kit.lathe([(0.575, 1.45), (0.575, 2.55), (0.50, 2.75)], "dark", nacelle, 18)
    kit.lathe([(0.50, 2.70), (0.47, 3.05), (0.39, 3.45), (0.34, 3.45), (0.40, 3.05), (0, 2.98)],
              "metal", nacelle, 18)
    kit.lathe([(0.385, 2.97), (0.37, 3.10), (0, 3.18)], "glow", nacelle, 18)
    for k in range(4):  # cooling fins
        kit.box((0.05, 0.95, 0.14), "metal", Matrix.Translation((s * 1.72, -2.95, 0.42))
                @ Matrix.Rotation(math.radians(s * (-55 + 38 * k)), 4, "Y") @ Matrix.Translation((0, 0, 0.60)), 0.012)

    # canted tail fin
    lean = Vector((s * 0.42, 0, 1)).normalized()
    root = Vector((s * 0.62, 0, 0.62))
    fin = []
    for t, lead, trail, thick in ((0, -2.3, -4.0, 0.13), (1.05, -3.25, -4.45, 0.09), (1.40, -3.62, -4.60, 0.06)):
        base = root + lean * t
        across = Vector((lean.z, 0, -lean.x)) * thick / 2
        chord = lead - trail
        fin.append([(base.x, lead, base.z),
                    *[(base.x + g * across.x, y, base.z + g * across.z) for g, y in (
                        (1, lead - 0.25 * chord), (1, trail + 0.2 * chord))],
                    (base.x, trail, base.z),
                    *[(base.x + g * across.x, y, base.z + g * across.z) for g, y in (
                        (-1, trail + 0.2 * chord), (-1, lead - 0.25 * chord))]])
    _, faces = kit.loft(fin, "hull")
    for face in faces[6:12] + faces[13:14]:
        face.material_index = kit.slot["accent"]
    # nose sensors / manoeuvring thrusters
    kit.box((0.10, 0.34, 0.16), "metal", Matrix.Translation((s * 0.70, 3.45, 0.02)), 0.025)
    kit.tube((s * 0.30, 4.7, -0.28), (s * 0.30, 5.9, -0.28), 0.028, "metal", 6, end_radius=0.018)


def build(name, work_dir):
    kit = Kit(materials())
    build_fuselage(kit)
    build_canopy(kit)
    for side in (-1, 1):
        build_side(kit, side)
    return kit.to_object(name, smooth_angle=32.0)

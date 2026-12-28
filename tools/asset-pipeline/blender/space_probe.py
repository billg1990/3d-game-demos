"""Original deep-space probe, assembled from parametric primitives.

Dish boresight is Blender +Y, which exports as glTF -Z.  Pivot = bus centre.
Layout (Blender axes): dish +Y, RTG boom -X, magnetometer truss +X, instrument
platform -Z, propulsion -Y.
"""

import math

from mathutils import Matrix, Vector

from bl_common import Kit, foil_normal_map, image_from_array, make_material, place

DISH_RADIUS = 1.85
FOCAL_LENGTH = 1.25
DISH_BASE = 0.62  # y of the dish vertex
BUS_SIDES = 10
BUS_RADIUS = 0.86  # to the corners
BUS_HALF_DEPTH = 0.30


def dish_height(radius):
    return radius * radius / (4 * FOCAL_LENGTH)


def materials(work_dir):
    foil = image_from_array(foil_normal_map(), f"{work_dir}/foil_normal.jpg", "Non-Color")
    return {
        "white": make_material("white_dish", (0.80, 0.79, 0.76), 0.0, 0.48),
        "gold": make_material("gold_foil", (0.93, 0.58, 0.20), 1.0, 0.30, normal_image=foil),
        "dark": make_material("dark_metal", (0.055, 0.057, 0.064), 0.75, 0.52),
        "alu": make_material("bare_aluminium", (0.74, 0.75, 0.77), 1.0, 0.36),
        "glass": make_material("lens_glass", (0.012, 0.016, 0.035), 0.0, 0.06),
    }


def build_dish(kit):
    axis = place((0, DISH_BASE, 0), (0, 1, 0))
    radii = [0.10, 0.45, 0.80, 1.12, 1.40, 1.64, DISH_RADIUS]
    thickness = 0.035
    front = [(r, dish_height(r)) for r in radii]
    back = [(r, dish_height(r) - thickness) for r in reversed(radii)]
    kit.lathe(front + back, "white", axis, 56, close=True)
    # rolled rim
    rim_z, rim = dish_height(DISH_RADIUS) - thickness / 2, 0.032
    ring = [(DISH_RADIUS + rim * math.cos(a), rim_z + rim * math.sin(a))
            for a in (math.pi / 3 * i for i in range(6))]
    kit.lathe(ring, "alu", axis, 56, close=True)
    # back-side ribs follow the paraboloid, plus one stiffening ring
    for i in range(12):
        angle = 2 * math.pi * (i + 0.5) / 12
        out = Vector((math.cos(angle), math.sin(angle), 0))
        side = Vector((-out.y, out.x, 0)) * 0.014
        rings = []
        for r in (0.30, 0.75, 1.15, 1.50, 1.80):
            top = dish_height(r) - thickness + 0.004
            deep = top - 0.11 * (1.0 - 0.75 * (r / DISH_RADIUS))
            base = out * r
            rings.append([(*(base + side).xy, top), (*(base - side).xy, top),
                          (*(base - side).xy, deep), (*(base + side).xy, deep)])
        kit.loft(rings, "alu", axis)
    r, z = 1.15, dish_height(1.15) - thickness - 0.05
    kit.lathe([(r - 0.025, z - 0.03), (r + 0.025, z - 0.03), (r + 0.025, z + 0.035),
               (r - 0.025, z + 0.035)], "alu", axis, 40, close=True)

    # Cassegrain feed: horn at the vertex, tripod-mounted sub-reflector near focus
    kit.lathe([(0.21, -0.12), (0.21, 0.10), (0.15, 0.16), (0.11, 0.42), (0.15, 0.56),
               (0.125, 0.56), (0.08, 0.44), (0, 0.42)], "gold", axis, 20)
    sub_z = FOCAL_LENGTH - 0.13
    kit.lathe([(0, sub_z - 0.055), (0.13, sub_z - 0.035), (0.25, sub_z + 0.03), (0.26, sub_z + 0.06),
               (0.12, sub_z + 0.13), (0.12, sub_z + 0.24), (0, sub_z + 0.24)], "white", axis, 28)
    for i in range(3):
        angle = math.pi / 2 + 2 * math.pi * i / 3
        foot, head = (Vector((r * math.cos(angle), r * math.sin(angle), z))
                      for r, z in ((1.28, dish_height(1.28) - 0.01), (0.235, sub_z + 0.045)))
        kit.tube(axis @ foot, axis @ head, 0.021, "alu", 6)
        kit.lathe([(0.055, 0), (0.045, 0.03)], "alu", axis @ Matrix.Translation(foot), 8)


def build_bus(kit):
    axis = place((0, 0, 0), (0, 1, 0))
    d, r = BUS_HALF_DEPTH, BUS_RADIUS
    kit.lathe([(r - 0.05, -d), (r, -d + 0.04), (r, d - 0.04), (r - 0.05, d)],
              "dark", axis, BUS_SIDES, phase=math.pi / BUS_SIDES)
    face_distance = r * math.cos(math.pi / BUS_SIDES)
    face_width = 2 * r * math.sin(math.pi / BUS_SIDES)
    for i in range(BUS_SIDES):
        angle = 2 * math.pi * i / BUS_SIDES
        normal = Vector((math.cos(angle), 0, math.sin(angle)))
        panel = place(normal * face_distance, normal, (0, 1, 0))
        width, height = face_width - 0.08, 2 * d - 0.12
        if i % 5 == 2:  # thermal louvres
            kit.box((width, height, 0.03), "dark", panel)
            for k in range(7):
                y = (k - 3) * height / 7.6
                kit.box((width - 0.04, 0.052, 0.008), "alu",
                        panel @ Matrix.Translation((0, y, 0.032)) @ Matrix.Rotation(0.45, 4, "X"))
        elif i % 5 == 4:  # white electronics bay with bolted cover
            kit.box((width, height, 0.05), "white", panel, 0.010)
            kit.box((width * 0.55, height * 0.45, 0.07), "alu",
                    panel @ Matrix.Translation((0, 0.05, 0.015)), 0.010)
        else:
            kit.box((width, height, 0.07), "gold", panel, 0.018)
    # adapter between bus and dish: short cone plus six V-struts
    kit.lathe([(0.50, d), (0.34, DISH_BASE - 0.02)], "gold", axis, 20)
    for i in range(12):
        a0 = 2 * math.pi * ((i // 2) + 0.5) / 6
        a1 = a0 + (1 if i % 2 else -1) * math.pi / 6 * 0.9
        z1 = dish_height(1.12) + DISH_BASE - 0.09
        kit.tube(axis @ Vector((0.72 * math.cos(a0), 0.72 * math.sin(a0), d - 0.02)),
                 axis @ Vector((1.12 * math.cos(a1), 1.12 * math.sin(a1), z1)), 0.019, "alu", 6)


def build_propulsion(kit):
    aft = place((0, -BUS_HALF_DEPTH, 0), (0, -1, 0))
    # tank dome in foil, thrust ring, main nozzle (thin closed shell)
    dome = [(0.52, -0.02)] + [(0.50 * math.cos(a), 0.05 + 0.34 * math.sin(a))
                              for a in (math.radians(x) for x in (0, 18, 36, 54, 70))]
    kit.lathe(dome, "gold", aft, 24)
    kit.lathe([(0.60, -0.02), (0.60, 0.05), (0.53, 0.07), (0.53, -0.02)], "alu", aft, 24, close=True)
    kit.lathe([(0.10, 0.34), (0.055, 0.44), (0.10, 0.53), (0.155, 0.66), (0.185, 0.78),
               (0.172, 0.78), (0.14, 0.66), (0.085, 0.53), (0, 0.46)], "dark", aft, 20)
    for i in range(4):  # attitude thruster clusters
        angle = math.radians(54 + 72 * i + (18 if i > 1 else 0))
        out = Vector((math.cos(angle), 0, math.sin(angle)))
        side = Vector((0, 1, 0)).cross(out)
        root = out * 0.74 + Vector((0, -BUS_HALF_DEPTH, 0))
        pod = root + Vector((0, -0.15, 0)) + out * 0.10
        kit.tube(root, pod, 0.022, "alu", 6)
        kit.box((0.13, 0.13, 0.13), "gold", place(pod, out, (0, 1, 0)), 0.016)
        for direction in (out, side, -side, Vector((0, -1, 0))):
            kit.lathe([(0.016, 0.05), (0.018, 0.085), (0.042, 0.155), (0.035, 0.155), (0, 0.10)],
                      "dark", place(pod, direction), 10)


def build_rtg_boom(kit):
    direction = Vector((-1.0, -0.10, -0.16)).normalized()
    start, stack = Vector((-0.74, 0, -0.05)), 1.75
    end = start + direction * stack
    kit.truss(start, end, 0.24, 5, 0.014, "alu")
    for i in range(3):
        frame = place(end + direction * (0.04 + i * 0.52), direction)
        kit.lathe([(0.10, 0), (0.135, 0.02), (0.135, 0.44), (0.10, 0.46)], "dark", frame, 16)
        kit.lathe([(0.075, 0.45), (0.075, 0.53)], "alu", frame, 12)
        for k in range(8):
            spin = Matrix.Rotation(2 * math.pi * k / 8, 4, "Z")
            kit.solid([(0.12, -0.006, 0.03), (0.27, -0.006, 0.07), (0.27, -0.006, 0.39), (0.12, -0.006, 0.43),
                       (0.12, 0.006, 0.03), (0.27, 0.006, 0.07), (0.27, 0.006, 0.39), (0.12, 0.006, 0.43)],
                      [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)],
                      "dark", frame @ spin)
    kit.lathe([(0.12, -0.02), (0.12, 0.03)], "alu", place(end, direction), 16)


def build_magnetometer(kit):
    direction = Vector((1.0, -0.22, 0.20)).normalized()
    start = Vector((0.76, -0.05, 0.06))
    length = 6.6
    kit.lathe([(0.17, -0.10), (0.17, 0.22), (0.14, 0.26)], "alu", place(start, direction), 14)
    kit.truss(start + direction * 0.24, start + direction * length, 0.19, 20, 0.011, "alu")
    for t, size in ((0.56, 0.17), (1.0, 0.20)):
        frame = place(start + direction * (length * t + (0.06 if t == 1 else 0)), direction)
        kit.box((size, size, size * 1.25), "gold", frame, 0.018)


def build_instruments(kit):
    direction = Vector((0.30, -0.42, -1.0)).normalized()
    start = Vector((0.0, -0.05, -0.74))
    end = start + direction * 1.15
    kit.truss(start, end, 0.20, 4, 0.014, "alu", up=(0, 1, 0))
    kit.lathe([(0.09, -0.02), (0.09, 0.14)], "dark", place(end, direction), 14)
    deck = place(end + direction * 0.18, direction, (0, 1, 0))
    kit.box((0.78, 0.46, 0.07), "alu", deck, 0.010)
    below = deck @ Matrix.Translation((0, 0, 0.035))
    kit.box((0.26, 0.36, 0.24), "gold", below @ Matrix.Translation((-0.23, 0, 0.12)), 0.018)
    kit.box((0.18, 0.24, 0.16), "white", below @ Matrix.Translation((0.27, -0.07, 0.08)), 0.012)
    # two telescopes looking sideways (local +Y): hollow barrel, recessed lens
    for x, radius, length, colour in ((0.03, 0.085, 0.52, "dark"), (0.29, 0.052, 0.34, "alu")):
        barrel = below @ Matrix.Translation((x, -length * 0.45, 0.10 + (0.16 if x > 0.2 else 0))) \
            @ Matrix.Rotation(-math.pi / 2, 4, "X")
        kit.lathe([(radius * 0.8, 0), (radius, 0.03), (radius, length), (radius * 0.86, length),
                   (radius * 0.86, length - 0.07), (0, length - 0.07)], colour, barrel, 18)
        kit.lathe([(radius * 0.84, length - 0.08), (radius * 0.6, length - 0.055), (0, length - 0.045)],
                  "glass", barrel, 18)
    # star tracker pair on the bus and two long plasma-wave whips
    for x in (-0.16, 0.16):
        frame = place((x, 0.02, 0.83), (x * 1.6, -0.25, 1))
        kit.lathe([(0.055, -0.05), (0.055, 0.10), (0.085, 0.22), (0.075, 0.22), (0, 0.11)], "dark", frame, 14)
        kit.tube((x * 2.6, -0.16, 0.74), (x * 13, -1.0, 3.3), 0.012, "alu", 5, end_radius=0.006)
        kit.lathe([(0.04, -0.06), (0.04, 0.07), (0.02, 0.12)], "alu",
                  place((x * 2.6, -0.16, 0.74), (x * 10.4, -0.84, 2.56)), 10)


def build(name, work_dir):
    kit = Kit(materials(work_dir))
    for part in (build_dish, build_bus, build_propulsion, build_rtg_boom,
                 build_magnetometer, build_instruments):
        part(kit)
    return kit.to_object(name, uv_tile=0.5)

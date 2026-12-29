"""Three small assets that ship next to rifle.glb: a fired casing, a spare magazine, a muzzle-flash sheet.

    build(nodes, work_dir, out_dir) -> dict      value of "extras" in rifle.meta.json

build.py calls this after rifle.glb has been written, in the same Blender session.  The magazine is the one
of the rifle, exactly as rifle_model.build() returned it, with its part of the atlas packed into small
textures of its own.  The casing is lathed from the same numbers as the cartridges in the magazine.  The
flash is a tiny gas simulation in numpy: glowing particles blown out of a ported muzzle brake.
All random numbers have fixed seeds, so a rebuild gives the same bytes.
"""
import math
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

import rifle_spec as S

FILES = ("casing.glb", "magazine.glb", "muzzle_flash.png")
CASING, ROUNDS = "casing", "magazine_round"      # node names; the spare magazine keeps the name of the rifle's node


def build(nodes, work_dir, out_dir):
    """Write FILES into `out_dir` and return meta["extras"]. Empties the scene; textures go into `work_dir`."""
    work, out = Path(work_dir) / "extras", Path(out_dir)
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    magazine = nodes[S.MAGAZINE].data.copy()     # its own origin is the pivot, whatever pose a clip left the node in
    _clear_scene()
    spare = build_magazine(magazine, work, out / FILES[1])
    _clear_scene()
    casing = build_casing(work, out / FILES[0])
    _clear_scene()
    return {"casing": casing, "spareMagazine": spare, "muzzleFlash": build_flash(out / FILES[2])}


def _clear_scene():
    for obj in list(bpy.context.scene.objects):
        bpy.data.objects.remove(obj)


def _link(name, mesh, parent=None):
    """An object and a mesh called exactly `name`, also when the rifle already used that name."""
    for old in [d for d in (*bpy.data.objects, *bpy.data.meshes) if d.name == name and d != mesh]:
        old.name = f"{name}_replaced"
    obj = bpy.data.objects.new(name, mesh)
    obj.name = mesh.name = name
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    return obj


def _export(path):
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", export_yup=True, export_apply=True, export_animations=False,
        export_normals=True, export_texcoords=True, export_tangents=False, export_materials="EXPORT", export_image_format="AUTO",
        export_cameras=False, export_lights=False, export_extras=False, export_skins=False, export_morph=False,
        export_draco_mesh_compression_enable=False, export_meshopt_compression_enable=False)


def _triangles(*meshes):
    for mesh in meshes:
        mesh.calc_loop_triangles()
    return sum(len(mesh.loop_triangles) for mesh in meshes)


# ---------------------------------------------------------------------- casing

CASING_SEGMENTS = 12
CASING_TEXTURE = 128
BRASS, SCORCHED, SOOT = (0.840, 0.640, 0.330), (0.520, 0.330, 0.230), (0.085, 0.075, 0.070)   # sRGB; brass as on the rifle
PRIMER = (0.760, 0.700, 0.600)
PRIMER_RADIUS = 0.0021


def casing_length():
    return S.ROUND_LENGTH - 0.0140               # the bullet of the cartridge in the magazine sticks out this far


def _casing_profile():
    """(radius, distance from the base, texture v) from the struck primer over the outside to the soot inside."""
    r, length = S.ROUND_DIAMETER / 2, casing_length()
    neck = r - 0.0014
    return [(0.0, 0.0007, 0.0), (0.0009, 0.0, 0.055), (r - 0.0004, 0.0, 0.215), (r, 0.0004, 0.245), (r, 0.0012, 0.300),
            (r - 0.0009, 0.0016, 0.335), (r - 0.0009, 0.0026, 0.380), (r, 0.0036, 0.420), (r - 0.0002, length - 0.0075, 0.720),
            (neck, length - 0.0040, 0.780), (neck, length, 0.880), (neck - 0.0004, length, 0.905), (neck - 0.0004, length - 0.0075, 0.985),
            (0.0, length - 0.0075, 1.0)]


def build_casing(work, path):
    """One lathed mesh, standing on +Z in Blender, which is +Y in the glTF file; centred on the origin."""
    profile, half = _casing_profile(), casing_length() / 2
    n = CASING_SEGMENTS
    verts, faces, uvs, starts = [], [], [], []
    for radius, z, _ in profile:
        starts.append(len(verts))
        for k in range(n if radius else 1):
            a = 2 * math.pi * k / n
            verts.append((radius * math.cos(a), radius * math.sin(a), z - half))
    for i in range(len(profile) - 1):
        low, high = profile[i], profile[i + 1]
        for k in range(n):
            u0, u1, j = k / n, (k + 1) / n, (k + 1) % n
            corners = [(starts[i] + (k if low[0] else 0), u0, low[2]), (starts[i] + (j if low[0] else 0), u1, low[2]),
                       (starts[i + 1] + (j if high[0] else 0), u1, high[2]), (starts[i + 1] + (k if high[0] else 0), u0, high[2])]
            if not low[0]:                       # a point at the axis: a triangle, its tip above the middle of the edge
                corners = [(corners[0][0], (u0 + u1) / 2, low[2]), corners[2], corners[3]]
            elif not high[0]:
                corners = [corners[0], corners[1], (corners[2][0], (u0 + u1) / 2, high[2])]
            faces.append([c[0] for c in corners])
            uvs += [(c[1], 1.0 - c[2]) for c in corners]
    mesh = bpy.data.meshes.new(CASING)
    mesh.from_pydata(verts, [], faces)
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(uvs, np.float32).ravel())
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=math.radians(40))
    mesh.materials.append(_casing_material(_paint_casing(work)))
    _link(CASING, mesh)
    _export(path)
    return {"file": path.name, "node": CASING, "lengthM": round(casing_length(), 5), "diameterM": S.ROUND_DIAMETER, "axis": "+Y",
            "origin": "centre", "mouth": "+Y", "triangles": _triangles(mesh)}


def _paint_casing(work):
    """Base colour and roughness/metal of a fired case; u runs around it, v along the profile (row 0 = primer)."""
    size, rng = CASING_TEXTURE, np.random.default_rng(27)

    def noise(across, along):                    # 0..1, seamless around the case
        field = gaussian_filter(rng.standard_normal((size, size)), (along, across), mode=("nearest", "wrap"))
        return np.clip(0.5 + 0.22 * field / field.std(), 0, 1)

    v = np.repeat((np.arange(size)[:, None] + 0.5) / size, size, axis=1)
    table = np.array(_casing_profile())
    radius, z = np.interp(v, table[:, 2], table[:, 0]), np.interp(v, table[:, 2], table[:, 1])
    head, inside = v < 0.215, v > 0.905
    mix = lambda a, b, t: a + (np.asarray(b) - a) * np.clip(t, 0, 1)[..., None]
    step = lambda lo, hi, x: np.clip((x - lo) / (hi - lo), 0, 1)

    blotches, streaks, ragged = noise(9, 7), noise(0.7, 9), noise(5, 3)
    color = np.ones((size, size, 3)) * BRASS * (0.90 + 0.16 * blotches + 0.10 * (streaks - 0.5))[..., None]
    rough = 0.25 + 0.16 * blotches - 0.10 * (streaks - 0.5)
    metal = np.ones((size, size))

    from_mouth = casing_length() - z
    heat = np.where(head, 0, step(0.0135, 0.0040, from_mouth + 0.004 * (ragged - 0.5)))      # annealed shoulder and neck
    color, rough = mix(color, SCORCHED, 0.75 * heat), rough + 0.10 * heat
    soot = np.where(head, 0, step(0.0058, 0.0002, from_mouth + 0.0045 * (ragged - 0.5)))     # powder fouling at the mouth
    soot = np.where(inside, 1.0, 0.85 * soot)
    color, rough, metal = mix(color, SOOT, soot), mix(rough[..., None], [0.85], soot)[..., 0], 1 - 0.85 * soot

    groove = np.where((v > 0.30) & (v < 0.42), step(0.0, 0.0008, S.ROUND_DIAMETER / 2 - radius), 0)
    color *= (1 - 0.45 * groove)[..., None]
    primer = head & (radius < PRIMER_RADIUS)
    color = np.where(primer[..., None], np.asarray(PRIMER) * (0.92 + 0.14 * blotches)[..., None], color)
    gap = np.where(head, np.exp(-((radius - PRIMER_RADIUS) / 0.00030) ** 2), 0)              # seam around the primer
    dent = np.where(v < 0.055, 0.45, 0)
    color *= (1 - np.maximum(0.75 * gap, dent))[..., None]
    rough = rough + 0.3 * gap

    paths = {}
    for name, values in (("color", color), ("orm", np.dstack([np.ones_like(rough), rough, metal]))):
        paths[name] = work / f"casing_{name}.jpg"
        Image.fromarray((np.clip(values, 0, 1) * 255 + 0.5).astype(np.uint8)).save(paths[name], quality=90, subsampling=0, optimize=True)
    return paths


def _casing_material(paths):
    material = bpy.data.materials.new("casing_brass")
    material.use_backface_culling = True         # exported as doubleSided = false; the inside is modelled
    nodes, links = material.node_tree.nodes, material.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    color, orm, split = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeSeparateColor")
    color.image, orm.image = (bpy.data.images.load(str(paths[key])) for key in ("color", "orm"))
    orm.image.colorspace_settings.name = "Non-Color"
    links.new(color.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(orm.outputs["Color"], split.inputs["Color"])
    links.new(split.outputs["Green"], bsdf.inputs["Roughness"])
    links.new(split.outputs["Blue"], bsdf.inputs["Metallic"])
    return material


# -------------------------------------------------------------- spare magazine

MAGAZINE_TEXTURE = 512
GUTTER = 2                                       # pixels around every UV island in the small texture


def build_magazine(mesh, work, path):
    """The rifle's magazine with textures of its own; the visible cartridges become a child node if they can be told apart."""
    _repack(mesh, work)
    rounds = _split_rounds(mesh)
    node = _link(S.MAGAZINE, mesh)
    meta = {"file": path.name, "node": S.MAGAZINE, "sameOriginAs": S.MAGAZINE, "loaded": True, "triangles": _triangles(mesh)}
    if rounds is not None:
        _link(ROUNDS, rounds, node)
        meta["triangles"] = _triangles(mesh, rounds)
        meta["roundNode"] = ROUNDS               # hide this node for an empty magazine
    _export(path)
    return meta


def _corner_data(mesh):
    """(vertex index, uv) of every triangle corner: arrays (faces, 3) and (faces, 3, 2)."""
    if any(p.loop_total != 3 for p in mesh.polygons):
        raise RuntimeError("the magazine mesh must consist of triangles")
    vertex, uv = np.empty(len(mesh.loops), np.int32), np.empty(len(mesh.loops) * 2, np.float32)
    mesh.loops.foreach_get("vertex_index", vertex)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    return vertex.reshape(-1, 3), uv.reshape(-1, 3, 2)


def _components(corner_keys):
    """Label the faces that hang together through equal corner keys (an int array (faces, 3))."""
    faces, keys = len(corner_keys), corner_keys.max() + 1
    links = coo_matrix((np.ones(faces * 3), (np.repeat(np.arange(faces), 3), corner_keys.ravel() + faces)), shape=(faces + keys,) * 2)
    _, labels = connected_components(links, directed=False)
    return np.unique(labels[:faces], return_inverse=True)[1]


def _repack(mesh, work):
    """Pack the magazine's islands of the rifle atlas into a small square and cut the images to match.

    Islands are only moved and scaled, never turned, so the tangent-space normal map stays valid."""
    material = mesh.materials[0].copy()
    material.name = "spare_magazine"
    mesh.materials[0] = material
    textures = [n for n in material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    source = np.array(textures[0].image.size, float)
    vertex, uv = _corner_data(mesh)
    _, corner = np.unique(np.column_stack([np.rint(uv.reshape(-1, 2) * 1e6), vertex.ravel()]), axis=0, return_inverse=True)
    labels = _components(corner.reshape(-1, 3))
    pixels = np.stack([uv[..., 0], 1 - uv[..., 1]], -1).astype(float) * source                # from the top left, like the images
    count = labels.max() + 1
    low, high = np.full((count, 2), np.inf), np.full((count, 2), -np.inf)
    np.minimum.at(low, labels, pixels.min(axis=1))
    np.maximum.at(high, labels, pixels.max(axis=1))

    scale, size, places = next((s, *fit) for s in np.arange(1.0, 0.1, -0.005) if (fit := _shelves((high - low) * s, MAGAZINE_TEXTURE)))
    box = low - (size / scale - (high - low)) / 2                                            # source corner of each rectangle
    packed = (places[labels][:, None] + (pixels - box[labels][:, None]) * scale) / MAGAZINE_TEXTURE
    mesh.uv_layers.active.data.foreach_set("uv", np.stack([packed[..., 0], 1 - packed[..., 1]], -1).astype(np.float32).ravel())
    for node in textures:
        old = node.image
        image = Image.open(bpy.path.abspath(old.filepath)).convert("RGB")
        if image.size != tuple(source.astype(int)):
            raise RuntimeError(f"{old.name}: all images of the rifle material must have the same size")
        small = Image.new("RGB", (MAGAZINE_TEXTURE, MAGAZINE_TEXTURE), tuple(int(c) for c in np.asarray(image).mean(axis=(0, 1))))
        for (x, y), (w, h), corner_px in zip(places, size, box):
            area = (*np.clip(corner_px, 0, source), *np.clip(corner_px + (w / scale, h / scale), 0, source))
            small.paste(image.resize((int(w), int(h)), Image.Resampling.BOX, box=tuple(area)), (int(x), int(y)))
        target = work / f"magazine_{Path(old.filepath).stem}.jpg"
        small.save(target, quality=86, subsampling=0, optimize=True)
        node.image = bpy.data.images.load(str(target))
        node.image.colorspace_settings.name = old.colorspace_settings.name
    print(f"magazine: {count} islands at {scale:.3f} of the atlas resolution in {MAGAZINE_TEXTURE} px")


def _shelves(extent, side):
    """Pack rectangles in rows, tallest first. Returns (sizes with gutter, places) in whole pixels, or None if they do not fit."""
    size = np.ceil(extent).astype(int) + 2 * GUTTER
    places = np.zeros_like(size)
    x = y = row = 0
    for i in sorted(range(len(size)), key=lambda i: (-size[i][1], -size[i][0], i)):
        w, h = size[i]
        if x + w > side:
            x, y, row = 0, y + row, 0
        if w > side or y + h > side:
            return None
        places[i] = x, y
        x, row = x + w, max(row, h)
    return size, places


def _split_rounds(mesh):
    """Move the cartridges under the feed lips into a mesh of their own; None if none are recognised.

    They are the loose parts that lie completely inside the magazine's cavity and above its follower."""
    rake = math.radians(S.MAG_RAKE_DEG)
    co = np.array([tuple(v.co) for v in mesh.vertices])
    height = co[:, 2] * math.cos(rake) - co[:, 1] * math.sin(rake)                           # along the leaning magazine axis
    top = S.MAG_INSERT_DEPTH / math.cos(rake)
    fits = (np.abs(co[:, 0]) < S.MAG_SECTION[0] / 2 - 0.0020) & (height > top - 2.1 * S.ROUND_DIAMETER)
    vertex, _ = _corner_data(mesh)
    parts = _components(vertex)
    outside = np.zeros(parts.max() + 1, bool)
    np.logical_or.at(outside, parts, ~fits[vertex].all(axis=1))
    is_round = ~outside[parts]
    if not is_round.any() or is_round.all():
        return None
    rounds = mesh.copy()
    _keep_faces(rounds, is_round)
    _keep_faces(mesh, ~is_round)
    return rounds


def _keep_faces(mesh, keep):
    """Delete the other faces without bending the shading normals of those that stay."""
    normals = np.empty(len(mesh.loops) * 3, np.float32)
    mesh.corner_normals.foreach_get("vector", normals)
    vertex, uv = _corner_data(mesh)
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    used, index = np.unique(vertex[keep], return_inverse=True)
    mesh.clear_geometry()                        # keeps the material
    mesh.from_pydata(co.reshape(-1, 3)[used], [], index.reshape(-1, 3).tolist())
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", uv[keep].ravel())
    mesh.shade_smooth()
    mesh.normals_split_custom_set([Vector(n) for n in normals.reshape(-1, 3, 3)[keep].reshape(-1, 3)])


# ----------------------------------------------------------------- muzzle flash

CELL, VARIANTS = 256, 4
STAR = 0.20                                      # metres across the "front" cell
TONGUE = (0.26, 0.14)                            # metres along and across the "side" cell
MUZZLE_U = 0.05                                  # where the muzzle lies along the side cell
PARTICLES = 60_000
GLOW = ((4.0, 1.0), (2.6, 1.45), (1.05, 2.1))    # (exposure, power) of red, green, blue: thin flame is orange-red, thick flame white


def build_flash(path):
    """Sheet of 2 columns (front star | side tongue) and one row per variant.

    The picture is stored so that colour times alpha is the light of the flame, and that both fade to black:
    three.js' AdditiveBlending (source alpha, one) shows exactly the flame, and the alpha also suits normal blending."""
    sheet = np.zeros((VARIANTS * CELL, 2 * CELL, 3))
    for row in range(VARIANTS):
        rng = np.random.default_rng(600 + row)
        for column, project in enumerate((_front, _side)):
            heat = _flame(rng, column == 1, project)
            light = np.stack([1 - np.exp(-exposure * heat ** power) for exposure, power in GLOW], axis=-1)
            sheet[row * CELL:(row + 1) * CELL, column * CELL:(column + 1) * CELL] = light * _vignette()[..., None]
    alpha = np.sqrt(sheet.max(axis=-1, keepdims=True))
    color = sheet / np.maximum(alpha, 1e-6)
    color = np.where(color <= 0.0031308, color * 12.92, 1.055 * np.maximum(color, 1e-9) ** (1 / 2.4) - 0.055)      # to sRGB
    pixels = np.dstack([color, alpha])
    pixels[alpha[..., 0] < 1.5 / 255] = 0
    Image.fromarray((np.clip(pixels, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(path, optimize=True)
    return {"file": path.name, "columns": 2, "rows": VARIANTS, "cells": ["front", "side"], "cellPixels": CELL, "blending": "additive",
            "frontSizeM": STAR, "sideLengthM": TONGUE[0], "sideWidthM": TONGUE[1],
            "sideMuzzleU": MUZZLE_U}


def _front(position):
    return position[:, 0] / STAR + 0.5, 0.5 - position[:, 1] / STAR


def _side(position):
    return position[:, 2] / TONGUE[0] + MUZZLE_U, 0.5 - position[:, 0] / TONGUE[1]


def _flame(rng, seen_from_side, project):
    """Heat picture of one shot: particles blown out of the bore and the brake's ports, stirred by turbulence.

    x = to the side, y = up, z = forward.  Every particle has its own age, so the picture shows whole jets."""
    # jet: direction, start (z), speed = reach in metres, opening angle, share of the gas, how much turbulence bends it
    jets = []
    for part in range(5):                        # the bore's flame: one long tongue and four licks around it
        aim = (*rng.normal(size=2) * (0.02 if part == 0 else 0.085), 1)
        length = (0.27 if part == 0 else rng.uniform(0.12, 0.215)) if seen_from_side else 0.07
        jets.append((aim, 0.002, length, 0.06, (0.30 if part == 0 else 0.13) * (1 if seen_from_side else 0.35), 0.13))
    reach = 0.056 if seen_from_side else 0.120
    for side in (-1, 1):                         # three raked ports on each side
        for k, (tilt, forward) in enumerate(((-0.30, 0.55), (0.02, 0.80), (0.33, 1.15))):
            jets.append(((side, tilt, forward), 0.004 * k, reach * rng.uniform(0.72, 1.12), 0.055, 0.075, 0.34))
    for tilt in (-0.35, 0.35):                   # ports on top
        jets.append(((tilt, 1, 0.75), 0.002, reach * rng.uniform(0.50, 0.85), 0.055, 0.035, 0.34))
    jets.append(((rng.uniform(-0.5, 0.5), -1, 0.6), 0.0, reach * 0.42, 0.25, 0.03, 0.34))
    share = np.array([jet[4] for jet in jets])
    owner = rng.choice(len(jets), PARTICLES, p=share / share.sum())
    direction = np.array([np.array(jet[0]) / np.linalg.norm(jet[0]) for jet in jets])[owner]
    start, speed, spread, bend = (np.array([jet[i] for jet in jets])[owner] for i in (1, 2, 3, 5))
    velocity = direction + rng.normal(size=(PARTICLES, 3)) * spread[:, None]
    velocity *= (speed * rng.uniform(0.75, 1.1, PARTICLES))[:, None]
    age = rng.uniform(0, 1, PARTICLES) ** 0.85
    position = rng.normal(size=(PARTICLES, 3)) * 0.0022
    position[:, 2] += start

    waves = _turbulence(rng)
    steps = 12
    for k in range(steps):
        t = (k + 0.5) / steps * age
        push = velocity * (1.6 * (1 - 0.75 * t))[:, None]
        position += (push + _swirl(position, waves) * (bend * speed * t ** 0.7)[:, None]) * (age / steps)[:, None]

    u, v = project(position)
    heat = np.zeros((CELL, CELL))
    bins = 10
    for b in range(bins):                        # old gas is spread wider and cooler
        now = (age >= b / bins) & (age < (b + 1) / bins + (b == bins - 1))
        middle = (b + 0.5) / bins
        weight = np.full(now.sum(), (1 - middle) ** 1.5)
        dots, _, _ = np.histogram2d(v[now] * CELL, u[now] * CELL, bins=CELL, range=((0, CELL), (0, CELL)), weights=weight)
        heat += gaussian_filter(dots, 1.6 + 3.2 * middle)
    heat *= CELL * CELL / PARTICLES / 6
    heat = np.maximum(heat - 0.05, 0) ** 1.35    # drop the thin haze: flame has an edge, smoke does not belong here
    y, x = (np.mgrid[0:CELL, 0:CELL] + 0.5) / CELL
    if seen_from_side:                           # white-hot at the muzzle, stretched along the barrel
        core = np.hypot((x - MUZZLE_U - 0.03) / 0.055, (y - 0.5) / 0.060)
        return heat + 1.2 * np.exp(-core ** 2)
    distance = np.hypot(x - 0.5, y - 0.5)
    return heat + 1.6 * np.exp(-(distance / 0.05) ** 2) + 0.05 * np.exp(-(distance / 0.14) ** 2)          # white core and its glare


def _turbulence(rng, count=30):
    """Random waves for a divergence-free swirl: (wave vectors, amplitudes across them, phases)."""
    direction = rng.normal(size=(count, 3))
    direction /= np.linalg.norm(direction, axis=1, keepdims=True)
    number = 2 * math.pi * np.geomspace(9, 75, count)                                        # waves per metre
    amplitude = np.cross(direction, rng.normal(size=(count, 3))) * (number[0] / number)[:, None] ** 0.45
    return direction * number[:, None], amplitude * 0.75, rng.uniform(0, 2 * math.pi, count)


def _swirl(position, waves):
    vectors, amplitude, phase = waves
    # einsum, not "@": a threaded matrix product may round differently on another machine or thread count
    return np.einsum("pw,wa->pa", np.sin(np.einsum("pa,wa->pw", position, vectors) + phase), amplitude)


def _vignette():
    """Fade to nothing at the border of a cell, so that neighbours never bleed in."""
    edge = np.minimum(np.arange(CELL), np.arange(CELL)[::-1])
    fade = np.clip((edge - 2) / 24, 0, 1)
    fade = fade * fade * (3 - 2 * fade)
    return np.minimum.outer(fade, fade)

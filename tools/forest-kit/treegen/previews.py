"""Cycles previews of the exported GLBs (not of the generator's own data).

Coordinates in this file are glTF ones (+Y up); `b()` converts to Blender's +Z up.
"""

import math
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .glb import read_accessor, read_glb
from .validate import validate

SPECIES = {"oak_a": "oak", "oak_b": "oak", "birch_a": "birch", "pine_a": "pine", "pine_b": "pine"}
HEIGHT = {"oak_a": 11.0, "oak_b": 8.5, "birch_a": 10.0, "pine_a": 15.0, "pine_b": 11.0}
SWITCH = {"oak_a": 32, "oak_b": 32, "birch_a": 30, "pine_a": 34, "pine_b": 34}
SAMPLES = 16


def b(p):
    return (p[0], -p[2], p[1])


def linear(text):
    c = [int(text[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


class Studio:
    def __init__(self, models):
        import bpy
        self.bpy = bpy
        bpy.ops.wm.read_factory_settings(use_empty=True)
        s = self.scene = bpy.context.scene
        s.render.engine = "CYCLES"
        s.cycles.device, s.cycles.samples, s.cycles.use_denoising = "CPU", SAMPLES, True
        s.cycles.max_bounces, s.cycles.transparent_max_bounces = 3, 32
        s.cycles.use_adaptive_sampling, s.cycles.adaptive_threshold = True, 0.04
        s.render.threads_mode, s.render.threads = "FIXED", 2
        s.render.use_persistent_data = True
        s.view_settings.view_transform, s.view_settings.exposure = "Standard", 0.6
        world = bpy.data.worlds.new("sky")
        s.world = world
        if world.node_tree is None:
            world.use_nodes = True
        bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
        bg.inputs[0].default_value, bg.inputs[1].default_value = (*linear("#9db8d6"), 1), 0.6
        sun = bpy.data.lights.new("sun", "SUN")
        sun.energy, sun.color, sun.angle = 3.5, linear("#fff1d6"), math.radians(1.2)
        lamp = bpy.data.objects.new("sun", sun)
        from mathutils import Vector
        lamp.rotation_euler = Vector(b((0.42, 0.67, 0.61))).to_track_quat("Z", "Y").to_euler()
        s.collection.objects.link(lamp)
        bpy.ops.mesh.primitive_plane_add(size=600)
        self.ground = bpy.context.object
        self.ground.data.materials.append(self.plain("ground", "#5f6a3a"))
        self.person_material = self.plain("person", "#9a9a9a")
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        s.collection.objects.link(cam)
        s.camera, self.cam = cam, cam
        cam.data.clip_end = 1000
        self.meshes, self.live = {}, []
        for name in sorted(set(SPECIES[m] for m in SPECIES)):
            path = Path(models) / f"tree_{name}.glb"
            if path.exists():
                self.load(path)

    def plain(self, name, color):
        m = self.bpy.data.materials.new(name)
        if m.node_tree is None:
            m.use_nodes = True
        p = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        p.inputs["Base Color"].default_value, p.inputs["Roughness"].default_value = (*linear(color), 1), 1.0
        return m

    def load(self, path):
        bpy = self.bpy
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(path))
        materials = set()
        for o in sorted(set(bpy.data.objects) - before, key=lambda o: o.name):
            if o.type == "MESH":
                o.data.transform(o.matrix_world)               # bake the importer's axis change, if any
                self.meshes[o.name] = o.data
                materials |= {m.name for m in o.data.materials}
            bpy.data.objects.remove(o)
        for name in sorted(materials):                         # glTF multiplies COLOR_0 in; the importer does not
            tree = bpy.data.materials[name].node_tree
            bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
            source = bsdf.inputs["Base Color"].links[0].from_socket
            attr = tree.nodes.new("ShaderNodeVertexColor")
            attr.layer_name = "Color"
            mix = tree.nodes.new("ShaderNodeMix")
            mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
            colors = [i for i in mix.inputs if i.type == "RGBA"]
            mix.inputs[0].default_value = 1.0
            tree.links.new(source, colors[0])
            tree.links.new(attr.outputs[0], colors[1])
            tree.links.new([o for o in mix.outputs if o.type == "RGBA"][0], bsdf.inputs["Base Color"])

    def shoot(self, out, eye, target, fov, size, trees, people=(), ground=True, samples=None):
        """trees: (node, x, z, yaw, scale); fov is vertical, degrees."""
        from mathutils import Vector
        bpy = self.bpy
        for o in self.live:
            bpy.data.objects.remove(o)
        self.live = []
        for node, x, z, yaw, scale in trees:
            o = bpy.data.objects.new(node, self.meshes[f"tree_{node}"])
            o.location, o.rotation_euler, o.scale = b((x, 0, z)), (0, 0, yaw), (scale,) * 3
            self.scene.collection.objects.link(o)
            self.live.append(o)
        for x, z in people:
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.28, segments=24, ring_count=12)
            o = bpy.context.object
            for v in o.data.vertices:                         # a sphere pulled apart = capsule, 1.8 m
                v.co.z += 1.52 if v.co.z > 0.001 else 0.28
            o.location = b((x, 0, z))
            o.data.materials.append(self.person_material)
            for poly in o.data.polygons:
                poly.use_smooth = True
            self.live.append(o)
        self.ground.hide_render = not ground
        cam, s = self.cam, self.scene
        cam.location = b(eye)
        cam.rotation_euler = (Vector(b(target)) - Vector(b(eye))).to_track_quat("-Z", "Y").to_euler()
        cam.data.sensor_fit, cam.data.angle = "VERTICAL", math.radians(fov)
        s.render.resolution_x, s.render.resolution_y = size
        s.cycles.samples = samples or SAMPLES
        s.render.image_settings.file_format = "PNG"
        s.render.filepath = str(out)
        bpy.ops.render.render(write_still=True)
        return Image.open(out).convert("RGB")


# -------------------------------------------------------------------- helpers


def font(size):
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.load_default(size)


def label(img, text, xy=(10, 8), size=17):
    d = ImageDraw.Draw(img)
    d.text((xy[0] + 1, xy[1] + 1), text, fill=(0, 0, 0), font=font(size))
    d.text(xy, text, fill=(255, 255, 255), font=font(size))
    return img


def hstack(images):
    out = Image.new("RGB", (sum(i.width for i in images), max(i.height for i in images)))
    x = 0
    for i in images:
        out.paste(i, (x, 0))
        x += i.width
    return out


def vstack(images):
    out = Image.new("RGB", (max(i.width for i in images), sum(i.height for i in images)))
    y = 0
    for i in images:
        out.paste(i, (0, y))
        y += i.height
    return out


def save(img, path, limit=590_000):
    for quality in (90, 86, 82, 76, 70, 62):
        img.save(path, quality=quality, optimize=True)
        if Path(path).stat().st_size < limit:
            break
    print("wrote", path, Path(path).stat().st_size // 1024, "KB", flush=True)


# --------------------------------------------------------------------- shots


def grove(lod):
    rng = np.random.default_rng(77)
    kinds = ["oak_a", "pine_a", "birch_a", "oak_b", "pine_b", "birch_a", "oak_a", "pine_a", "birch_a",
             "pine_b", "oak_b", "pine_a", "birch_a", "oak_a", "pine_b", "oak_b", "birch_a"]
    spots = []
    while len(spots) < len(kinds):                            # dart throwing, 4.6 m apart, camera spot kept free
        p = rng.uniform([-13, -21], [13, 3])
        if all(np.hypot(*(p - q)) > 4.6 for q in spots) and np.hypot(p[0], p[1] - 1) > 3.0 and abs(p[0]) > 1.4 + 0.05 * -p[1]:
            spots.append(p)
    return [(f"{k}_lod{lod}", x, z, rng.uniform(0, 6.28), rng.uniform(0.85, 1.2)) for k, (x, z) in zip(kinds, spots)]


def render_all(models, out, only=None):
    out.mkdir(parents=True, exist_ok=True)
    names = [n for n in SPECIES if only in (None, SPECIES[n])]
    studio = Studio(models)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        for n in names:
            h = HEIGHT[n]
            d = h * 1.42
            save(hstack([studio.shoot(tmp / "a.png", [0, h * 0.42, d], [0, h * 0.48, 0], 50, (640, 720), [(f"{n}_lod0", 0, 0, yaw, 1)],
                                      people=[(h * 0.26, 2.0)]) for yaw in (0.4, 2.5)]), out / f"tree_{n}_full.jpg")
            save(studio.shoot(tmp / "a.png", [0.4, 1.7, 2.3], [0, 1.7 + 1.07, 0], 65, (1120, 630), [(f"{n}_lod0", 0, 0, 0.4, 1)], samples=12),
                 out / f"tree_{n}_eye.jpg")
            save(studio.shoot(tmp / "a.png", [0.9, 1.7, 1.7], [0.7, 1.7 + 2.75, 0.72], 70, (1120, 630), [(f"{n}_lod0", 0, 0, 0.4, 1)], samples=12),
                 out / f"tree_{n}_below.jpg")
        if only:
            return
        rows = []
        for n in names:
            pair = []
            for dist in (SWITCH[n], 80):
                gap = 5.5
                img = studio.shoot(tmp / "a.png", [0, 1.7, dist], [0, 7.0 if dist < 50 else 12, 0], 60, (640, 400),
                                   [(f"{n}_lod0", -gap, 0, 0.4, 1), (f"{n}_lod1", gap, 0, 0.4, 1)], samples=16)
                pair.append(label(img, f"{n}  {dist} m   LOD0 | LOD1"))
            rows.append(hstack(pair))
        save(vstack(rows), out / "tree_lod_compare.jpg", 900_000)
        save(studio.shoot(tmp / "a.png", [0, 1.7, 5.0], [0, 3.6, -8], 68, (1280, 720), grove(0), people=[(0.9, -3.0)], samples=12), out / "tree_grove_eye.jpg")
        save(studio.shoot(tmp / "a.png", [0, 1.7, 51], [0, 6.0, -9], 30, (1280, 720), grove(1), samples=16), out / "tree_grove_far.jpg")
        sheet(studio, models, tmp, out)
    wind_strip(models, out / "tree_wind_strip.jpg")
    texture_sheets(models, out)


def sheet(studio, models, tmp, out):
    stats = {r["node"]: r for s in ("oak", "birch", "pine") for r in validate(Path(models) / f"tree_{s}.glb", quiet=True)}
    rows = []
    for lod in (0, 1):
        cells = []
        for n in SPECIES:
            img = studio.shoot(tmp / "a.png", [0, 5, 40], [0, 7.4, 0], 23, (330, 460), [(f"{n}_lod{lod}", 0, 0, 0.4, 1)], people=[(4.2, 1.5)], samples=16)
            r = stats[f"tree_{n}_lod{lod}"]
            label(img, f"{n} LOD{lod}\n{r['triangles']} tris, {r['materials']} mat.", size=15)
            cells.append(img)
        rows.append(hstack(cells))
    save(vstack(rows), out / "tree_sheet.jpg")


# ---------------------------------------------------- numpy-only previews


def images_of(path):
    import io
    doc, blob = read_glb(path)
    result = {}
    for i in doc["images"]:
        v = doc["bufferViews"][i["bufferView"]]
        result[i["name"]] = Image.open(io.BytesIO(blob[v["byteOffset"]:v["byteOffset"] + v["byteLength"]]))
    return result


def texture_sheets(models, out):
    for s in ("oak", "birch", "pine"):
        images = images_of(Path(models) / f"tree_{s}.glb")
        a = np.asarray(images[f"foliage_{s}"], float) / 255
        cut = a[..., 3:] > 0.5
        sheets = [np.where(cut, a[..., :3], np.array(c)) for c in ((0.5, 0.5, 0.5), (1, 0, 1))]
        img = Image.fromarray((np.hstack(sheets) * 255).astype(np.uint8)).resize((1280, 640), Image.LANCZOS)
        img.quantize(200).save(out / f"tree_atlas_{s}.png", optimize=True)
        tile = lambda key: np.tile(np.asarray(images[key].convert("RGB"), float) / 255, (2, 2, 1))
        n = tile(f"bark_{s}_normal") * 2 - 1
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        light = 0.35 + 0.9 * np.clip(n @ np.array([0.5, 0.4, 0.77]), 0, 1)
        lit = np.clip(tile(f"bark_{s}_albedo") ** 2.2 * light[..., None], 0, 1) ** (1 / 2.2)
        save(Image.fromarray((lit * 255).astype(np.uint8)).resize((640, 1280), Image.LANCZOS), out / f"tree_bark_{s}_tile.jpg")


def raster(img, depth, idx, uv, tex, view, z, light):
    """Small z-buffer triangle rasteriser with alpha test, enough for a contact strip."""
    h, w = depth.shape
    th, tw = tex.shape[:2]
    for tri in idx:
        p = view[tri]
        x0, y0 = np.maximum(np.floor(p.min(0)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int) + 1, [w, h])
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5
        (ax, ay), (bx, by), (cx, cy) = p
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(area) < 1e-9:
            continue
        w1 = ((xx - ax) * (cy - ay) - (cx - ax) * (yy - ay)) / area
        w2 = ((bx - ax) * (yy - ay) - (xx - ax) * (by - ay)) / area
        w0 = 1 - w1 - w2
        zz = w0 * z[tri[0]] + w1 * z[tri[1]] + w2 * z[tri[2]]
        hit = (w0 >= 0) & (w1 >= 0) & (w2 >= 0) & (zz < depth[y0:y1, x0:x1])
        if not hit.any():
            continue
        t = w0[..., None] * uv[tri[0]] + w1[..., None] * uv[tri[1]] + w2[..., None] * uv[tri[2]]
        texel = tex[(t[..., 1] * th).astype(int) % th, (t[..., 0] * tw).astype(int) % tw]
        hit &= texel[..., 3] > 0.5
        shade = (w0 * light[tri[0]] + w1 * light[tri[1]] + w2 * light[tri[2]])[..., None]
        img[y0:y1, x0:x1][hit] = (texel[..., :3] * shade)[hit]
        depth[y0:y1, x0:x1][hit] = zz[hit]


def wind_strip(models, out, exaggerate=4.0):
    """The schema's reference wind formula applied to the exported vertices of LOD0."""
    sun = np.array([0.42, 0.67, 0.61])
    rows = []
    for name in ("oak_a", "birch_a", "pine_a"):
        path = Path(models) / f"tree_{SPECIES[name]}.glb"
        doc, blob = read_glb(path)
        textures = {k: np.asarray(v.convert("RGBA").resize((512, v.height // 2)), float) / 255 for k, v in images_of(path).items()}
        node = next(n for n in doc["nodes"] if n["name"] == f"tree_{name}_lod0")
        prims = []
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            a = {k: read_accessor(doc, blob, i).astype(float) for k, i in prim["attributes"].items()}
            m = doc["materials"][prim["material"]]
            source = doc["images"][m["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["name"]
            prims.append((a, read_accessor(doc, blob, prim["indices"]).astype(int).reshape(-1, 3), textures[source]))
        h, cells = HEIGHT[name], []
        for time in np.linspace(0, 4.2, 6):
            size, scale = (213, 300), 300 / (h * 1.12)
            img, depth = np.full((size[1], size[0], 3), [0.66, 0.77, 0.86]), np.full((size[1], size[0]), np.inf)
            for a, tri, tex in prims:
                p = a["POSITION"].copy()
                bend, flutter = a["TEXCOORD_1"].T
                sway = np.sin(time * 1.1) * 0.6 + np.sin(time * 2.3) * 0.4
                wave = np.sin(time * 7 + p @ np.array([3.1, 2.3, 2.7]))
                p[:, [0, 2]] += np.array([0.8, 0.6]) * (sway * bend**2 * 0.25 * exaggerate)[:, None]
                p += a["NORMAL"] * (wave * flutter * 0.03 * exaggerate)[:, None]
                v = np.stack([p[:, 0] * scale + size[0] / 2, size[1] * 0.96 - p[:, 1] * scale], 1)
                shade = (0.45 + 0.75 * np.clip(a["NORMAL"] @ sun, 0, 1)) * a["COLOR_0"][:, 0] ** 0.45
                raster(img, depth, tri, a["TEXCOORD_0"], tex, v, -p[:, 2], shade)
            cells.append(Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)))
        rows.append(label(hstack(cells), f"{name}: reference wind x{exaggerate:g}, t = 0 .. 4.2 s", size=13))
    save(vstack(rows), out)

"""Eye-height Cycles render of the ground textures on a flat 60 x 60 m plane. Needs bpy.

  python -m texgen.preview_eye --tex DIR --out FILE.jpg --layers grass [--second 0.23] [--blend]
"""
from __future__ import annotations

import argparse
import math
import warnings
from pathlib import Path

import bpy

warnings.filterwarnings("ignore", category=DeprecationWarning)  # use_nodes, going away in Blender 6

TILE = {"grass": 4.0, "dirt": 4.0, "rock": 4.0, "sand": 3.0}
ROUGH = {"grass": 0.95, "dirt": 0.9, "rock": 0.8, "sand": 0.85}
SUN = (0.42, -0.61, 0.67)  # map.json [0.42, 0.67, 0.61] in Blender axes


def srgb(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in v) + (1.0,)


class Tree:
    """Tiny helper: t.add('Mix', ...) creates a node, plain arguments set or link its inputs."""

    def __init__(self, nt):
        self.nt = nt

    def add(self, kind, props=None, **inputs):
        n = self.nt.nodes.new(kind)
        for k, v in (props or {}).items():
            setattr(n, k, v)
        for k, v in inputs.items():
            sock = n.inputs[int(k[1:])] if k[0] == "i" and k[1:].isdigit() else n.inputs[k.replace("_", " ")]
            if isinstance(v, bpy.types.NodeSocket):
                self.nt.links.new(v, sock)
            else:
                sock.default_value = v
        return n

    def mix(self, a, b, f):
        n = self.add("ShaderNodeMix", {"data_type": "RGBA"})
        n.inputs[0].default_value = 0
        self.nt.links.new(f, n.inputs[0])
        self.nt.links.new(a, n.inputs[6])
        self.nt.links.new(b, n.inputs[7])
        return n.outputs[2]

    def math(self, op, a, b=0.0):
        n = self.add("ShaderNodeMath", {"operation": op, "use_clamp": False}, i0=a, i1=b)
        return n.outputs[0]


def layer_sockets(t, tex, name, uv, second, far):
    """(colour, normal colour) of one layer; `second` blends in the same texture at another scale by distance."""
    out = []
    for kind in ("albedo", "normal"):
        p = next(q for q in (Path(tex) / f"ground_{name}_{kind}{e}" for e in (".jpg", ".png")) if q.exists())
        img = bpy.data.images.load(str(p))
        img.colorspace_settings.name = "sRGB" if kind == "albedo" else "Non-Color"

        def look(scale):
            m = t.add("ShaderNodeVectorMath", {"operation": "SCALE"}, i0=uv)
            m.inputs["Scale"].default_value = scale
            return t.add("ShaderNodeTexImage", {"image": img}, Vector=m.outputs[0]).outputs[0]

        c = look(1 / TILE[name])
        if second:
            c = t.mix(c, look(second / TILE[name]), far)
        out.append(c)
    return out


def ground_material(tex, layers, second, blend):
    m = bpy.data.materials.new("ground")
    m.use_nodes = True
    m.node_tree.nodes.clear()
    t = Tree(m.node_tree)
    uv = t.add("ShaderNodeUVMap", {"uv_map": "UVMap"}).outputs[0]
    dist = t.add("ShaderNodeCameraData").outputs["View Distance"]
    far = t.add("ShaderNodeMapRange", {"interpolation_type": "SMOOTHSTEP"}, Value=dist, From_Min=5.0, From_Max=22.0,
                To_Min=0.0, To_Max=0.65).outputs[0]
    col, nrm = layer_sockets(t, tex, layers[0], uv, second, far)
    rough = ROUGH[layers[0]]
    if blend:
        for i, name in enumerate(layers[1:]):
            c, n = layer_sockets(t, tex, name, uv, second, far)
            off = t.add("ShaderNodeVectorMath", {"operation": "ADD"}, i0=uv, i1=(37.0 * i + 5, 11.0 * i + 3, 0)).outputs[0]
            f = t.add("ShaderNodeTexNoise", {"normalize": True}, Vector=off, Scale=0.17, Detail=3.0, Roughness=0.55).outputs[0]
            lo = (0.50, 0.60, 0.55)[i % 3]
            w = t.add("ShaderNodeMapRange", {"interpolation_type": "SMOOTHSTEP"}, Value=f, From_Min=lo, From_Max=lo + 0.06).outputs[0]
            col, nrm = t.mix(col, c, w), t.mix(nrm, n, w)
    nm = t.add("ShaderNodeNormalMap", {"space": "TANGENT", "uv_map": "UVMap"}, Color=nrm, Strength=1.0)
    b = t.add("ShaderNodeBsdfPrincipled", None, Base_Color=col, Normal=nm.outputs[0], Roughness=rough)
    b.inputs["Specular IOR Level"].default_value = 0.35
    t.nt.links.new(b.outputs[0], t.add("ShaderNodeOutputMaterial").inputs[0])
    return m


def scene(a):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    me = bpy.data.meshes.new("ground")
    h = 30.0
    me.from_pydata([(-h, -h, 0), (h, -h, 0), (h, h, 0), (-h, h, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for li, v in zip(uv.uv, ((-h, -h), (h, -h), (h, h), (-h, h))):
        li.vector = v  # metres; the shader divides by the tile size
    me.materials.append(ground_material(a.tex, a.layers.split(","), a.second, a.blend))
    s.collection.objects.link(bpy.data.objects.new("ground", me))

    az = math.radians(a.yaw)
    fwd = (math.sin(az), math.cos(az))
    side = (fwd[1], -fwd[0])
    px, py = (fwd[i] * 4.0 + side[i] * 1.15 for i in (0, 1))
    bpy.ops.mesh.primitive_cylinder_add(radius=0.28, depth=1.24, location=(px, py, 0.9), vertices=48)
    caps = [bpy.context.object]
    for z in (0.28, 1.52):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.28, location=(px, py, z), segments=48, ring_count=24)
        caps.append(bpy.context.object)
    g = bpy.data.materials.new("grey")
    g.use_nodes = True
    g.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = srgb("#a8a8a8")
    for o in caps:
        o.data.materials.append(g)
        o.data.shade_smooth()

    light = bpy.data.lights.new("sun", "SUN")
    light.energy, light.angle, light.color = 3.5, math.radians(1.2), srgb("#fff1d6")[:3]
    lo = bpy.data.objects.new("sun", light)
    from mathutils import Vector
    lo.rotation_euler = Vector(SUN).to_track_quat("Z", "Y").to_euler()
    s.collection.objects.link(lo)

    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    s.world = w
    t = Tree(w.node_tree)
    w.node_tree.nodes.clear()
    amb = t.add("ShaderNodeBackground", None, Color=srgb("#9db8d6"), Strength=0.6).outputs[0]
    sky_file = Path(a.tex) / "sky_equirect.jpg"
    if sky_file.exists():
        co = t.add("ShaderNodeTexCoord").outputs["Generated"]
        rot = t.add("ShaderNodeMapping", None, Vector=co)
        rot.inputs["Rotation"].default_value = (0, 0, -math.pi / 2)  # Blender's image centre is +X; ours is north (+Y)
        env = t.add("ShaderNodeTexEnvironment", {"image": bpy.data.images.load(str(sky_file))}, Vector=rot.outputs[0])
        seen = t.add("ShaderNodeBackground", None, Color=env.outputs[0], Strength=1.0).outputs[0]
    else:
        seen = t.add("ShaderNodeBackground", None, Color=srgb("#bcd6ea"), Strength=1.0).outputs[0]
    cam_ray = t.add("ShaderNodeLightPath").outputs["Is Camera Ray"]
    mixn = t.add("ShaderNodeMixShader", None, i0=cam_ray, i1=amb, i2=seen)
    t.nt.links.new(mixn.outputs[0], t.add("ShaderNodeOutputWorld").inputs[0])

    cam = bpy.data.cameras.new("cam")
    cam.sensor_fit, cam.angle = "VERTICAL", math.radians(65)
    co = bpy.data.objects.new("cam", cam)
    co.location = (0, 0, 1.7)
    co.rotation_euler = (math.radians(90 - a.pitch), 0, -az)
    s.collection.objects.link(co)
    s.camera = co

    s.render.engine = "CYCLES"
    s.cycles.device, s.cycles.samples, s.cycles.use_denoising, s.cycles.seed = "CPU", a.samples, a.denoise, 1
    s.cycles.max_bounces = 3
    s.render.threads_mode, s.render.threads = "FIXED", 2
    s.render.resolution_x, s.render.resolution_y = a.width, a.width * 9 // 16
    s.view_settings.view_transform = "Standard"
    s.view_settings.exposure = a.exposure
    s.render.image_settings.file_format = "JPEG"
    s.render.image_settings.quality = 88
    s.render.filepath = str(Path(a.out).resolve())
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--tex", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--layers", default="grass", help="comma separated; with --blend all are mixed by noise")
    p.add_argument("--blend", action="store_true")
    p.add_argument("--second", type=float, default=0.0)
    p.add_argument("--yaw", type=float, default=60.0, help="view direction, degrees from north, clockwise")
    p.add_argument("--pitch", type=float, default=17.0)
    p.add_argument("--samples", type=int, default=32)
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--exposure", type=float, default=0.3)
    p.add_argument("--denoise", action="store_true", help="off by default: the denoiser smears texture detail")
    scene(p.parse_args())

"""One-handed arming sword, modelled and textured by code (numpy only, no Blender).

    python build_sword.py [out.glb]        default: demos/02-action-rpg/assets/character/sword.glb

glTF axes: origin = middle of the grip, blade along +Y, cutting edges face +X and -X,
flat of the blade faces +Z and -Z.  On the warrior, `weapon_r` has the same axes, so the
sword is attached with an identity transform and its +X edge leads the cut.
"""

import io
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from charlib import gltf_io as g  # noqa: E402

OUT = HERE.parents[2] / "demos/02-action-rpg/assets/character/sword.glb"

# metres along +Y
GRIP = 0.110          # wrapped length, centred on the origin
GUARD_Y = GRIP / 2    # underside of the crossguard
BLADE_Y = GUARD_Y + 0.018
BLADE = 0.760
POMMEL_Y = -GRIP / 2


class Part:
    """Polygons with per-corner UVs; normals are smoothed below `angle` degrees."""

    def __init__(self, name):
        self.name, self.points, self.faces, self.uvs = name, [], [], []

    def quad_strip(self, rings, uv_rings, closed=True):
        """Skin equally sized rings (arrays K x 3); uv_rings has K+1 columns when closed."""
        base = len(self.points)
        k = len(rings[0])
        for ring in rings:
            self.points += [tuple(p) for p in ring]
        for r in range(len(rings) - 1):
            for i in range(k if closed else k - 1):
                j = (i + 1) % k
                a, b = base + r * k, base + (r + 1) * k
                self.faces.append((a + i, a + j, b + j, b + i))
                self.uvs.append((uv_rings[r][i], uv_rings[r][i + 1], uv_rings[r + 1][i + 1], uv_rings[r + 1][i]))

    def cap(self, ring, uv, flip=False):
        """Triangle fan over a convex ring."""
        base = len(self.points)
        self.points += [tuple(p) for p in ring]
        self.points.append(tuple(np.mean(ring, axis=0)))
        centre = base + len(ring)
        for i in range(len(ring)):
            j = (i + 1) % len(ring)
            tri = (base + j, base + i, centre) if flip else (base + i, base + j, centre)
            self.faces.append(tri)
            self.uvs.append((uv, uv, uv))

    def build(self, angle=40.0):
        points = np.array(self.points)
        # weld by position so that smoothing works across separately added pieces
        _, weld = np.unique(np.round(points, 6), axis=0, return_inverse=True)
        weld = weld.reshape(-1)
        tris, corner_uv = [], []
        for face, uv in zip(self.faces, self.uvs):
            for k in range(1, len(face) - 1):
                tri = (face[0], face[k], face[k + 1])
                if len({int(weld[v]) for v in tri}) == 3:
                    tris.append(tri)
                    corner_uv.append((uv[0], uv[k], uv[k + 1]))
        tris, corner_uv = np.array(tris), np.array(corner_uv)
        p = points[tris]
        cross = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        area = np.linalg.norm(cross, axis=1, keepdims=True)
        flat = cross / np.maximum(area, 1e-12)
        around = {}
        for t, tri in enumerate(tris):
            for v in tri:
                around.setdefault(int(weld[v]), []).append(t)
        limit = np.cos(np.radians(angle))
        normals = np.empty_like(p)
        for t, tri in enumerate(tris):
            for c, v in enumerate(tri):
                near = [s for s in around[int(weld[v])] if flat[s] @ flat[t] >= limit]
                total = cross[near].sum(axis=0)
                normals[t, c] = total / np.linalg.norm(total)
        rows = np.concatenate([p, normals, corner_uv], axis=2).reshape(-1, 8).astype(np.float32)
        unique, index = np.unique(np.round(rows, 6), axis=0, return_inverse=True)
        return unique[:, :3], unique[:, 3:6], unique[:, 6:8], index.reshape(-1).astype(np.uint16)


# ------------------------------------------------------------------ texture atlas
# u: blade 0.00-0.25 | grip 0.27-0.52 | metal fittings 0.54-1.00.   v: 0 = top of image.
BLADE_U, GRIP_U, METAL_U = (0.004, 0.246), (0.27, 0.52), (0.56, 0.98)
SIZE = (1024, 512)  # rows, columns


def lerp(a, b, t):
    return a + (b - a) * np.asarray(t, float)


def blade_part():
    """Double-edged blade: bevels, a fuller over the first 62 %, then a ridge to the point."""
    part = Part("blade")
    s = np.array([0, .04, .12, .22, .32, .42, .52, .60, .66, .74, .82, .88, .925, .96, .985, 1.0])
    half_w = np.interp(s, [0, .5, .82, .925, .96, .985, 1.0], [.0270, .0245, .0212, .0165, .0112, .0052, .0002])
    half_t = np.interp(s, [0, .6, .9, 1.0], [.0048, .0040, .0030, .0004])
    groove = np.interp(s, [0, .52, .66], [.55, .55, 0.0])  # fuller depth as a fraction of thickness
    rings, uvs = [], []
    # cross-section, counter-clockwise seen from the point (+Y): x fraction, z fraction
    for y, w, t, d in zip(BLADE_Y - 0.004 + s * (BLADE + 0.004), half_w, half_t, groove):
        lens = lambda x: 1.0 - 0.45 * abs(x) / 0.62  # noqa: E731  slightly convex flats
        xs = np.array([1.0, .62, .30, .16, 0, -.16, -.30, -.62, -1.0])
        zs = np.array([0, lens(.62), 1, 1 - d * .85, 1 - d, 1 - d * .85, 1, lens(.62), 0])
        top = np.stack([xs * w, np.full(9, y), zs * t], axis=1)
        low = np.stack([xs[::-1] * w, np.full(9, y), -zs[::-1] * t], axis=1)[1:-1]
        rings.append(np.concatenate([top, low])[::-1])
        v = float(lerp(.995, .005, (y - BLADE_Y) / BLADE))
        u = lerp(*BLADE_U, .5 + .5 * np.concatenate([xs, xs[::-1][1:]]) * w / half_w[0])
        uvs.append([(float(x), v) for x in u[::-1]])
    part.quad_strip(rings, uvs)
    return part


def ring(radius_x, radius_z, y, sides, power=2.0):
    """Super-ellipse outline in the XZ plane, ordered so that side faces point outwards."""
    a = -2 * np.pi * np.arange(sides) / sides
    c, s = np.cos(a), np.sin(a)
    x = np.sign(c) * np.abs(c) ** (2 / power) * radius_x
    z = np.sign(s) * np.abs(s) ** (2 / power) * radius_z
    return np.stack([x, np.full(sides, y), z], axis=1)


def grip_part():
    """Oval handle, waisted, with raised turns of leather cord modelled as rings."""
    part = Part("grip")
    turns, sides = 9, 12
    ys, rs = [], []
    for i in range(turns):
        for f, bump in ((0.08, 0.0), (0.5, 1.0), (0.92, 0.0)):
            ys.append(lerp(-GRIP / 2, GRIP / 2, (i + f) / turns))
            rs.append(bump)
    # straight core at both ends, hidden inside the guard and the pommel collar
    ys = np.array([-GRIP / 2 - .003, *ys, GRIP / 2 + .004])
    rs = np.array([-2.0, *rs, -2.0])
    body = 0.0128 + 0.0016 * np.cos(ys / GRIP * 2 * np.pi * 0.9 + 0.35)
    rings, uvs = [], []
    for y, bump, r in zip(ys, rs, body):
        r = r + 0.0012 * bump
        outline = ring(r * 1.16, r * .92, y, sides)
        # a slight slant turns the stacked rings into a wrap
        outline[:, 1] += outline[:, 0] * (0.13 if bump >= 0 else 0.0)
        rings.append(outline)
        v = lerp(.995, .505, (y + GRIP / 2) / GRIP)
        uvs.append([(float(lerp(*GRIP_U, i / sides)), float(v)) for i in range(sides + 1)])
    part.quad_strip(rings, uvs)
    return part


def metal_uv(ring_count, sides, v0, v1):
    return [[(float(lerp(*METAL_U, i / sides)), float(lerp(v0, v1, r / (ring_count - 1)))) for i in range(sides + 1)]
            for r in range(ring_count)]


def guard_part():
    """Crossguard: a waisted bar along X whose ends flare and dip towards the blade."""
    part = Part("guard")
    sides = 8
    x = np.array([-.103, -.100, -.088, -.074, -.040, -.022, 0, .022, .040, .074, .088, .100, .103])
    ry = np.array([.0050, .0085, .0100, .0068, .0062, .0092, .0100, .0092, .0062, .0068, .0100, .0085, .0050])
    rz = np.array([.0050, .0082, .0092, .0062, .0068, .0120, .0140, .0120, .0068, .0062, .0092, .0082, .0050])
    rise = 0.016 * (np.abs(x) / .103) ** 2.2
    rings = []
    for xx, a, b, up in zip(x, ry, rz, rise):
        t = 2 * np.pi * (np.arange(sides) + .5) / sides
        rings.append(np.stack([np.full(sides, xx), GUARD_Y + .010 + up + a * np.cos(t), b * np.sin(t)], axis=1))
    uvs = metal_uv(len(rings), sides, .02, .46)
    part.quad_strip(rings, uvs)
    part.cap(rings[0], (.77, .04), flip=True)
    part.cap(rings[-1], (.77, .44))
    # rain guard: small collar where the blade enters
    collar = [ring(.031, .0085, GUARD_Y + .012, 12, 3.0), ring(.030, .0080, BLADE_Y + .008, 12, 3.0),
              ring(.027, .0055, BLADE_Y + .010, 12, 3.0)]
    part.quad_strip(collar, metal_uv(3, 12, .47, .52))
    part.cap(collar[-1], (.77, .50))
    return part


def pommel_part():
    """Faceted wheel pommel on a short neck, with a peened rivet at the end."""
    part = Part("pommel")
    neck = [ring(.0165, .0140, POMMEL_Y + .004, 12), ring(.0172, .0146, POMMEL_Y - .001, 12),
            ring(.0125, .0110, POMMEL_Y - .006, 12), ring(.0110, .0100, POMMEL_Y - .012, 12)]
    part.quad_strip(neck[::-1], metal_uv(4, 12, .53, .60))
    centre, radius, sides = POMMEL_Y - .030, .0225, 12
    rings = []
    for z, r in ((-.0135, .0085), (-.0125, .0130), (-.0100, .0185), (-.0055, radius), (.0055, radius),
                 (.0100, .0185), (.0125, .0130), (.0135, .0085)):
        t = 2 * np.pi * (np.arange(sides) + .5) / sides
        rings.append(np.stack([r * np.cos(t), centre + r * np.sin(t), np.full(sides, z)], axis=1))
    part.quad_strip(rings, metal_uv(len(rings), sides, .62, .92))
    part.cap(rings[0], (.77, .64), flip=True)
    part.cap(rings[-1], (.77, .90))
    rivet = [ring(.0060, .0060, centre - radius + .002, 8), ring(.0055, .0055, centre - radius - .004, 8),
             ring(.0030, .0030, centre - radius - .006, 8)]
    part.quad_strip(rivet[::-1], metal_uv(3, 8, .94, .98))
    part.cap(rivet[-1], (.77, .97), flip=True)
    return part


def noise(shape, cell, rng):
    """Tileable smooth noise, 0..1, with feature size `cell` = (rows, columns) in pixels."""
    from scipy.ndimage import gaussian_filter

    n = gaussian_filter(rng.random(shape), cell, mode="wrap")
    return (n - n.min()) / (n.max() - n.min())


def textures():
    """Base colour, occlusion-roughness-metallic and normal map as float arrays."""
    rows, cols = SIZE
    rng = np.random.default_rng(20261229)
    v, u = np.mgrid[0:rows, 0:cols]
    v, u = (v + .5) / rows, (u + .5) / cols
    color = np.empty((rows, cols, 3))
    rough, metal, ao = np.empty(SIZE), np.ones(SIZE), np.ones(SIZE)
    height = np.zeros(SIZE)
    # brushed steel: grinding marks run across the blade, fine scratches along it
    brush = noise(SIZE, (.6, 9), rng)
    stain = noise(SIZE, (40, 14), rng)
    across = np.abs((u - BLADE_U[0]) / (BLADE_U[1] - BLADE_U[0]) * 2 - 1)
    edge = np.clip((across - .60) / .1, 0, 1)
    fuller = np.clip(1 - across / .30, 0, 1) * np.clip((v - .36) / .1, 0, 1)
    steel = np.array([.74, .76, .79]) * (.93 + .10 * brush + .06 * stain)[..., None]
    steel = steel * (1 - .30 * fuller[..., None]) + .16 * edge[..., None]
    color[:] = steel
    rough[:] = .34 + .12 * (brush - .5) + .10 * (stain - .5) + .12 * fuller - .10 * edge
    height += .25 * brush
    metal[:] = .78  # not 1.0: a pure mirror goes black when it reflects dark ground, some diffuse keeps it readable
    # leather wrap: turns match the modelled rings (9 turns over the lower half of the image)
    g_mask = (u > .258) & (u < .532) & (v > .49)
    turn = ((v - .505) / .49 * 9) % 1.0
    seam = np.exp(-((np.minimum(turn, 1 - turn)) / .07) ** 2)
    grain = noise(SIZE, (1.4, 1.4), rng)
    worn = noise(SIZE, (12, 10), rng)
    leather = np.array([.100, .047, .024]) * (.75 + .45 * grain + .35 * worn)[..., None] * (1 - .6 * seam)[..., None]
    color[g_mask], metal[g_mask] = leather[g_mask], 0.0
    rough[g_mask] = (.72 + .14 * (grain - .5) - .16 * worn)[g_mask]
    ao[g_mask] = (1 - .55 * seam)[g_mask]
    height[g_mask] = (.55 * grain - 1.4 * seam)[g_mask]
    # aged brass
    b_mask = u > .54
    patina, fine = noise(SIZE, (18, 18), rng), noise(SIZE, (1.2, 1.2), rng)
    brass = np.array([.72, .50, .19]) * (.80 + .30 * patina + .08 * fine)[..., None]
    color[b_mask] = brass[b_mask]
    metal[b_mask] = .9
    rough[b_mask] = (.30 + .22 * (1 - patina) + .06 * fine)[b_mask]
    height[b_mask] = (.35 * fine)[b_mask]
    dv, du = np.gradient(height)
    normal = np.stack([-du * 1.1, dv * 1.1, np.ones(SIZE)], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    # base colour above is linear light; image files store sRGB
    srgb = np.where(color < .0031308, color * 12.92, 1.055 * np.clip(color, 0, 1) ** (1 / 2.4) - .055)
    return srgb, np.stack([ao, rough, metal], axis=-1), normal * .5 + .5


def jpeg(array, quality):
    from PIL import Image

    data = (np.clip(array, 0, 1) * 255 + .5).astype(np.uint8)
    out = io.BytesIO()
    Image.fromarray(data).save(out, "JPEG", quality=quality, subsampling=0, optimize=True)
    return out.getvalue()


def build(out):
    model = g.Gltf.empty()
    prim_arrays = [part.build() for part in (blade_part(), grip_part(), guard_part(), pommel_part())]
    pos, nor, uv, idx, base = [], [], [], [], 0
    for p, n, t, i in prim_arrays:
        pos.append(p), nor.append(n), uv.append(t), idx.append(i.astype(np.uint32) + base)
        base += len(p)
    index = np.concatenate(idx)
    prim = {"attributes": {"POSITION": model.add(np.concatenate(pos), "VEC3", 34962, bounds=True),
                           "NORMAL": model.add(np.concatenate(nor), "VEC3", 34962),
                           "TEXCOORD_0": model.add(np.concatenate(uv), "VEC2", 34962)},
            "indices": model.add(index.astype(np.uint16), "SCALAR", 34963), "material": 0}
    images = [jpeg(a, q) for a, q in zip(textures(), (84, 82, 84))]
    data = model.data
    data["images"] = [{"name": n, "mimeType": "image/jpeg", "bufferView": model.add_view(raw)}
                      for n, raw in zip(("sword_basecolor", "sword_orm", "sword_normal"), images)]
    data["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]
    data["textures"] = [{"source": i, "sampler": 0} for i in range(3)]
    data["materials"] = [{"name": "sword", "pbrMetallicRoughness": {
        "baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 1}},
        "occlusionTexture": {"index": 1}, "normalTexture": {"index": 2}}]
    data["meshes"] = [{"name": "sword", "primitives": [prim]}]
    data["nodes"] = [{"name": "sword", "mesh": 0}]
    data["scenes"][0]["nodes"] = [0]
    size = model.save(out)
    low, high = np.concatenate(pos).min(0), np.concatenate(pos).max(0)
    print(f"{out}: {size / 1024:.0f} KB, {len(index) // 3} triangles, {base} vertices, "
          f"length {high[1] - low[1]:.3f} m (y {low[1]:.3f} .. {high[1]:.3f}), guard {high[0] - low[0]:.3f} m")
    # outward winding check: every part must have positive volume
    for part, (p, _, _, i) in zip(("blade", "grip", "guard", "pommel"), prim_arrays):
        a, b, c = p[i.reshape(-1, 3)].transpose(1, 0, 2).astype(float)
        volume = np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6
        print(f"   {part:7s} {len(i) // 3:5d} triangles, signed volume {volume * 1e6:8.1f} cm3")
    return size


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)

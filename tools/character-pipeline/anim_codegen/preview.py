"""Fast pictures of any clip on any skinned mesh: numpy skinning + a painter's-algorithm rasteriser. No Blender, no Godot.

  python preview.py CHARACTER.glb idle,walk [--clips CLIPS.glb] [--sword SWORD.glb] [--views side,game] [--frames 8] --out x.jpg
  python preview.py CHARACTER.glb attack_1 --times 0.2,0.3,0.4 --views game,top --out x.jpg
  python preview.py CHARACTER.glb walk+run --out mix.jpg            50/50 pose mix of two clips at equal phase

One row per clip and view, one column per frame.  About 0.15 s per figure.  Flat shading, true colours, no shadows: good for
judging poses, silhouettes and whether the sword can be seen; use qa/run_godot_check.py to judge the look.
"""
import argparse
import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from charlib import gltf_io as g, rigdef, transfer  # noqa: E402

SWORD = HERE.parents[2] / "demos/02-action-rpg/assets/character/sword.glb"
# name: (camera position, target, vertical field of view); the character faces +Z, its right is -X. "game" and "side" are
# the cameras of qa/godot_check.
VIEWS = {
    "game": ((0, 2.5, -4.0), (0, 1.2, 0), 60), "gamezoom": ((0, 2.5, -4.0), (0, 1.0, 0), 36),
    "side": ((-4.6, 1.1, 0), (0, .95, 0), 32), "left": ((4.6, 1.1, 0), (0, .95, 0), 32),
    "front": ((0, 1.1, 4.6), (0, .95, 0), 32), "back": ((0, 1.1, -4.6), (0, .95, 0), 32),
    "q": ((-2.7, 1.5, 3.3), (0, .92, 0), 32), "bq": ((-2.7, 1.7, -3.3), (0, .92, 0), 34),
    "top": ((0, 6.5, .2), (0, .9, .2), 24)}
LIGHT = np.array([-.35, .8, -.45]) / np.linalg.norm([-.35, .8, -.45])


def triangles(gltf, node):
    """(positions, indices, colour per triangle, joints, weights) of one mesh node, vertices in mesh space."""
    out, base = [], 0
    for prim in gltf.data["meshes"][gltf.data["nodes"][node]["mesh"]]["primitives"]:
        at = prim["attributes"]
        v = gltf.read(at["POSITION"]).astype(float)
        f = gltf.read(prim["indices"]).astype(int).reshape(-1, 3)
        colour = np.array([[.6, .6, .62]]).repeat(len(f), 0)
        if "material" in prim:
            pbr = gltf.data["materials"][prim["material"]].get("pbrMetallicRoughness", {})
            colour = np.array([pbr.get("baseColorFactor", (1, 1, 1, 1))[:3]], float).repeat(len(f), 0) ** (1 / 2.2)
            tex = pbr.get("baseColorTexture")
            if tex and "TEXCOORD_0" in at:
                image = gltf.data["images"][gltf.data["textures"][tex["index"]]["source"]]
                view = gltf.data["bufferViews"][image["bufferView"]]
                start = view.get("byteOffset", 0)
                img = Image.open(io.BytesIO(bytes(gltf.blob[start:start + view["byteLength"]]))).convert("RGB")
                img = np.asarray(img.resize((512, 512), Image.BOX), float) / 255
                uv = gltf.read(at["TEXCOORD_0"])[f].mean(1) % 1.0
                colour = colour * img[(uv[:, 1] * 511).astype(int), (uv[:, 0] * 511).astype(int)]
        skin = (gltf.read(at["JOINTS_0"]).astype(int), gltf.read(at["WEIGHTS_0"]).astype(float)) if "JOINTS_0" in at else None
        out.append((v, f + base, colour, skin))
        base += len(v)
    v, f, c = (np.concatenate([o[k] for o in out]) for k in range(3))
    skin = [np.concatenate([o[3][k] for o in out]) for k in (0, 1)] if out[0][3] else None
    return v, f, c, skin


def split_long(v, f, c, limit):
    """Cut long triangles, so that sorting whole triangles by depth works for a blade."""
    while True:
        e = np.linalg.norm(v[f] - v[f[:, [1, 2, 0]]], axis=2)
        long = e.max(1) > limit
        if not long.any():
            return v, f, c
        k = e[long].argmax(1)
        t = f[long]
        r = np.arange(len(t))
        a, b, o = t[r, k], t[r, (k + 1) % 3], t[r, (k + 2) % 3]
        m = len(v) + r
        v = np.concatenate([v, (v[a] + v[b]) / 2])
        f = np.concatenate([f[~long], np.stack([a, m, o], 1), np.stack([m, b, o], 1)])
        c = np.concatenate([c[~long], c[long], c[long]])


class Figure:
    """A skinned character with a sword, posed by clips of any library on the same bone names."""

    def __init__(self, mesh, sword=SWORD, scale_hips=True):
        self.gltf = g.Gltf.load(mesh)
        rigdef.ensure_weapon_bone(self.gltf)
        d = self.gltf.data
        self.rig = g.Rig.from_gltf(self.gltf)
        node = next(i for i, n in enumerate(d["nodes"]) if "mesh" in n and "skin" in n)
        self.v, self.f, self.c, (j, w) = triangles(self.gltf, node)
        skin = d["skins"][d["nodes"][node]["skin"]]
        names = [d["nodes"][i]["name"] for i in skin["joints"]]
        ibm = self.gltf.read(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)
        order = np.array([self.rig.index[n] for n in names])
        self.bone, self.weight = order[j], w / w.sum(1, keepdims=True)
        self.ibm = np.zeros((len(self.rig.names), 4, 4))
        self.ibm[order] = ibm
        self.sword = None
        if sword:
            s = g.Gltf.load(sword)
            sv, sf, sc, _ = triangles(s, next(i for i, n in enumerate(s.data["nodes"]) if "mesh" in n))
            self.sword = split_long(sv, sf, sc, .06)

    def pose(self, clip_rig, clip):
        """A clip on this skeleton: (positions (F,J,3), rotations (F,J,4))."""
        new, _, _ = transfer.transfer_clip(clip, clip_rig, self.rig)
        return self.rig.fk(new.q, new.t)

    def skin(self, pos, rot):
        """Vertices of one frame."""
        m = np.zeros((len(pos), 4, 4))
        m[:, :3, :3], m[:, :3, 3], m[:, 3, 3] = g.qto_matrix(rot), pos, 1
        m = (m @ self.ibm)[:, :3]
        out = np.zeros_like(self.v)
        for k in range(self.bone.shape[1]):
            t = m[self.bone[:, k]]
            out += self.weight[:, k, None] * (np.einsum("nij,nj->ni", t[:, :, :3], self.v) + t[:, :, 3])
        return out

    def scene(self, pos, rot):
        """(vertices, triangles, colours, is-sword flag per triangle)."""
        v, f, c = self.skin(pos, rot), self.f, self.c
        flag = np.zeros(len(f), bool)
        if self.sword:
            sv, sf, sc = self.sword
            k = self.rig.index["weapon_r"]
            sv = sv @ g.qto_matrix(rot[k]).T + pos[k]
            f = np.concatenate([f, sf + len(v)])
            v, c, flag = np.concatenate([v, sv]), np.concatenate([c, sc]), np.append(flag, np.ones(len(sf), bool))
        return v, f, c, flag


def camera(view, size):
    eye, target, fov = (np.array(x, float) for x in VIEWS[view])
    z = eye - target
    z /= np.linalg.norm(z)
    up = np.array([0, 0, 1.0]) if abs(z[1]) > .99 else np.array([0, 1.0, 0])
    x = np.cross(up, z)
    x /= np.linalg.norm(x)
    R = np.stack([x, np.cross(z, x), z])
    focal = size[1] / 2 / np.tan(np.radians(fov / 2))

    def project(p):
        q = (p - eye) @ R.T
        depth = np.maximum(-q[..., 2], .05)
        return np.stack([size[0] / 2 + focal * q[..., 0] / depth, size[1] / 2 - focal * q[..., 1] / depth], -1), depth
    return project, eye


def ground(draw, project, size, scroll=0.0):
    for k in range(-12, 13):
        for a, b in (((k * .5, 0, -3), (k * .5, 0, 9)), ((-6, 0, k * .5 - scroll % .5), (6, 0, k * .5 - scroll % .5))):
            p, d = project(np.array([a, b], float))
            if d.min() > .06:
                draw.line([tuple(p[0]), tuple(p[1])], fill=(150, 154, 142), width=1)


def picture(scene, view, size=(300, 340), label="", ss=2, scroll=0.0, trail=None):
    """One figure as an RGB image. trail: (points (n,2,3), colour) quads drawn behind everything, e.g. the blade's path."""
    v, f, c, _ = scene
    big = (size[0] * ss, size[1] * ss)
    project, eye = camera(view, big)
    img = Image.new("RGB", big, (176, 178, 170))
    draw = ImageDraw.Draw(img)
    ground(draw, project, big, scroll)
    shade = v * [1, 0, 1] + [0, .002, 0] + v[:, 1:2] * [.45, 0, .5]
    p2, _ = project(shade)
    for t in p2[f[::2]]:
        draw.polygon([tuple(q) for q in t], fill=(140, 143, 138))
    if trail is not None:
        points, colour = trail
        q, _ = project(points)
        for i in range(len(q) - 1):
            draw.polygon([tuple(q[i, 0]), tuple(q[i, 1]), tuple(q[i + 1, 1]), tuple(q[i + 1, 0])], fill=colour)
    t = v[f]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    middle = t.mean(1)
    front = np.einsum("ij,ij->i", n, eye - middle) > 0
    p, _ = project(v)
    depth = np.linalg.norm(middle - eye, axis=1)
    light = .45 + .70 * np.clip(n @ LIGHT, 0, 1) + .12 * np.clip(n @ -LIGHT, 0, 1)
    rgb = (np.clip(c * light[:, None] * 1.25, 0, 1) * 255).astype(int)
    keep = np.where(front)[0]
    keep = keep[np.argsort(-depth[keep], kind="stable")]
    pts, cols = p[f[keep]].reshape(-1, 6), rgb[keep]
    for q, k in zip(pts.tolist(), cols.tolist()):
        draw.polygon(q, fill=tuple(k))
    img = img.resize(size, Image.BOX)
    if label:
        ImageDraw.Draw(img).text((5, 4), label, fill=(20, 20, 30))
    return img


def blade_view(figure, pos, rot, view="game", px=520):
    """How well the sword can be seen in one frame, on the blade from 7 to 83 cm:
    share outside the body's outline, share not hidden behind the body, length on screen / largest possible, and
    |cos| between the flat's normal and the view direction (1 = flat to the camera, 0 = edge-on)."""
    v = figure.skin(pos, rot)
    project, eye = camera(view, (px, px))
    p, d = project(v)
    img = Image.new("L", (px, px), 0)
    draw = ImageDraw.Draw(img)
    for q in p[figure.f].reshape(-1, 6).tolist():
        draw.polygon(q, fill=255)
    k = figure.rig.index["weapon_r"]
    R = g.qto_matrix(rot[k])
    s = np.linspace(.07, .83, 39)[:, None]
    pts = pos[k] + s * R[:, 1]
    q, dq = project(pts)
    i = np.clip(np.round(q).astype(int), 0, px - 1)
    outside = np.asarray(img)[i[:, 1], i[:, 0]] == 0
    # not hidden: no body triangle in front; approximated with the nearest body vertex on screen within 5 px
    hidden = np.zeros(len(pts), bool)
    for a in np.where(~outside)[0]:
        near = np.linalg.norm(p - q[a], axis=1) < px / 130
        hidden[a] = near.any() and d[near].min() < dq[a]
    to_eye = (eye - pts.mean(0)) / np.linalg.norm(eye - pts.mean(0))
    full = .76 * px / 2 / np.tan(np.radians(VIEWS[view][2] / 2)) / dq.mean()
    return dict(outside=float(outside.mean()), seen=float((~hidden).mean()),
                length=float(np.linalg.norm(q[-1] - q[0]) / full), flat=float(abs(R[:, 2] @ to_eye)))


def load_clips(path):
    source = g.Gltf.load(path)
    rig = g.Rig.from_gltf(source)
    return rig, {n: g.read_clip(source, n, rig) for n in g.clip_names(source)}


def at_time(clip, t):
    """Pose (q, t) of a clip at any time."""
    x = min(max(t * clip.fps, 0), len(clip) - 1)
    i = min(int(x), max(len(clip) - 2, 0))
    j = min(i + 1, len(clip) - 1)
    return g.qslerp(clip.q[i], clip.q[j], np.full(clip.q.shape[1], x - i)), clip.t[i] + (clip.t[j] - clip.t[i]) * (x - i)


def mix_clips(a, b, share=.5, count=24):
    """Pose mix of two gaits at equal phase, the way a game blends them: rotations slerped, hips interpolated."""
    out = g.Clip(f"{a.name}+{b.name}", count / ((1 - share) * a.length + share * b.length), a.q[:1].repeat(count + 1, 0),
                 a.t[:1].repeat(count + 1, 0), a.bones, True)
    for i in range(count + 1):
        (qa, ta), (qb, tb) = at_time(a, i / count * a.length), at_time(b, i / count * b.length)
        out.q[i], out.t[i] = g.qslerp(qa, qb, np.full(len(qa), share)), ta + (tb - ta) * share
    return out


def sheet(rows, size=(230, 270)):
    """rows: [[image, ...], ...] -> one image."""
    out = Image.new("RGB", (max(len(r) for r in rows) * (size[0] + 4), len(rows) * (size[1] + 4)), "white")
    for y, row in enumerate(rows):
        for x, im in enumerate(row):
            out.paste(im, (x * (size[0] + 4) + 2, y * (size[1] + 4) + 2))
    return out


def rows_for(figure, rig, clip, times, views, size):
    small = g.Clip(clip.name, 1, *(np.stack(x) for x in zip(*[at_time(clip, t) for t in times])), clip.bones)
    pos, rot = figure.pose(rig, small)
    scenes = [figure.scene(p, r) for p, r in zip(pos, rot)]
    return [[picture(s, v, size, f"{clip.name} {t:.2f}s" if i or len(views) == 1 else f"{clip.name} {t:.2f}s  {v}")
             for i, (s, t) in enumerate(zip(scenes, times))] for v in views]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("character", help="skinned mesh .glb on the canonical bone names")
    ap.add_argument("names", help="clips, comma separated; a+b mixes two gaits")
    ap.add_argument("--clips", help=".glb with the clips (default: the character file)")
    ap.add_argument("--sword", default=str(SWORD))
    ap.add_argument("--views", default="side,game")
    ap.add_argument("--frames", type=int, default=8)
    ap.add_argument("--times", type=lambda t: [float(x) for x in t.split(",")])
    ap.add_argument("--size", type=lambda t: tuple(int(x) for x in t.split("x")), default=(200, 250))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    figure = Figure(a.character, a.sword)
    rig, clips = load_clips(a.clips or a.character)
    rows = []
    for name in a.names.split(","):
        clip = mix_clips(*(clips[n] for n in name.split("+"))) if "+" in name else clips[name]
        times = a.times or np.linspace(0, clip.length, a.frames)
        rows += rows_for(figure, rig, clip, times, a.views.split(","), a.size)
    sheet(rows, a.size).save(a.out, quality=86)
    print(a.out)


if __name__ == "__main__":
    main()

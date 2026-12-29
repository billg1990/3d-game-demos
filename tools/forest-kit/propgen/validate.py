"""Checks on the exported GLB bytes (not on Blender's idea of them)."""
import json
import struct
from pathlib import Path

import numpy as np

TYPES = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class Glb:
    def __init__(self, path):
        data = Path(path).read_bytes()
        magic, version, length = struct.unpack("<4sII", data[:12])
        assert magic == b"glTF" and version == 2 and length == len(data)
        size = struct.unpack("<I", data[12:16])[0]
        self.json = json.loads(data[20:20 + size])
        self.bin = data[20 + size + 8:]
        self.bytes = len(data)

    def view(self, index):
        v = self.json["bufferViews"][index]
        start = v.get("byteOffset", 0)
        return self.bin[start:start + v["byteLength"]]

    def accessor(self, index):
        a = self.json["accessors"][index]
        assert "byteStride" not in self.json["bufferViews"][a["bufferView"]]
        raw = np.frombuffer(self.view(a["bufferView"]), TYPES[a["componentType"]],
                            a["count"] * WIDTH[a["type"]], a.get("byteOffset", 0))
        out = raw.reshape(a["count"], -1)
        return out / np.iinfo(raw.dtype).max if a.get("normalized") else out

    def mesh(self, node):
        """Attribute arrays (joined over primitives) and triangle indices."""
        merged, tris, base = {}, [], 0
        for prim in self.json["meshes"][node["mesh"]]["primitives"]:
            attributes = {k: self.accessor(i) for k, i in prim["attributes"].items()}
            for k, a in attributes.items():
                merged.setdefault(k, []).append(a)
            tris.append(self.accessor(prim["indices"]).astype(np.int64).reshape(-1, 3) + base)
            base += len(attributes["POSITION"])
        return {k: np.concatenate(v) for k, v in merged.items()}, np.concatenate(tris)


def check(path, catalogue):
    """Print a table, return the list of problems."""
    models = json.loads(Path(catalogue).read_text())["models"]
    glb, bad = Glb(path), []
    j = glb.json
    need = lambda ok, text: None if ok else bad.append(f"{Path(path).name}: {text}")
    wanted = [lod for m in models.values() if m["file"] == f"models/{Path(path).name}" for lod in m["lods"]]
    names = [j["nodes"][i]["name"] for i in j["scenes"][0]["nodes"]]
    need(sorted(names) == sorted(wanted), f"nodes {names}, expected {wanted}")
    need(len(j["nodes"]) == len(wanted), "extra nodes")
    need("extensionsRequired" not in j, "extensionsRequired present")
    need(not {"skins", "animations", "cameras"} & set(j), "skins, animations or cameras present")
    image_bytes = [len(glb.view(i["bufferView"])) for i in j["images"]]
    need(len(j["images"]) == 2 and all(i["mimeType"] == "image/jpeg" for i in j["images"]), "images are not 2 JPEGs")
    for m in j["materials"]:
        need(m["name"].startswith(("rock", "wood", "bark", "stone")), f"material name {m['name']}")
        need(m.get("alphaMode", "OPAQUE") == "OPAQUE" and not m.get("doubleSided"), f"{m['name']} not opaque single-sided")
        pbr = m["pbrMetallicRoughness"]
        need("baseColorTexture" in pbr and "normalTexture" in m and pbr.get("metallicFactor", 1) == 0, f"{m['name']} setup")
    print(f"{'node':10} {'tris':>5} {'verts':>5} {'radius':>6} {'min y':>6} {'max y':>6}  size x,y,z            texel px/m (5% / median)")
    texture = {"rocks.glb": (1024, 1024), "props.glb": (1024, 2048)}[Path(path).name]
    for index in j["scenes"][0]["nodes"]:
        node = j["nodes"][index]
        name = node["name"]
        need(not {"translation", "rotation", "scale", "matrix", "children"} & set(node), f"{name} has a transform")
        a, tris = glb.mesh(node)
        p = a["POSITION"]
        entry = models[name]
        budget, nominal = entry["tri_budget"][0], entry["nominal"]
        need(len(tris) <= budget, f"{name}: {len(tris)} triangles, budget {budget}")
        need({"POSITION", "NORMAL", "TEXCOORD_0", "COLOR_0"} == set(a), f"{name}: attributes {sorted(a)}")
        need(np.allclose(np.linalg.norm(a["NORMAL"], axis=1), 1, atol=1e-2), f"{name}: normals not unit length")
        need(a["COLOR_0"][:, :3].min() >= 0.15 and a["COLOR_0"].max() <= 1.0, f"{name}: colour range")
        low, high = p.min(0), p.max(0)
        radius = float(np.linalg.norm(p[p[:, 1] > 0][:, [0, 2]], axis=1).max())
        e1, e2 = p[tris[:, 1]] - p[tris[:, 0]], p[tris[:, 2]] - p[tris[:, 0]]
        area = np.linalg.norm(np.cross(e1, e2), axis=1) / 2
        uv = a["TEXCOORD_0"] * texture
        u1, u2 = uv[tris[:, 1]] - uv[tris[:, 0]], uv[tris[:, 2]] - uv[tris[:, 0]]
        density = np.sqrt(np.abs(u1[:, 0] * u2[:, 1] - u1[:, 1] * u2[:, 0]) / 2 / np.maximum(area, 1e-9))
        order = np.argsort(density)
        cum = np.cumsum(area[order]) / area.sum()
        q = [density[order][np.searchsorted(cum, f)] for f in (0.05, 0.5)]
        need(area.min() > 1e-9, f"{name}: {int((area <= 1e-9).sum())} zero-area triangles")
        # stored normals must agree with the winding
        fn = np.cross(e1, e2)
        need(((a["NORMAL"][tris].mean(1) * fn).sum(1) > 0).mean() > 0.985, f"{name}: normals against winding")
        print(f"{name:10} {len(tris):5} {len(p):5} {radius:6.2f} {low[1]:6.2f} {high[1]:6.2f}  "
              f"{np.round(high - low, 2)}   {q[0]:.0f} / {q[1]:.0f}")
        if name == "bridge_a":
            bad += check_bridge(p, tris, entry)
            continue
        need(-0.35 <= low[1] <= -0.02, f"{name}: min y {low[1]:.2f}")
        if name == "log_a":
            need(abs(high[2] - low[2] - nominal["length_m"]) < 0.3, "log length")
        else:
            need(abs(high[1] / nominal["height_m"] - 1) < 0.2, f"{name}: height {high[1]:.2f}")
            if name == "stump_a":  # the nominal radius is the trunk; the roots reach further
                body = p[p[:, 1] > 0.3]
                radius = float(np.linalg.norm(body[:, [0, 2]], axis=1).max())
            need(abs(radius / nominal["radius_m"] - 1) < 0.2, f"{name}: radius {radius:.2f}")
    print(f"{Path(path).name}: {glb.bytes} bytes = images {sum(image_bytes)} ({image_bytes}) + geometry and JSON {glb.bytes - sum(image_bytes)}")
    return bad


def surface_height(p, tris, x, z):
    """Highest surface above each (x, z) sample."""
    best = np.full(len(x), -np.inf)
    for a, b, c in p[tris]:
        d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
        if abs(d) < 1e-12:
            continue
        u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
        v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
        inside = (u >= 0) & (v >= 0) & (u + v <= 1)
        best[inside] = np.maximum(best[inside], (u * a[1] + v * b[1] + (1 - u - v) * c[1])[inside])
    return best


def check_bridge(p, tris, entry):
    bad = []
    x, z = (g.ravel() for g in np.meshgrid(np.linspace(-0.99, 0.99, 67), np.linspace(-5.99, 5.99, 2397)))
    top = surface_height(p, tris, x, z)
    solid = top > -0.03  # the rest looks down a gap between two planks
    print(f"  deck between the rails: top {top[solid].min() * 1000:+.1f} .. {top[solid].max() * 1000:+.1f} mm, "
          f"gaps {100 * (1 - solid.mean()):.1f} % of the area")
    if top[solid].min() < -0.0125 or top.max() > 0.01:  # chamfered plank edges dip a little further
        bad.append("bridge deck is not flat within a centimetre")
    if (~solid).mean() > 0.06:
        bad.append("bridge gaps too large")
    used = p[tris]
    above = used[used[..., 1].max(1) > 0.02]
    inner = np.abs(above[..., 0]).min()
    print(f"  everything above +2 cm keeps |x| >= {inner:.3f}")
    if inner < 1.0:
        bad.append(f"bridge: geometry above the deck at |x| = {inner:.3f}")
    if np.abs(above[..., 0]).max() > 1.20:
        bad.append("bridge rails outside the deck width")
    low, high = p.min(0), p.max(0)
    deck = p[np.abs(p[:, 1]) < 0.055]
    print(f"  deck x {deck[:, 0].min():.3f}..{deck[:, 0].max():.3f}  z {deck[:, 2].min():.3f}..{deck[:, 2].max():.3f}  "
          f"rail top {high[1]:.3f}  lowest {low[1]:.3f}")
    if abs(high[1] - 1.0) > 0.03 or abs(low[1] + 2.5) > 0.05:
        bad.append("bridge rail or post height")
    if abs(deck[:, 2].min() + 6) > 0.02 or abs(deck[:, 2].max() - 6) > 0.02:
        bad.append("bridge deck does not end at z = +-6")
    for side in (-1, 1):  # colliders enclose the rails (posts excluded: they continue below the deck)
        box = entry["colliders"][1 if side < 0 else 2]
        rail = above[np.sign(above[..., 0].mean(1)) == side]
        reach = np.abs(rail[..., 0] - box["center"][0]).max() - box["size"][0] / 2
        print(f"  rail {side:+d}: sticks {reach * 1000:+.0f} mm out of its collider")
        if reach > 0.02:
            bad.append(f"rail {side:+d} is {reach:.3f} m outside its collider")
    return bad

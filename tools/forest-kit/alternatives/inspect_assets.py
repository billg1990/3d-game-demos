#!/usr/bin/env python3
"""Print facts about third-party model files: triangles, size, pivot, materials, textures, attributes, extensions.

    python -I inspect_assets.py FILE_OR_DIR [...] [--match REGEX] [--json out.json]

GLB/glTF is read directly from the file (standard library only), so the numbers describe the file and not what some
importer made of it. FBX and OBJ are imported with Blender (`bpy`), which must then be available; those rows are
marked "via bpy". Run with `-I` because the inputs are downloads (see NOTES.md).

Columns: tris; size x*y*z in metres as stored (Y up); min y (the pivot is at the base when this is about 0);
centre offset in x/z; materials as name[alphaMode,2=double sided,T=base texture,N=normal map]; attributes; extras.
"""
import argparse
import base64
import itertools
import json
import re
import struct
import sys
from pathlib import Path

EXT = {".glb", ".gltf", ".fbx", ".obj"}
COMPRESSION = {"KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_mesh_quantization"}


def load_gltf(path):
    """-> (json, first binary chunk or None)"""
    data = path.read_bytes()
    if data[:4] == b"glTF":
        n, _ = struct.unpack_from("<II", data, 12)
        js = json.loads(data[20:20 + n])
        off = 20 + n
        return js, (data[off + 8:off + 8 + struct.unpack_from("<I", data, off)[0]] if off + 8 <= len(data) else None)
    return json.loads(data), None


def image_info(raw):
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", raw[16:24])
        return f"PNG {w}x{h}"
    if raw[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(raw):
            marker, size = raw[i + 1], struct.unpack(">H", raw[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", raw[i + 5:i + 9])
                return f"JPEG {w}x{h}"
            i += 2 + size
    return "?"


def mat_mul(a, b):
    return [[sum(a[r][k] * b[k][c] for k in range(4)) for c in range(4)] for r in range(4)]


def node_matrix(n):
    if "matrix" in n:
        m = n["matrix"]
        return [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    x, y, z, w = n.get("rotation", [0, 0, 0, 1])
    s, t = n.get("scale", [1, 1, 1]), n.get("translation", [0, 0, 0])
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[r[i][j] * s[j] for j in range(3)] + [t[i]] for i in range(3)] + [[0, 0, 0, 1]]


def inspect_gltf(path):
    js, blob = load_gltf(path)
    acc, meshes, nodes = js.get("accessors", []), js.get("meshes", []), js.get("nodes", [])
    lo, hi, tris, attrs, used, warn = [1e30] * 3, [-1e30] * 3, 0, set(), set(), []

    def visit(i, parent):
        nonlocal tris
        m = mat_mul(parent, node_matrix(nodes[i]))
        if "mesh" in nodes[i]:
            for p in meshes[nodes[i]["mesh"]]["primitives"]:
                pos = acc[p["attributes"]["POSITION"]]
                tris += (acc[p["indices"]]["count"] if "indices" in p else pos["count"]) // 3
                attrs.update(p["attributes"])
                used.add(p.get("material"))
                for corner in itertools.product(*zip(pos["min"], pos["max"])):
                    for k in range(3):
                        v = sum(m[k][c] * corner[c] for c in range(3)) + m[k][3]
                        lo[k], hi[k] = min(lo[k], v), max(hi[k], v)
        for c in nodes[i].get("children", []):
            visit(c, m)

    identity = [[float(r == c) for c in range(4)] for r in range(4)]
    for i in js["scenes"][js.get("scene", 0)]["nodes"]:
        visit(i, identity)
    images = []
    for im in js.get("images", []):
        if "bufferView" in im and blob:
            bv = js["bufferViews"][im["bufferView"]]
            raw = blob[bv.get("byteOffset", 0):bv.get("byteOffset", 0) + bv["byteLength"]]
        elif im.get("uri", "").startswith("data:"):
            raw = base64.b64decode(im["uri"].split(",", 1)[1])
        else:
            target = (path.parent / im.get("uri", "")).resolve()
            if path.parent.resolve() not in target.parents or not target.is_file():
                images.append(f"MISSING {im.get('uri')}")
                continue
            raw = target.read_bytes()
        images.append(f"{image_info(raw)} {len(raw) // 1024}KB")
    mats = []
    for i in sorted(used, key=lambda v: -1 if v is None else v):
        m = {} if i is None else js["materials"][i]
        pbr = m.get("pbrMetallicRoughness", {})
        flags = m.get("alphaMode", "OPAQUE") + (",2" if m.get("doubleSided") else "") + \
            (",T" if "baseColorTexture" in pbr else "") + (",N" if "normalTexture" in m else "")
        mats.append(f"{m.get('name', '(none)')}[{flags}]")
    ext = sorted(set(js.get("extensionsRequired", [])) | set(js.get("extensionsUsed", [])))
    if COMPRESSION & set(ext):
        warn.append("COMPRESSED: Godot 4.8 refuses it")
    return dict(tris=tris, lo=lo, hi=hi, materials=mats, images=images, attributes=sorted(attrs), extensions=ext,
                nodes=len(nodes), warnings=warn, reader="file")


def inspect_bpy(path):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if path.suffix.lower() == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path))
    else:
        bpy.ops.wm.obj_import(filepath=str(path))
    bpy.context.view_layer.update()
    lo, hi, tris, mats, nobj = [1e30] * 3, [-1e30] * 3, 0, [], 0
    for ob in bpy.data.objects:
        if ob.type != "MESH":
            continue
        nobj += 1
        tris += sum(len(p.vertices) - 2 for p in ob.data.polygons)
        mats += [m.name for m in ob.data.materials if m]
        for v in ob.data.vertices:
            w = ob.matrix_world @ v.co
            for k, c in enumerate((w.x, w.z, -w.y)):
                lo[k], hi[k] = min(lo[k], c), max(hi[k], c)
    return dict(tris=tris, lo=lo, hi=hi, materials=mats, images=[], attributes=[], extensions=[], nodes=nobj,
                warnings=[], reader="via bpy")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+", type=Path)
    ap.add_argument("--match", default="")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    files = [f for p in a.paths for f in (sorted(p.rglob("*")) if p.is_dir() else [p])
             if f.suffix.lower() in EXT and ".git" not in f.parts and re.search(a.match, f.name)]
    out, bad = {}, 0
    for f in files:
        try:
            r = (inspect_gltf if f.suffix.lower() in (".glb", ".gltf") else inspect_bpy)(f)
        except Exception as e:  # a broken download must not stop the survey
            bad += 1
            print(f"ERR {f.name}: {type(e).__name__}: {e}")
            continue
        out[str(f)] = r
        size = [h - l for l, h in zip(r["lo"], r["hi"])]
        cx, cz = (r["lo"][0] + r["hi"][0]) / 2, (r["lo"][2] + r["hi"][2]) / 2
        print(f"{f.name[:34]:34s} {r['tris']:6d} tris  {size[0]:6.2f}*{size[1]:6.2f}*{size[2]:6.2f}  miny {r['lo'][1]:6.2f}  "
              f"off {cx:5.2f},{cz:5.2f}  {f.stat().st_size // 1024:5d}KB  {'; '.join(r['materials'])}  "
              f"{' '.join(r['attributes'])}  {' | '.join(r['images'])} {' '.join(r['extensions'] + r['warnings'])}")
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))
    print(f"{len(out)} files read, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

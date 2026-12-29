"""Build the static, textured rifle into a WORK directory and check it. Exits 1 if any check fails.

    python build_model.py WORK_DIR [--texture-size 2048] [--quality final|draft|clay] [--skip-build]
                          (--harness DIR | --skip-web)

Writes WORK_DIR/rifle_static.glb and WORK_DIR/model_stats.json.  The animated file that ships is made
by build.py, which calls the same rifle_model.build().  The Khronos validator and the Three.js load
use the Node harness given by --harness (needs WEAPON_NODE_MODULES, see shot.js there).
"""
import argparse
import hashlib
import json
import math
import re
import struct
import subprocess
import sys
import time
from pathlib import Path

import bpy                                           # first: it provides bmesh and mathutils
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).parent))
import rifle_model
import rifle_spec as S
from model import parts

MAX_BYTES, TRIANGLES = 4_500_000, (15_000, 40_000)
PROBLEMS = []


def expect(condition, message):
    if not condition:
        PROBLEMS.append(message)
    print(("ok    " if condition else "FAIL  ") + message, flush=True)


# ------------------------------------------------------------------ source solids


def check_solids():
    """Before joining and culling, every part must be a closed, outward-facing solid that does not fold
    back on itself. A fold comes from bevels that are wider than the strip between them: the mesh stays
    closed, but part of the strip faces inwards and one looks into the model through a slit."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bad, folded = [], []
    for part in parts.build_parts():
        if part.node == parts.GLASS:
            continue
        bm = bmesh.new()
        bm.from_mesh(part.obj.data)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        open_edges = sum(1 for e in bm.edges if len(e.link_faces) != 2)
        loose = sum(1 for v in bm.verts if not v.link_faces)
        if open_edges or loose or bm.calc_volume(signed=True) <= 0:
            bad.append(f"{part.obj.name}: {open_edges} open edges, {loose} loose vertices, volume {bm.calc_volume(signed=True):.2e}")
        area = folded_area(bm)
        if area > 1e-8:
            folded.append(f"{part.obj.name}: {area * 1e6:.2f} mm2")
        bm.free()
    expect(not bad, f"every part is a closed solid with outward faces {bad or ''}")
    expect(not folded, f"no part folds back on itself {folded or ''}")


def folded_area(bm):
    """Area of the triangles that lie on another triangle of the same part facing the other way."""
    bm.normal_update()
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm)
    area = 0.0
    for face in bm.faces:
        if face.calc_area() > 1e-10:
            near = (bm.faces[index] for _, _, index, _ in tree.find_nearest_range(face.calc_center_median(), 3e-6))
            area += face.calc_area() * any(other.normal.dot(face.normal) < -0.9 for other in near)
    return area


# ------------------------------------------------------------------ the .glb file


def read_glb(path):
    data = path.read_bytes()
    magic, version, _ = struct.unpack_from("<4sII", data)
    assert magic == b"glTF" and version == 2
    length = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + length]), data[28 + length:]


def accessor(doc, blob, index):
    info = doc["accessors"][index]
    view = doc["bufferViews"][info["bufferView"]]
    width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[info["type"]]
    kind = {5123: np.uint16, 5125: np.uint32, 5126: np.float32}[info["componentType"]]
    start = view.get("byteOffset", 0) + info.get("byteOffset", 0)
    values = np.frombuffer(blob, kind, info["count"] * width, start)
    return values.reshape(-1, width) if width > 1 else values


def pivots():
    """Expected translation of every node, glTF axes."""
    table = {S.ROOT: (0, 0, 0), parts.GLASS: (0, 0, 0), **rifle_model.NODE_PIVOTS, **rifle_model.EMPTY_POSITIONS}
    return {name: np.array((x, z, -y)) for name, (x, y, z) in table.items()}


def check_file(path, textured=True):
    """Structure, materials and mesh of the exported file; clay builds have no textures to check."""
    doc, blob = read_glb(path)
    nodes = {n["name"]: n for n in doc["nodes"]}
    expected = pivots()
    expect(set(nodes) == set(expected), f"node names {sorted(nodes)}")
    parent = {doc["nodes"][c]["name"]: n["name"] for n in doc["nodes"] for c in n.get("children", [])}
    want = {name: S.ROOT if name == S.BODY else S.BODY for name in expected if name != S.ROOT}
    expect(parent == want, "hierarchy: rifle > body > everything else")
    off = max(float(np.abs(np.array(nodes[k].get("translation", (0, 0, 0))) - v).max()) for k, v in expected.items())
    expect(off < 1e-4, f"pivots match the spec (largest error {off * 1000:.4f} mm)")
    still = all(np.allclose(n.get("rotation", (0, 0, 0, 1)), (0, 0, 0, 1), atol=1e-6) and np.allclose(n.get("scale", (1, 1, 1)), 1)
                and "matrix" not in n for n in nodes.values())
    expect(still, "rest rotations are identity and scales are 1")
    expect(all(len(m["primitives"]) == 1 and "material" in m["primitives"][0] for m in doc["meshes"]), "one material per mesh node")
    names = [m["name"] for m in doc["materials"]]
    expect(sorted(names) == ["optic_glass", "rifle"] if textured else len(names) == 2, f"materials {names}")
    used = doc.get("extensionsUsed", [])
    expect(not [e for e in used if re.search("draco|meshopt|quantization|lights|transmission", e)] and not doc.get("extensionsRequired"), f"extensions used: {used}")
    expect(not doc.get("cameras") and not [b for b in doc["buffers"] + doc.get("images", []) if "uri" in b], "no cameras, no external files")
    if textured:
        main = doc["materials"][names.index("rifle")]
        pbr = main["pbrMetallicRoughness"]
        shared = main.get("occlusionTexture", {}).get("index") == pbr["metallicRoughnessTexture"]["index"]
        expect(shared and "normalTexture" in main and "baseColorTexture" in pbr, "base colour, normal and one shared occlusion/roughness/metallic image")
        expect(not main.get("doubleSided") and main.get("alphaMode", "OPAQUE") == "OPAQUE", "rifle material is opaque and single sided")
    expect(doc["materials"][names.index("optic_glass")].get("alphaMode") == "BLEND", "optic_glass is plain alpha blended")
    expect(path.stat().st_size <= MAX_BYTES, f"file size {path.stat().st_size:,} bytes (limit {MAX_BYTES:,})")

    triangles, vertices, bad_normals, flat, unused = {}, 0, 0, 0, 0
    for name, node in nodes.items():
        if "mesh" not in node:
            continue
        primitive = doc["meshes"][node["mesh"]]["primitives"][0]
        position = accessor(doc, blob, primitive["attributes"]["POSITION"]).astype(np.float64)
        normal = accessor(doc, blob, primitive["attributes"]["NORMAL"])
        index = accessor(doc, blob, primitive["indices"]).astype(np.int64).reshape(-1, 3)
        triangles[name], vertices = len(index), vertices + len(position)
        bad_normals += int((np.abs(np.linalg.norm(normal, axis=1) - 1) > 0.01).sum())
        a, b, c = (position[index[:, i]] for i in range(3))
        flat += int((np.linalg.norm(np.cross(b - a, c - a), axis=1) < 1e-13).sum())
        unused += len(position) - len(np.unique(index))
    total = sum(triangles.values())
    expect(TRIANGLES[0] <= total <= TRIANGLES[1], f"{total:,} triangles {triangles}")
    expect(bad_normals == 0 and unused == 0, f"{bad_normals} bad normals, {unused} loose vertices")
    expect(flat == 0, f"{flat} zero-area triangles")
    return {"bytes": path.stat().st_size, "triangles": triangles, "triangles_total": total, "vertices": vertices,
            "images": {i["name"]: doc["bufferViews"][i["bufferView"]]["byteLength"] for i in doc.get("images", [])},
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def check_reimport(path, stats):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    objects = {o.name: o for o in bpy.context.scene.objects}
    count = 0
    for obj in objects.values():
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            count += len(obj.data.loop_triangles)
    expect(set(objects) == set(pivots()) and count == stats["triangles_total"], f"re-import into Blender: {len(objects)} nodes, {count:,} triangles")
    return objects


# ------------------------------------------------------------------ do the parts fit?


def _tree(objects, names, move=Matrix.Identity(4)):
    points, faces = [], []
    for name in names:
        obj = objects[name]
        base = len(points)
        points += [move @ (obj.matrix_world @ v.co) for v in obj.data.vertices]
        faces += [[base + i for i in t.vertices] for t in obj.data.loop_triangles]
    return BVHTree.FromPolygons(points, faces)


def check_clearances(objects):
    """No triangle of a moving part may cut another part, at rest or anywhere along its travel."""
    slide = lambda d: Matrix.Translation(Vector((0, -d, 0)))
    rake = math.radians(S.MAG_RAKE_DEG)
    down = Vector((0, math.sin(rake), -math.cos(rake)))
    pivot = Matrix.Translation(Vector(S.TRIGGER_PIVOT))
    pull = lambda deg: pivot @ Matrix.Rotation(math.radians(-deg), 4, "X") @ pivot.inverted()
    steps = [i / 8 for i in range(9)]
    static = _tree(objects, [S.BODY])
    cases = {
        "magazine in the body, seated to clear of the well": (S.MAGAZINE, static, [Matrix.Translation(down * (S.MAG_INSERT_DEPTH + 0.01) * k) for k in steps]),
        "bolt in the body, over its travel": (S.BOLT, static, [slide(S.BOLT_TRAVEL * k) for k in steps]),
        "bolt over the seated magazine": (S.BOLT, _tree(objects, [S.MAGAZINE]), [slide(S.BOLT_TRAVEL * k) for k in steps]),
        "charging handle in the body, over its travel": (S.CHARGING_HANDLE, static, [slide(S.HANDLE_TRAVEL * k) for k in steps]),
        "charging handle beside the bolt": (S.CHARGING_HANDLE, _tree(objects, [S.BOLT]), [slide(0)]),
        "trigger in guard and body, over its pull": (S.TRIGGER, static, [pull(S.TRIGGER_PULL_DEG * k) for k in steps]),
    }
    sideways = _tree(objects, [S.MAGAZINE], Matrix.Translation(Vector((0.002, 0, 0)))).overlap(static)
    expect(len(sideways) > 0, "clearance test itself: a magazine shifted 2 mm sideways does collide")
    for label, (name, other, moves) in cases.items():
        hits = [len(_tree(objects, [name], move).overlap(other)) for move in moves]
        expect(max(hits) == 0, f"clearance: {label} (intersecting triangle pairs per step {hits})")


# ------------------------------------------------------------------ web checks


def check_web(path, harness, work):
    run = subprocess.run(["node", f"{harness}/validate.js", str(path)], capture_output=True, text=True)
    print(run.stdout.strip())
    expect(run.returncode == 0 and '"errors":0' in run.stdout, "Khronos validator reports 0 errors")
    run = subprocess.run(["node", f"{harness}/shot.js", str(path), str(work / "check_fp"), "w=640&h=360"], capture_output=True, text=True)
    line = next((x for x in run.stdout.splitlines() if x.startswith("{")), "{}")
    info = json.loads(line)
    names = {n.split(":")[0] for n in info.get("nodes", [])}
    expect(run.returncode == 0 and set(pivots()) <= names and set(info["materials"]) == {"rifle", "optic_glass"}, f"Three.js loads it; materials {info.get('materials')}")
    from PIL import Image
    pixels = np.asarray(Image.open(work / "check_fp.png").convert("L"), float)
    expect(pixels[180:, 380:].std() > 15, f"Three.js screenshot shows the rifle (contrast {pixels[180:, 380:].std():.0f})")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("work", type=Path)
    parser.add_argument("--texture-size", type=int, default=2048)
    parser.add_argument("--quality", default="final", choices=("final", "draft", "clay"))
    parser.add_argument("--skip-build", action="store_true", help="check the existing file only")
    parser.add_argument("--skip-web", action="store_true")
    parser.add_argument("--harness", help="directory with shot.js and validate.js, needed unless --skip-web")
    args = parser.parse_args()
    if not args.harness and not args.skip_web:
        parser.error("give --harness, or --skip-web to leave out the Khronos and Three.js checks")
    args.work.mkdir(parents=True, exist_ok=True)
    path = args.work.resolve() / "rifle_static.glb"
    if not args.skip_build:
        start = time.time()
        bpy.ops.wm.read_factory_settings(use_empty=True)
        rifle_model.build(args.work.resolve(), args.texture_size, args.quality)
        rifle_model.export_glb(path)
        print(f"built in {time.time() - start:.0f} s")
    check_solids()
    stats = check_file(path, args.quality != "clay")
    check_clearances(check_reimport(path, stats))
    if not args.skip_web:
        check_web(path, args.harness, args.work.resolve())
    (args.work / "model_stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps({k: stats[k] for k in ("bytes", "triangles_total", "vertices", "images", "sha256")}, indent=2))
    print("PROBLEMS: " + "; ".join(PROBLEMS) if PROBLEMS else "all checks passed")
    sys.exit(1 if PROBLEMS else 0)


if __name__ == "__main__":
    main()

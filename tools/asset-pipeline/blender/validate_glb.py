#!/usr/bin/env python
"""Structural checks on exported .glb files, then a re-import into Blender.

    /opt/venvs/asset-pipeline/bin/python tools/asset-pipeline/blender/validate_glb.py [files or dirs]

Reads the GLB container directly (no Blender) for the structural part.  Exits
with status 1 if any check fails.
"""

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
DEFAULT_DIR = HERE.parents[2] / "demos" / "01-solar-system" / "assets" / "models"

TOTAL_BYTES = 2.5 * 1024 * 1024
MAX_TRIANGLES = {"asteroid": 4000, "space_probe": 12000, "small_ship": 8000}
COMPONENT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read_glb(path):
    data = path.read_bytes()
    magic, version, length = struct.unpack_from("<4sII", data)
    if magic != b"glTF" or version != 2 or length != len(data):
        raise ValueError(f"bad GLB header: {magic} v{version}, length {length} vs {len(data)}")
    size, kind = struct.unpack_from("<I4s", data, 12)
    if kind != b"JSON":
        raise ValueError("first chunk is not JSON")
    doc = json.loads(data[20:20 + size])
    return doc, data[20 + size + 8:]


def accessor(doc, blob, index):
    info = doc["accessors"][index]
    view = doc["bufferViews"][info["bufferView"]]
    if "byteStride" in view:
        raise ValueError("interleaved buffers are not expected from Blender")
    dtype, width = COMPONENT[info["componentType"]], WIDTH[info["type"]]
    start = view.get("byteOffset", 0) + info.get("byteOffset", 0)
    flat = np.frombuffer(blob, dtype, info["count"] * width, start)
    return flat.reshape(-1, width) if width > 1 else flat


def check_pieces(points, triangles):
    """(pieces, open pieces, inward-facing pieces) after welding split vertices."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    _, weld = np.unique(np.round(points, 5), axis=0, return_inverse=True)
    weld = weld.ravel()
    tri = weld[triangles]
    count = weld.max() + 1
    edges = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    graph = coo_matrix((np.ones(len(edges)), edges.T), shape=(count, count))
    pieces, label = connected_components(graph, directed=False)
    owner = label[tri[:, 0]]
    a, b, c = (points[triangles[:, i]].astype(np.float64) for i in range(3))
    centre = np.stack([np.bincount(label[weld], points[:, i], pieces) for i in range(3)], 1)
    centre /= np.bincount(label[weld], minlength=pieces)[:, None]
    a, b, c = a - centre[owner], b - centre[owner], c - centre[owner]
    volume = np.bincount(owner, np.einsum("ij,ij->i", a, np.cross(b, c)), pieces)
    # closed and consistently wound: every directed edge is matched by its reverse
    forward = np.unique(edges[:, 0].astype(np.int64) * count + edges[:, 1], return_counts=True)
    backward = dict(zip(*np.unique(edges[:, 1].astype(np.int64) * count + edges[:, 0], return_counts=True)))
    unmatched = {int(label[key // count]) for key, n in zip(*forward) if backward.get(key) != n}
    return pieces, len(unmatched), int((volume <= 0).sum())


def validate(path):
    problems = []
    doc, blob = read_glb(path)

    def expect(condition, message):
        if not condition:
            problems.append(message)

    expect(doc["asset"]["version"] == "2.0", f"glTF version {doc['asset']['version']}")
    uris = [x["uri"] for key in ("buffers", "images") for x in doc.get(key, []) if "uri" in x]
    expect(not uris, f"external URIs {uris}")
    expect(not doc.get("cameras"), "contains cameras")
    expect(not doc.get("extensionsRequired"), f"requires {doc.get('extensionsRequired')}")
    expect("KHR_lights_punctual" not in doc.get("extensionsUsed", []), "contains lights")
    nodes = doc["nodes"]
    expect(all("mesh" in n for n in nodes), "contains empty nodes")
    expect(not any(k in n for n in nodes for k in ("matrix", "translation", "rotation", "scale")),
           "node transform not applied")

    vertices = triangles = 0
    points, faces, bad_normals = [], [], 0
    low, high = np.full(3, np.inf), np.full(3, -np.inf)
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            attributes = prim["attributes"]
            expect("NORMAL" in attributes, "primitive without normals")
            expect("material" in prim, "primitive without material")
            info = doc["accessors"][attributes["POSITION"]]
            low, high = np.minimum(low, info["min"]), np.maximum(high, info["max"])
            position = accessor(doc, blob, attributes["POSITION"])
            index = accessor(doc, blob, prim["indices"]).astype(np.int64).reshape(-1, 3)
            normal = accessor(doc, blob, attributes["NORMAL"])
            bad_normals += int((np.abs(np.linalg.norm(normal, axis=1) - 1) > 0.01).sum())
            points.append(position)
            faces.append(index + vertices)
            vertices += len(position)
            triangles += len(index)
    points, faces = np.concatenate(points), np.concatenate(faces)
    expect(bad_normals == 0, f"{bad_normals} non-unit normals")
    pieces, open_pieces, inward = check_pieces(points, faces)
    expect(open_pieces == 0, f"{open_pieces} open or inconsistently wound pieces")
    expect(inward == 0, f"{inward} inside-out pieces")
    for prefix, budget in MAX_TRIANGLES.items():
        if path.stem.startswith(prefix):
            expect(triangles <= budget, f"{triangles} triangles exceeds {budget}")
    if path.stem.startswith("asteroid"):
        mean = np.linalg.norm(points, axis=1).mean()
        expect(0.9 < mean < 1.1, f"mean radius {mean:.3f} m")
        print_extra = f", mean vertex radius {mean:.3f} m"
    else:
        print_extra = ""

    names = [m["name"] for m in doc["materials"]]
    images = [f"{i.get('name')} {i['mimeType'].split('/')[1]} "
              f"{doc['bufferViews'][i['bufferView']]['byteLength'] / 1024:.0f} KB"
              for i in doc.get("images", [])]
    print(f"\n{path.name}: {path.stat().st_size / 1024:.1f} KB, "
          f"sha256 {hashlib.sha256(path.read_bytes()).hexdigest()[:16]}")
    print(f"  {doc['asset']['generator']}, glTF {doc['asset']['version']}, extensions {doc.get('extensionsUsed', [])}")
    print(f"  {len(nodes)} node(s), {triangles} triangles, {vertices} vertices, {pieces} closed pieces{print_extra}")
    print(f"  materials ({len(names)}): {', '.join(names)}")
    if images:
        print(f"  images: {'; '.join(images)}")
    print(f"  bbox min {np.round(low, 3).tolist()} max {np.round(high, 3).tolist()} "
          f"size {np.round(high - low, 3).tolist()} m")

    problems += reimport(path, triangles, vertices, names, low, high)
    print("  OK" if not problems else "  FAIL: " + "; ".join(problems))
    return not problems


def reimport(path, triangles, vertices, names, low, high):
    import bpy
    from bl_common import reset_scene, triangle_count

    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(path), merge_vertices=False)
    kinds = [o.type for o in bpy.data.objects]
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    got_tris = sum(triangle_count(o) for o in meshes)
    got_verts = sum(len(o.data.vertices) for o in meshes)
    got_names = {m.name for o in meshes for m in o.data.materials}
    # back to glTF axes: (x, y, z) -> (x, z, -y)
    co = np.array([(v.co.x, v.co.z, -v.co.y) for o in meshes for v in o.data.vertices])
    print(f"  re-import: {kinds}, {got_tris} triangles, {got_verts} vertices, "
          f"{len(got_names)} materials, {len(bpy.data.images)} images")
    problems = []
    if set(kinds) != {"MESH"}:
        problems.append(f"re-import created {kinds}")
    if (got_tris, got_verts, got_names) != (triangles, vertices, set(names)):
        problems.append("re-import counts differ")
    if not (np.allclose(co.min(0), low, atol=1e-4) and np.allclose(co.max(0), high, atol=1e-4)):
        problems.append("re-import bounding box differs")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="*", type=Path, default=[DEFAULT_DIR])
    args = parser.parse_args()
    files = []
    for path in args.paths:
        files += sorted(path.glob("*.glb")) if path.is_dir() else [path]
    results = [validate(path.resolve()) for path in files]
    total = sum(f.stat().st_size for f in files)
    print(f"\n{sum(results)}/{len(results)} files OK, total {total / 1024 / 1024:.2f} MB "
          f"(budget {TOTAL_BYTES / 1024 / 1024:.1f} MB)")
    sys.exit(0 if files and all(results) and total <= TOTAL_BYTES else 1)


if __name__ == "__main__":
    main()

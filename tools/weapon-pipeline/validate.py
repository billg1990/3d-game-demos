#!/usr/bin/env python
"""Checks on an exported rifle.glb and its rifle.meta.json; exits with status 1 on any problem.

    /opt/venvs/asset-pipeline/bin/python tools/weapon-pipeline/validate.py <rifle.glb> <rifle.meta.json> [--detailed]

Three independent readers: this file parses the GLB container itself, the Khronos validator (viewer/khronos.js)
checks it against the glTF specification, and Blender imports it again.
"""
import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:             # build.py may have put another copy of the model code in front of it
    sys.path.insert(0, str(HERE))
import rifle_spec as S  # noqa: E402

MAX_BYTES = 5 * 1024 * 1024
MAX_FOLDER_BYTES = 6 * 1024 * 1024      # everything the game downloads for the weapon
TRIANGLES = (15_000, 40_000)            # of the detailed model
COMPONENT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
REST = {
    S.ROOT: (0, 0, 0), S.BODY: (0, 0, 0), S.MAGAZINE: S.MAG_ORIGIN, S.BOLT: S.BOLT_ORIGIN,
    S.CHARGING_HANDLE: S.HANDLE_ORIGIN, S.TRIGGER: S.TRIGGER_PIVOT, S.SELECTOR: S.SELECTOR_ORIGIN,
    S.MUZZLE: S.MUZZLE_POS, S.EJECT: S.EJECT_POS, S.AIM: S.AIM_POS,
}                                       # rest translations in Blender axes


def read_glb(path):
    """(JSON document, binary chunk) of a .glb file."""
    data = Path(path).read_bytes()
    magic, version, length = struct.unpack_from("<4sII", data)
    if magic != b"glTF" or version != 2 or length != len(data):
        raise ValueError(f"bad GLB header: {magic} v{version}, length {length} vs {len(data)}")
    size, kind = struct.unpack_from("<I4s", data, 12)
    if kind != b"JSON":
        raise ValueError("first chunk is not JSON")
    return json.loads(data[20:20 + size]), data[20 + size + 8:]


def accessor(doc, blob, index):
    info = doc["accessors"][index]
    view = doc["bufferViews"][info["bufferView"]]
    dtype, width = COMPONENT[info["componentType"]], WIDTH[info["type"]]
    start = view.get("byteOffset", 0) + info.get("byteOffset", 0)
    flat = np.frombuffer(blob, dtype, info["count"] * width, start)
    return flat.reshape(-1, width) if width > 1 else flat


def clip_durations(doc):
    """{clip name: seconds}, from the last key of each animation."""
    return {a["name"]: round(max(doc["accessors"][s["input"]]["max"][0] for s in a["samplers"]), 4)
            for a in doc.get("animations", [])}


def triangle_count(doc):
    return sum(doc["accessors"][p["indices"]]["count"] // 3 for m in doc["meshes"] for p in m["primitives"])


def check_container(doc, expect):
    """Rules for every .glb of the kit: self-contained, nothing the loaders of the game would need a decoder for."""
    expect(doc["asset"]["version"] == "2.0", f"glTF version {doc['asset']['version']}")
    uris = [x["uri"][:40] for key in ("buffers", "images") for x in doc.get(key, []) if "uri" in x]
    expect(not uris, f"external or data URIs {uris}")
    expect(not doc.get("cameras"), "contains cameras")
    expect(not doc.get("extensionsRequired"), f"requires extensions {doc.get('extensionsRequired')}")
    banned = [e for e in doc.get("extensionsUsed", [])
              if any(word in e.lower() for word in ("draco", "meshopt", "quantization", "lights"))]
    expect(not banned, f"uses {banned}")


def check_structure(path, doc, detailed, expect):
    check_container(doc, expect)
    expect(path.stat().st_size <= MAX_BYTES, f"{path.stat().st_size} bytes exceeds {MAX_BYTES}")
    triangles = triangle_count(doc)
    expect(not detailed or TRIANGLES[0] <= triangles <= TRIANGLES[1], f"{triangles} triangles outside {TRIANGLES}")


def check_nodes(doc, expect):
    nodes = doc["nodes"]
    names = [n.get("name", "") for n in nodes]
    index = {name: i for i, name in enumerate(names)}
    parent = {child: i for i, n in enumerate(nodes) for child in n.get("children", [])}
    expect(len(index) == len(names), "node names are not unique")
    expect(doc["scenes"][doc.get("scene", 0)]["nodes"] == [index.get(S.ROOT)], f"the scene root is not only '{S.ROOT}'")
    for name in names:
        expect(name.replace("_", "").isalnum(), f"node name '{name}' would break Three.js track binding")
    for name, (x, y, z) in REST.items():
        if name not in index:
            expect(False, f"node '{name}' is missing")
            continue
        i, node = index[name], nodes[index[name]]
        up = None if name == S.ROOT else S.ROOT if name == S.BODY else S.BODY
        found = names[parent[i]] if i in parent else None
        expect(found == up, f"'{name}' is a child of '{found}', not of '{up}'")
        expect(np.allclose(node.get("translation", (0, 0, 0)), (x, z, -y), atol=1e-4),
               f"'{name}' rests at {node.get('translation')}, the spec says {(x, z, -y)}")
        expect(np.allclose(node.get("rotation", (0, 0, 0, 1)), (0, 0, 0, 1), atol=1e-6), f"'{name}' has a rest rotation")
        expect(np.allclose(node.get("scale", (1, 1, 1)), 1, atol=1e-6) and "matrix" not in node, f"'{name}' is scaled")
        expect(("mesh" in node) == (name in S.ANIMATED_NODES), f"'{name}': unexpected mesh / missing mesh")
    for mesh in doc["meshes"]:
        expect(len(mesh["primitives"]) == 1, f"mesh '{mesh['name']}' has {len(mesh['primitives'])} materials (contract: one)")
        expect(all("material" in p for p in mesh["primitives"]), f"mesh '{mesh['name']}' has no material")


def check_animations(doc, blob, meta, expect):
    names = [n.get("name", "") for n in doc["nodes"]]
    durations = clip_durations(doc)
    required = {S.CLIP_IDLE, S.CLIP_FIRE, S.CLIP_RELOAD}
    expect(required <= set(durations) <= required | set(S.CLIP_OPTIONAL), f"clips are {sorted(durations)}")
    expect(set(durations) == set(meta["clips"]), "meta.json lists other clips than the .glb")
    for name, clip in meta["clips"].items():
        expect(abs(clip["duration"] - durations.get(name, -1)) < 1e-3, f"{name}: duration differs from meta.json")
        expect(all(0 <= t <= clip["duration"] for t in clip.get("events", {}).values()), f"{name}: event outside the clip")
    for animation in doc.get("animations", []):
        name = animation["name"]
        for channel in animation["channels"]:
            node, path = names[channel["target"]["node"]], channel["target"]["path"]
            expect(node in S.ANIMATED_NODES, f"{name}: animates '{node}'")
            expect(path in ("translation", "rotation"), f"{name}: animates {node}.{path}")
            sampler = animation["samplers"][channel["sampler"]]
            times, values = (accessor(doc, blob, sampler[k]) for k in ("input", "output"))
            expect(times[0] == 0 and abs(times[-1] - durations[name]) < 1e-4, f"{name}: {node}.{path} does not span the clip")
            expect(np.isfinite(values).all(), f"{name}: {node}.{path} has non-finite keys")


def check_khronos(path, expect):
    run = subprocess.run(["node", str(HERE / "viewer" / "khronos.js"), str(path)], capture_output=True, text=True)
    print("  Khronos validator:", run.stdout.strip() or run.stderr.strip()[-400:])
    expect(run.returncode == 0, "Khronos validator reports errors (or could not run)")


def check_reimport(path, doc, expect):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    objects = set(bpy.data.objects.keys())
    triangles = 0
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
    tracks = {t.name for o in bpy.data.objects if o.animation_data for t in o.animation_data.nla_tracks}
    print(f"  re-import into Blender: {len(objects)} objects, {triangles} triangles, clips {sorted(tracks)}")
    expect(objects == {n["name"] for n in doc["nodes"]}, f"re-import: other node names: {sorted(objects)}")
    expect(triangles == triangle_count(doc), "re-import: other triangle count")
    expect(tracks == set(clip_durations(doc)), "re-import: other clips")


def check(glb, meta_path, detailed=False):
    """Run every check, print a summary, return the list of problems."""
    problems = []

    def expect(condition, message):
        if not condition:
            problems.append(message)

    glb = Path(glb)
    doc, blob = read_glb(glb)
    meta = json.loads(Path(meta_path).read_text())
    print(f"{glb.name}: {glb.stat().st_size / 1024:.1f} KB, {triangle_count(doc)} triangles, "
          f"{len(doc['nodes'])} nodes, {len(doc.get('materials', []))} materials, {len(doc.get('images', []))} images")
    print("  clips:", ", ".join(f"{n} {d} s" for n, d in clip_durations(doc).items()))
    check_structure(glb, doc, detailed, expect)
    check_nodes(doc, expect)
    check_animations(doc, blob, meta, expect)
    check_khronos(glb, expect)
    check_reimport(glb, doc, expect)
    return problems


def check_extras(folder, entries):
    """The separate files named in meta["extras"]: present, readable, and valid if they are models. Returns problems."""
    problems = []
    for key, entry in entries.items():
        if entry is None:
            continue
        path = Path(folder) / entry["file"]

        def expect(condition, message):
            if not condition:
                problems.append(f"extras.{key} ({path.name}): {message}")

        expect(path.is_file(), "the file is missing")
        if not path.is_file():
            continue
        size = f"{path.stat().st_size / 1024:.1f} KB"
        if path.suffix == ".glb":
            doc, _ = read_glb(path)
            print(f"{path.name}: {size}, {triangle_count(doc)} triangles")
            check_container(doc, expect)
            check_khronos(path, expect)
            if "node" in entry:
                expect(entry["node"] in [n.get("name") for n in doc["nodes"]], f"has no node '{entry['node']}'")
        else:
            print(f"{path.name}: {size}")
            expect(path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", "is not a PNG file")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("glb", type=Path)
    parser.add_argument("meta", type=Path)
    parser.add_argument("--detailed", action="store_true", help="also enforce the triangle budget of the final model")
    args = parser.parse_args()
    problems = check(args.glb, args.meta, args.detailed)
    print("OK" if not problems else "FAILED:\n  - " + "\n  - ".join(problems))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()

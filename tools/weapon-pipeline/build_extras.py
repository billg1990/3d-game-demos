#!/usr/bin/env python
"""Build and check the extras (casing.glb, magazine.glb, muzzle_flash.png) without the rest of the pipeline.

    /opt/venvs/asset-pipeline/bin/python tools/weapon-pipeline/build_extras.py [--work DIR] [--once]

Builds the rifle scene (minutes the first time, half a minute with the bake cache in <work>/model), writes the
extras and extras.json (the "extras" entry of rifle.meta.json) into the work directory, checks them, and builds
them a second time to compare the bytes.  Exits with status 1 if a check fails.  Nothing goes into the demo:
that is the job of build.py --ship.  WEAPON_MODEL_PATH and WEAPON_NODE_MODULES work as in build.py.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if os.environ.get("WEAPON_MODEL_PATH"):
    sys.path.insert(0, os.environ["WEAPON_MODEL_PATH"])
import extras                               # noqa: E402
import rifle_model                          # noqa: E402
import rifle_spec as S                      # noqa: E402
from validate import accessor, read_glb     # noqa: E402

MAX_BYTES = {"casing.glb": 60_000, "magazine.glb": 400_000, "muzzle_flash.png": 300_000}
CASING_TRIANGLES = (150, 300)


def make(work, out, texture_size):
    """One complete run. Returns (extras entry, bounding box of the rifle's magazine in glTF axes)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.threads_mode, scene.render.threads = "FIXED", 2
    nodes = rifle_model.build(work / "model", texture_size=texture_size)
    x, y, z = np.array([tuple(v.co) for v in nodes[S.MAGAZINE].data.vertices]).T
    points = np.column_stack([x, z, -y])
    return extras.build(nodes, work, out), np.array([points.min(axis=0), points.max(axis=0)])


def bounds(doc, blob):
    """Bounding box over all mesh nodes; they must sit at the origin, untransformed."""
    points = []
    for node in doc["nodes"]:
        if any(key in node for key in ("translation", "rotation", "scale", "matrix")):
            raise ValueError(f"node {node['name']} has a transform")
        for primitive in doc["meshes"][node["mesh"]]["primitives"]:
            points.append(accessor(doc, blob, primitive["attributes"]["POSITION"]))
    points = np.concatenate(points)
    return np.array([points.min(axis=0), points.max(axis=0)])


def check(out, meta, magazine_box):
    """Returns the list of problems."""
    problems = []

    def expect(ok, text):
        print(f"  {'ok  ' if ok else 'FAIL'} {text}")
        if not ok:
            problems.append(text)

    for name, limit in MAX_BYTES.items():
        size = (out / name).stat().st_size
        expect(size <= limit, f"{name}: {size:,} bytes (limit {limit:,})")

    for key in ("casing", "spareMagazine"):
        entry = meta[key]
        path = out / entry["file"]
        doc, blob = read_glb(path)
        khronos = subprocess.run(["node", str(HERE / "viewer" / "khronos.js"), str(path)], capture_output=True, text=True)
        expect(khronos.returncode == 0, f"{path.name}: Khronos validator: {(khronos.stdout or khronos.stderr).splitlines()[0]}")
        used = doc.get("extensionsUsed", [])
        expect(not used, f"{path.name}: no extensions {used or ''}")
        extra = [k for k in ("cameras", "animations", "skins") if doc.get(k)]
        expect(not extra, f"{path.name}: no cameras, animations or skins {extra or ''}")
        outside = [item["uri"] for item in doc.get("images", []) + doc["buffers"] if "uri" in item]
        expect(not outside, f"{path.name}: everything embedded {outside or ''}")
        names = [node["name"] for node in doc["nodes"]]
        expect(names[doc["scenes"][0]["nodes"][0]] == entry["node"], f"{path.name}: root node is {entry['node']} (all: {names})")
        expect(len(doc["materials"]) == 1, f"{path.name}: one material")
        triangles = sum(doc["accessors"][p["indices"]]["count"] // 3 for m in doc["meshes"] for p in m["primitives"])
        expect(triangles == entry["triangles"], f"{path.name}: {triangles} triangles, as in the metadata")
        box = bounds(doc, blob)
        extent = np.round((box[1] - box[0]) * 1000, 3)
        if key == "casing":
            expect(len(doc["meshes"]) == 1 and len(doc["meshes"][0]["primitives"]) == 1, "casing.glb: one mesh, one primitive")
            expect(CASING_TRIANGLES[0] <= triangles <= CASING_TRIANGLES[1], f"casing.glb: triangle count within {CASING_TRIANGLES}")
            wanted = np.array([entry["diameterM"], entry["lengthM"], entry["diameterM"]]) * 1000
            expect(np.abs(extent - wanted).max() < 0.1, f"casing.glb: {extent} mm, long axis +Y")
            expect(np.abs(box.sum(axis=0) / 2).max() < 1e-4, "casing.glb: centred on the origin")
            points = accessor(doc, blob, doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"])
            ends = [np.hypot(*points[np.abs(points[:, 1] - y) < 1e-5][:, [0, 2]].T).max() for y in box[:, 1]]
            expect(ends[1] < ends[0], f"casing.glb: the narrow end (mouth) is at +Y (radius {ends[1] * 1000:.2f} against {ends[0] * 1000:.2f} mm)")
        else:
            expect(np.abs(box - magazine_box).max() < 1e-6, f"magazine.glb: same bounding box as the rifle's magazine, {extent} mm")

    flash = meta["muzzleFlash"]
    image = Image.open(out / flash["file"])
    cell, pixels = flash["cellPixels"], np.asarray(image).astype(int)
    expect(image.mode == "RGBA" and image.size == (flash["columns"] * cell, flash["rows"] * cell), f"muzzle_flash.png: {image.size}, {image.mode}")
    cells = pixels.reshape(flash["rows"], cell, flash["columns"], cell, 4).swapaxes(1, 2)
    border = max(cells[:, :, [0, -1]].max(), cells[:, :, :, [0, -1]].max())
    expect(border == 0, f"muzzle_flash.png: cell borders are empty (highest value {border})")
    expect(cells.max(axis=(2, 3)).min() >= 250, "muzzle_flash.png: every cell reaches white")
    different = min(np.abs(cells[i, c] - cells[j, c]).mean() for c in range(flash["columns"]) for i in range(flash["rows"]) for j in range(i))
    expect(different > 1, f"muzzle_flash.png: variants differ (least mean difference {different:.1f} of 255)")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", type=Path, default=Path(tempfile.gettempdir()) / "weapon-extras", help="output directory")
    parser.add_argument("--texture-size", type=int, default=2048, help="atlas size of the rifle")
    parser.add_argument("--once", action="store_true", help="skip the second build that proves the result is repeatable")
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)

    started = time.time()
    meta, magazine_box = make(work, work, args.texture_size)
    (work / "extras.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"built in {time.time() - started:.0f} s")
    problems = check(work, meta, magazine_box)
    if not args.once:
        with tempfile.TemporaryDirectory(dir=work) as again:
            second, _ = make(work, Path(again), args.texture_size)
            same = second == meta and all((work / name).read_bytes() == (Path(again) / name).read_bytes() for name in extras.FILES)
        print(f"  {'ok  ' if same else 'FAIL'} second build is byte-identical")
        if not same:
            problems.append("second build differs")
    print(json.dumps(meta, indent=2))
    print(f"{'FAILED' if problems else 'OK'} in {time.time() - started:.0f} s")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()

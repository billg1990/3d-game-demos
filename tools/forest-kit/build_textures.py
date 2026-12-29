#!/usr/bin/env python3
"""Build the forest kit's ground textures, water ripples and sky from code. Deterministic, no inputs.

  PY=/opt/venvs/asset-pipeline/bin/python
  $PY tools/forest-kit/build_textures.py                         # everything into shared/forest-kit/textures
  $PY tools/forest-kit/build_textures.py --only dirt --out /tmp/x --scale 0.5
  $PY tools/forest-kit/build_textures.py --previews              # plus the numpy previews (tile sheets, sky views)
  $PY tools/forest-kit/build_textures.py --eye-previews          # plus the Cycles eye-height renders (needs bpy)
"""
from __future__ import annotations

import argparse
import importlib
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from texgen import maps, preview  # noqa: E402

KIT = HERE.parents[1] / "shared" / "forest-kit" / "textures"
LAYERS = ("grass", "dirt", "rock", "sand")
NAMES = LAYERS + ("water", "sky")
ROUGHNESS = {"grass": 0.95, "dirt": 0.9, "rock": 0.8, "sand": 0.85}
Q_ALBEDO = {"grass": 84, "dirt": 86, "rock": 88, "sand": 88}
Q_NORMAL = {"grass": 84, "dirt": 84, "rock": 86, "sand": 86}
Q_WATER, Q_SKY = 92, 93
SECOND_SCALE = 0.23


def write(path, a8, quality, subsampling, entry, meta, numbers):
    data = maps.jpeg_bytes(a8, quality, subsampling)
    path.write_bytes(data)
    back = maps.load(data)  # judge what ships, not what went in
    info = {"size": [a8.shape[1], a8.shape[0]], "bytes": len(data), "jpeg_quality": quality,
            "jpeg_subsampling": "4:4:4" if subsampling == 0 else "4:2:0", **entry, "mean_color": maps.mean_hex(back)}
    meta[path.name] = info
    num = {"KB": round(len(data) / 1000, 1), "mean": info["mean_color"], "seam_lr_tb": maps.seam(back),
           "seam_before_jpeg": maps.seam(a8)}
    if "normal" in path.name:
        num.update(maps.normal_stats(back))
        n0, n1 = maps.decode_normal(a8), maps.decode_normal(back)
        cos = (n0 * n1).sum(-1) / np.linalg.norm(n0, axis=-1) / np.linalg.norm(n1, axis=-1)
        num["jpeg_angle_error_mean_deg"] = round(float(np.degrees(np.arccos(np.clip(cos, -1, 1))).mean()), 2)
    elif "albedo" in path.name:
        num["flatness_sigma64"] = round(maps.flatness(back), 2)
        num["range_before_jpeg"] = [int(a8.min()), int(a8.max())]
    numbers[path.name] = num
    print(path.name, json.dumps(num))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", help="comma separated: " + ", ".join(NAMES))
    p.add_argument("--scale", type=float, default=1.0, help="smaller maps for quick looks; use with --out")
    p.add_argument("--out", type=Path, default=KIT)
    p.add_argument("--previews", action="store_true")
    p.add_argument("--eye-previews", action="store_true")
    p.add_argument("--previews-dir", type=Path, default=HERE / "previews")
    a = p.parse_args()
    only = a.only.split(",") if a.only else list(NAMES)
    if bad := set(only) - set(NAMES):
        p.error(f"unknown: {sorted(bad)}")
    if a.scale != 1 and a.out == KIT:
        p.error("--scale would overwrite the shipped maps with small ones: give --out")
    a.out.mkdir(parents=True, exist_ok=True)
    size = lambda n: int(round(n * a.scale / 16)) * 16
    meta_file = a.out / "textures.json"
    meta = json.loads(meta_file.read_text())["files"] if meta_file.exists() else {}
    numbers: dict = {}

    for name in only:
        t = time.time()
        if name in LAYERS:
            mod = importlib.import_module(f"texgen.{name}")
            alb, nrm, info = mod.generate(size(1024))
            common = {"tile_m": mod.TILE, "roughness": ROUGHNESS[name], "second_scale_hint": SECOND_SCALE}
            write(a.out / f"ground_{name}_albedo.jpg", maps.to8(alb), Q_ALBEDO[name], 2,
                  {"kind": "albedo", "color_space": "srgb", **common}, meta, numbers)
            lo, hi = np.percentile(info["h"], (0.5, 99.5))
            write(a.out / f"ground_{name}_normal.jpg", maps.encode_normal(nrm), Q_NORMAL[name], 0,
                  {"kind": "normal", "color_space": "linear", "convention": "opengl", **common,
                   "relief_range_m": round(float(hi - lo), 4)}, meta, numbers)
        elif name == "water":
            from texgen import water
            nrm, info = water.generate(size(512))
            write(a.out / "water_normal.jpg", maps.encode_normal(nrm), Q_WATER, 0,
                  {"kind": "normal", "color_space": "linear", "convention": "opengl", "tile_m": water.TILE,
                   "relief_range_m": info["relief_m"]}, meta, numbers)
        else:
            from texgen import sky
            img = sky.generate(size(2048))
            write(a.out / "sky_equirect.jpg", maps.to8(img), Q_SKY, 2,
                  {"kind": "sky", "color_space": "srgb", "projection": "equirect, centre = north (-Z), +X at 3/4 width",
                   "sun_direction_used": [round(float(v), 4) for v in sky.SUN], "sun_disc": False}, meta, numbers)
        print(f"  {name}: {time.time() - t:.0f} s")

    order = [f"ground_{n}_{k}.jpg" for n in LAYERS for k in ("albedo", "normal")] + ["water_normal.jpg", "sky_equirect.jpg"]
    files = {k: meta[k] for k in order if k in meta}
    meta_file.write_text(json.dumps({
        "version": 1, "generator": "tools/forest-kit/build_textures.py", "license": "made by this repository's scripts",
        "notes": {
            "second_scale_hint": "sample the same map again at uv * hint and mix it in with the distance "
                                 "(0 at 5 m, 65 % from 22 m) to hide the repeat",
            "roughness": "one value per layer, metallic is 0", "normal": "+X = image right, +Y = image up; renormalize after sampling",
        }, "files": files}, indent=2) + "\n")
    print("total %.1f KB in %d files" % (sum(f.stat().st_size for f in a.out.iterdir() if f.suffix in (".jpg", ".json")) / 1000,
                                         len(files) + 1))

    if a.previews:
        a.previews_dir.mkdir(parents=True, exist_ok=True)
        for name in only:
            preview.sheet(name, a.out, a.previews_dir)
    if a.eye_previews:
        jobs = [(f"tex_{n}_eye.jpg", ["--layers", n]) for n in LAYERS if n in only]
        jobs += [(f"tex_{n}_eye_second.jpg", ["--layers", n, "--second", str(SECOND_SCALE)]) for n in LAYERS if n in only]
        jobs += [("tex_ground_blend_eye.jpg", ["--layers", ",".join(LAYERS), "--blend", "--second", str(SECOND_SCALE)])]
        for out, extra in jobs:
            subprocess.run([sys.executable, "-m", "texgen.preview_eye", "--tex", str(a.out), "--out",
                            str(a.previews_dir / out), *extra], cwd=HERE, check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()

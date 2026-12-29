#!/usr/bin/env python3
"""Build rocks.glb and props.glb of the forest kit (needs bpy, numpy, scipy, Pillow).

  python build_props.py                     both files into shared/forest-kit/models, then validate
  python build_props.py --only rocks        one file
  python build_props.py --out DIR           somewhere else
  python build_props.py --previews          also render tools/forest-kit/previews/prop_*.jpg (slow)
"""
import argparse
import hashlib
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from propgen import meshkit, rock_texture, rocks, validate  # noqa: E402

JPEG = {"albedo": dict(quality=90, colorspace="sRGB", subsampling=1),
        "normal": dict(quality=80, colorspace="Non-Color", subsampling=0)}


def material(name, textures, roughness, folder):
    images = [meshkit.jpeg_image(rgb, f"{name}_{kind}", folder, **JPEG[kind])
              for kind, rgb in zip(("albedo", "normal"), textures)]
    return meshkit.make_material(name, *images, roughness)


def build_rocks(path, folder):
    meshkit.reset_scene()
    textures = rock_texture.build()
    mat = material("rock", textures, 0.88, folder)
    calm = rock_texture.calm_spot(textures[1] * 2 - 1)
    objects = []
    for name in rocks.SPECS:
        obj, info = rocks.build(name, mat, calm)
        print(f"{name}: {info}")
        objects.append(obj)
    meshkit.export(objects, path)


def build_props(path, folder):
    from propgen import props, wood_texture
    meshkit.reset_scene()
    mat = material("wood_props", wood_texture.build(), 0.87, folder)
    meshkit.export([make(mat) for make in (props.log_a, props.stump_a, props.bridge_a)], path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", choices=("rocks", "props"))
    parser.add_argument("--out", type=Path, default=HERE.parents[1] / "shared/forest-kit/models")
    parser.add_argument("--previews", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    problems = []
    for kind, build in (("rocks", build_rocks), ("props", build_props)):
        if args.only in (None, kind):
            path = args.out / f"{kind}.glb"
            with tempfile.TemporaryDirectory() as folder:
                build(path, folder)
            problems += validate.check(path, HERE / "catalogue.json")
            print(f"sha256 {hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
    if args.previews:
        from propgen import previews
        previews.render_all(args.out, HERE / "previews")
    for problem in problems:
        print("PROBLEM", problem)
    print("validation:", "FAILED" if problems else "ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

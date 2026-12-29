#!/usr/bin/env python3
"""Build the forest-kit trees (tree_oak.glb, tree_birch.glb, tree_pine.glb).

    /opt/venvs/asset-pipeline/bin/python tools/forest-kit/build_trees.py [--only oak] [--out DIR] [--previews]

Deterministic: fixed seeds, byte-identical output on every run. Building needs numpy, scipy and
Pillow only; --previews additionally needs bpy (Cycles) and takes several minutes.
"""

import argparse
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from treegen import glb, species, textures  # noqa: E402
from treegen.validate import validate  # noqa: E402

DEFAULT_OUT = HERE.parents[1] / "shared/forest-kit/models"


def build(name, out, cache=None):
    start = time.time()
    nodes = []
    for tree, builder in species.FILES[name]:
        for lod, parts in builder().items():
            nodes.append((f"{tree}_lod{lod}", {m: b.arrays() for m, b in parts.items()}))
    images = cache or textures.build(name)
    path = Path(out) / f"tree_{name}.glb"
    path.parent.mkdir(parents=True, exist_ok=True)
    size = glb.write_glb(path, nodes, species.materials(name), images)
    print(f"{path}  {size / 1024:.0f} KB  {time.time() - start:.1f} s")
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=list(species.FILES))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--previews", action="store_true", help="render tools/forest-kit/previews/tree_* with Cycles")
    args = ap.parse_args()
    for name in [args.only] if args.only else species.FILES:
        validate(build(name, args.out))
    if args.previews:
        from treegen import previews
        previews.render_all(Path(args.out), HERE / "previews", only=args.only)


if __name__ == "__main__":
    main()

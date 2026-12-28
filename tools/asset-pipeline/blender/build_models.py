#!/usr/bin/env python
"""Build every Blender-made model of the solar-system demo as .glb.

    /opt/venvs/asset-pipeline/bin/python tools/asset-pipeline/blender/build_models.py \
        [--only asteroid_01,space_probe] [--out some/dir]

Works from any directory. Fixed seeds: rebuilding gives byte-identical files.
"""

import argparse
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
DEFAULT_OUT = HERE.parents[2] / "demos" / "01-solar-system" / "assets" / "models"

import asteroids  # noqa: E402
import small_ship  # noqa: E402
import space_probe  # noqa: E402
from bl_common import export_glb, reset_scene, triangle_count  # noqa: E402

BUILDERS = {
    "asteroid_01": asteroids.build,
    "asteroid_02": asteroids.build,
    "asteroid_03": asteroids.build,
    "space_probe": space_probe.build,
    "small_ship": small_ship.build,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", help="comma-separated model names")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    names = args.only.split(",") if args.only else list(BUILDERS)
    unknown = set(names) - set(BUILDERS)
    if unknown:
        parser.error(f"unknown model(s) {sorted(unknown)}; choose from {list(BUILDERS)}")

    for name in names:
        start = time.time()
        reset_scene()
        with tempfile.TemporaryDirectory() as work_dir:
            obj = BUILDERS[name](name, work_dir)
            path = args.out.resolve() / f"{name}.glb"
            export_glb(obj, path)
        print(f"{name}: {triangle_count(obj)} tris, {path.stat().st_size / 1024:.0f} KB, "
              f"{time.time() - start:.1f} s -> {path}")


if __name__ == "__main__":
    main()

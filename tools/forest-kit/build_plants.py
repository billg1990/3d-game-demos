"""Build shared/forest-kit/models/plants.glb: bushes, fern, grass tufts, flowers, reeds.

    /opt/venvs/asset-pipeline/bin/python tools/forest-kit/build_plants.py [--out DIR] [--grass quads|cards|blades|hybrid] [--previews [NAME ...]]

Everything is drawn and modelled by plantgen/ from fixed seeds; two runs give identical bytes.
Previews (Cycles, 2 threads) go to tools/forest-kit/previews/plant_*. Names: the seven model ids,
grass_compare, meadow_eye, meadow_third, meadow_flat, forest_floor, reeds_water, sheet, atlas.
"""

import os

os.environ.setdefault("OMP_NUM_THREADS", "2")

import argparse
import hashlib
import tempfile
from pathlib import Path

from plantgen import atlas, colour, models
from plantgen.glb import write_glb
from plantgen.validate import validate

HERE = Path(__file__).resolve().parent
# As matt as the grass layer of the ground (0.95). At 0.7 up-facing blades turn pale when seen against the sun, the ground does not.
MATERIAL = {"plant_atlas": {"albedo": "plant_atlas", "roughness": 0.95, "mask": True}}
STYLES = ("quads", "cards", "blades", "hybrid")


def write(path, plants, png):
    part = path.with_suffix(".part")                               # then moved into place: an engine never sees half a file
    write_glb(part, [(name, {"plant_atlas": arrays}) for name, arrays in plants.items()], MATERIAL, {"plant_atlas": ("image/png", png)})
    os.replace(part, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=HERE.parents[1] / "shared/forest-kit/models")
    ap.add_argument("--grass", choices=STYLES, default=STYLES[0], help="how grass_tuft_a is made")
    ap.add_argument("--previews", nargs="*", metavar="NAME")
    ap.add_argument("--preview-dir", type=Path, default=HERE / "previews")
    ap.add_argument("--scale", type=float, default=1.0, help="preview size factor")
    ap.add_argument("--samples", type=int, default=12, help="plants are emission-shaded, 12 with the denoiser are enough")
    args = ap.parse_args()

    sheet = atlas.draw()
    png = atlas.png_bytes(sheet)
    plants = models.build(args.grass)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "plants.glb"
    write(target, plants, png)
    validate(target)
    for name in ("grass_tuft_a", "grass_tuft_b", "flower_a"):
        a = plants[name]
        print(f"  {name}: average colour {colour.text(colour.average(a, sheet))}, lowest 8 cm {colour.text(colour.average(a, sheet, 0, 0.08))}, "
              f"above 20 cm {colour.text(colour.average(a, sheet, 0.2))}  (ground #567f31)")
    print(f"  sha256 {hashlib.sha256(target.read_bytes()).hexdigest()}  {target}")

    if args.previews is not None:
        from plantgen import previews
        with tempfile.TemporaryDirectory() as tmp:
            variants = {}
            for style in STYLES:
                variants[style] = Path(tmp) / f"{style}.glb"
                write(variants[style], models.build(style), png)
            previews.make(target, sheet, args.preview_dir, variants, args.previews or None, args.scale, args.samples)


if __name__ == "__main__":
    main()

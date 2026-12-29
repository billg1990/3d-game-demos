"""Real-time check in Godot (software Vulkan): stock materials, alpha cut-out, vertex-colour AO.

    python -m treegen.godot_check MODELS_DIR OUT.png      (from tools/forest-kit)

Writes one contact picture and prints how well LOD1 matches LOD0 at the switch distance.
Much faster than Cycles, so this was also the main tool while shaping the trees.
"""

import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from .previews import HEIGHT, SPECIES, SWITCH, grove, hstack, vstack


def shoot(shots, folder):
    (folder / "project.godot").write_text('config_version=5\n[application]\nconfig/name="treeshot"\n[rendering]\n'
                                          'lights_and_shadows/directional_shadow/size=4096\n')
    (folder / "shots.json").write_text(json.dumps(shots))
    script = Path(__file__).with_name("godot_shots.gd")
    (folder / script.name).write_text(script.read_text())
    subprocess.run(["xvfb-run", "-a", "godot", "--path", str(folder), "--rendering-driver", "vulkan",
                    "--script", script.name, "--", str(folder / "shots.json")], capture_output=True, check=False)
    return [Image.open(s["out"]).convert("RGB") for s in shots]


def main(models, out):
    models = Path(models).resolve()

    def tree(node, x, z, yaw, scale):
        return [str(models / f"tree_{SPECIES[node[:-5]]}.glb"), f"tree_{node}", float(x), float(z), float(yaw), float(scale)]

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shots = [dict(size=[1280, 720], fov=68, eye=[0, 1.7, 5], target=[0, 3.6, -8], people=[[0.9, -3]], trees=[tree(*t) for t in grove(0)]),
                 dict(size=[640, 400], fov=65, eye=[0.4, 1.7, 2.3], target=[0, 2.77, 0], trees=[tree("oak_a_lod0", 0, 0, 0.4, 1)]),
                 dict(size=[640, 400], fov=70, eye=[0.9, 1.7, 1.7], target=[0.7, 4.45, 0.72], trees=[tree("birch_a_lod0", 0, 0, 0.4, 1)])]
        for n in SPECIES:
            for lod in (0, 1):
                for yaw in (0.4, 2.5):
                    shots.append(dict(size=[360, 360], fov=32, eye=[0, 1.7, SWITCH[n]], target=[0, HEIGHT[n] * 0.52, 0], shadow=80,
                                      trees=[tree(f"{n}_lod{lod}", 0, 0, yaw, 1)]))
        for i, s in enumerate(shots):
            s["out"] = str(tmp / f"{i}.png")
        images = shoot(shots, tmp)
    k = 3
    for n in SPECIES:
        stats = []
        for lod in (0, 1):
            pair = []
            for _ in range(2):                                 # two sides; only what stands against the sky counts
                rise = (HEIGHT[n] * 0.52 - 1.7) / SWITCH[n]
                horizon = int(360 * (0.5 + rise / (2 * math.tan(math.radians(16))))) - 6
                a = np.asarray(images[k], float)[:horizon]
                hit = np.abs(a - a[0, 0]).max(-1) > 14
                pair.append((a[hit].mean(0), hit.sum()))
                k += 1
            stats.append((np.mean([p[0] for p in pair], 0), np.mean([p[1] for p in pair])))
        (c0, a0), (c1, a1) = stats
        print(f"{n}: mean colour {c0.round()} -> {c1.round()}  brightness x{c1.mean() / c0.mean():.3f}  covered area x{a1 / a0:.3f}")
    vstack([images[0], hstack(images[1:3])]).quantize(256).save(out, optimize=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])

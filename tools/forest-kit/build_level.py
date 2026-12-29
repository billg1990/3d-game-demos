"""Builds the forest level: terrain, river, splat and tint maps, water mesh, object placement, map.json.

    PY=/opt/venvs/asset-pipeline/bin/python
    $PY tools/forest-kit/build_level.py                    # build into shared/forest-kit, validate, 2D previews
    $PY tools/forest-kit/build_level.py --out DIR --no-previews
    $PY tools/forest-kit/build_level.py --determinism      # build twice in separate processes, compare sha256
    $PY tools/forest-kit/build_level.py --views all        # also render the reference pictures previews/level_view_*.jpg
                                                           # with the real models (Blender Cycles, 3-9 min per view)

The files are first written to a temporary folder and only replace the old ones when they validate (or with --force).
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
KIT = HERE.parents[1] / "shared" / "forest-kit"
SEED = 20261229


def sha(folder, files):
    return {f: hashlib.sha256((Path(folder) / f).read_bytes()).hexdigest() for f in files}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=KIT)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--kit", type=Path, default=None, help="folder whose models/*.glb are measured for map.json (default: --out)")
    ap.add_argument("--force", action="store_true", help="install the files even when validation fails")
    ap.add_argument("--no-validate", action="store_true")
    ap.add_argument("--no-previews", action="store_true")
    ap.add_argument("--previews", type=Path, default=HERE / "previews")
    ap.add_argument("--views", nargs="*", help="render these map views with the real models into previews/level_view_<name>.jpg ('all' for every one); slow")
    ap.add_argument("--determinism", action="store_true", help="only build twice and compare")
    a = ap.parse_args()
    from forestgen.level import FILES, Level

    if a.determinism:
        with tempfile.TemporaryDirectory() as t:
            sums = []
            for k in "ab":
                subprocess.run([sys.executable, __file__, "--out", f"{t}/{k}", "--kit", str(a.kit or a.out), "--seed", str(a.seed), "--no-validate", "--no-previews"], check=True, stdout=subprocess.DEVNULL)
                sums.append(sha(f"{t}/{k}", FILES))
            for f in FILES:
                print("same   " if sums[0][f] == sums[1][f] else "DIFFERS", sums[0][f][:16], f)
            return 0 if sums[0] == sums[1] else 1

    t0 = time.time()
    with tempfile.TemporaryDirectory() as t:
        level = Level(a.seed, kit=a.kit or a.out)
        level.write(t)
        print(f"generated in {time.time() - t0:.1f} s")
        if not a.no_validate:
            from forestgen.validate import validate
            rep = validate(t, kit=a.kit or a.out)
            if rep.failures and not a.force:
                print("not installed (use --force)")
                return 1
        total = 0
        for f in FILES:
            dst = a.out / f
            dst.parent.mkdir(parents=True, exist_ok=True)
            part = dst.with_name(dst.name + ".part")                      # never let a running game or import see half a file
            shutil.copyfile(Path(t) / f, part)
            part.replace(dst)
            total += dst.stat().st_size
            print(f"{dst.stat().st_size:9d}  {f}")
        print(f"{total:9d}  total (budget 2,300,000)")
        if total > 2_300_000:
            return 1
    if not a.no_previews:
        from forestgen import previews
        previews.make_all(a.out, a.previews)
    if a.views is not None:
        names = [] if a.views == ["all"] else a.views
        if not (a.out / "textures" / "textures.json").is_file() or not any((a.out / "models").glob("tree_*.glb")):
            print(f"--views needs the whole kit in {a.out} (models/ and textures/): nothing rendered")
            return 1
        subprocess.run([sys.executable, str(HERE / "forestgen" / "blender_scene.py"), "--map", str(a.out), "--out", str(a.previews),
                        "--models", "--samples", "16", "--size", "1600x900", *names], check=True)
    print(f"done in {time.time() - t0:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

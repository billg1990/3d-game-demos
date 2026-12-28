#!/usr/bin/env python
"""Regenerate the procedural textures and their previews. See README.md.

    generate.py                      every body, full size, into the demo's assets dir
    generate.py --only moon,earth    a subset
    generate.py --scale 0.25 --out /tmp/x --only moon    fast iteration
    generate.py --previews-only      re-render the previews from the files on disk
"""
from __future__ import annotations

import argparse
import importlib
import multiprocessing as mp
import os
import pkgutil
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the repo
HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE.parent.parent / "demos" / "01-solar-system" / "assets"
sys.path.insert(0, str(HERE))


def discover() -> list[str]:
    return sorted(m.name for m in pkgutil.iter_modules([str(HERE / "planetgen" / "bodies")])
                  if not m.name.startswith("_"))


def run_body(name: str, scale: float, out: str, threads: int) -> dict:
    """Generate one body and save its files (runs in a worker process)."""
    try:
        from planetgen import noise
        from planetgen.imageio import save_png
        from planetgen.preview import pole_metric, seam_metric
        noise.THREADS = threads
        t0 = time.time()
        outputs = importlib.import_module(f"planetgen.bodies.{name}").generate(scale)
        t1 = time.time()
        files = []
        for rel, arr in outputs.items():
            rec = {"rel": rel, "shape": arr.shape, "bytes": save_png(Path(out) / rel, arr)}
            if arr.shape[1] == 2 * arr.shape[0]:
                rec["seam"], rec["poles"] = seam_metric(arr), pole_metric(arr)
            files.append(rec)
        return {"name": name, "files": files, "gen": t1 - t0, "save": time.time() - t1}
    except Exception:
        return {"name": name, "error": traceback.format_exc()}


def report(res: dict) -> None:
    if "error" in res:
        print(f"[{res['name']}] FAILED\n{res['error']}", flush=True)
        return
    print(f"[{res['name']}] generated in {res['gen']:.1f}s, encoded in {res['save']:.1f}s")
    for f in res["files"]:
        h, w, c = (*f["shape"], 1)[:3]  # a greyscale map is (H, W)
        line = f"  {f['rel']:<34} {w}x{h}x{c}  {f['bytes'] / 1e6:6.2f} MB"
        if "seam" in f:
            line += f"  seam {f['seam']:.2f}"
            if not f["rel"].endswith("_normal.png"):  # tangent frames turn around a pole
                line += f"  pole std N {f['poles'][0]:.1f} S {f['poles'][1]:.1f}"
        print(line, flush=True)


def preview_names(out: Path) -> list[str]:
    tex = out / "textures"
    names = {p.name[: -len("_albedo.png")] for p in tex.glob("*_albedo.png")}
    names |= {p.name[: -len("_ring.png")] for p in tex.glob("*_ring.png")}
    if (out / "skybox" / "starfield.png").exists():
        names.add("starfield")
    return sorted(names)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="comma-separated body names")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output assets dir")
    ap.add_argument("--previews-dir", type=Path,
                    help="default: previews/ next to this script, or <out>/previews with --out")
    ap.add_argument("--jobs", type=int, default=2)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--no-previews", action="store_true")
    g.add_argument("--previews-only", action="store_true")
    a = ap.parse_args()

    out = a.out.resolve()
    shipping = out == DEFAULT_OUT
    prev_dir = a.previews_dir or (HERE / "previews" if shipping else out / "previews")
    bodies = discover()
    only = [s.strip() for s in a.only.split(",") if s.strip()] if a.only else None
    t0 = time.time()
    failed = False
    touched: set[str] = set()

    if not a.previews_only:
        unknown = [n for n in only or [] if n not in bodies]
        if unknown:
            ap.error(f"unknown bodies {unknown}; available: {bodies}")
        todo = only or bodies
        if shipping and a.scale != 1.0:
            print(f"WARNING: writing scale {a.scale} maps over the shipped assets; "
                  "use --out for experiments and re-run at full size.", flush=True)
        print(f"generating {', '.join(todo)} at scale {a.scale} -> {out}", flush=True)
        jobs = max(1, min(a.jobs, len(todo)))
        threads = max(1, a.jobs // jobs)
        args = [(n, a.scale, str(out), threads) for n in todo]
        results = []
        if jobs == 1:
            for x in args:
                results.append(run_body(*x))
                report(results[-1])
        else:
            with ProcessPoolExecutor(jobs, mp_context=mp.get_context("spawn")) as ex:
                for fut in [ex.submit(run_body, *x) for x in args]:
                    results.append(fut.result())
                    report(results[-1])
        failed = any("error" in r for r in results)
        for r in results:
            for f in r.get("files", []):
                stem = os.path.basename(f["rel"])[:-4]
                touched.add(stem.rsplit("_", 1)[0])
        n = sum(len(r.get("files", [])) for r in results)
        size = sum(f["bytes"] for r in results for f in r.get("files", []))
        print(f"total: {n} files, {size / 1e6:.2f} MB, {time.time() - t0:.1f}s", flush=True)

    if not a.no_previews:
        from planetgen.preview import write_previews
        t1 = time.time()
        names = preview_names(out)
        if a.previews_only:
            names = [n for n in names if not only or n in only]
        else:
            names = [n for n in names if n in touched]
        for p, size in write_previews(names, out, prev_dir):
            print(f"  preview {p}  {size / 1e3:.0f} KB", flush=True)
        print(f"previews: {time.time() - t1:.1f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python
"""Rebuild or verify every shipped asset of demos/01-solar-system with one command.

    build_all.py                     rebuild textures and models, validate, render previews
    build_all.py --textures-only     (or --models-only) one half of it
    build_all.py --skip-previews     assets only
    build_all.py --verify            rebuild into a temporary directory and compare with
                                     checksums.sha256; the shipped files are not touched
    build_all.py --update-checksums  rewrite checksums.sha256 from the shipped files (no build)

Run it with the pipeline's Python (see README.md), from any directory. Everything is built and
validated in a temporary directory first; only files whose content changed are then moved into
the demo, so a failed build never leaves half-updated assets. Exit code 0 means every step
passed (and, with --verify, every file matched).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parents[1] / "demos" / "01-solar-system" / "assets"
CHECKSUMS = HERE / "checksums.sha256"
PREVIEWS = HERE / "previews"
TEXTURES, MODELS = ("textures/*.png", "skybox/*.png"), ("models/*.glb",)


def find(root: Path, patterns) -> list[str]:
    """Asset paths relative to root. Godot's *.import and extracted *.jpg files never match."""
    return sorted(p.relative_to(root).as_posix() for pattern in patterns for p in root.glob(pattern))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def describe(path: Path) -> str:
    """'2048x1024 RGB' or '3200 triangles', read from the file header."""
    data = path.read_bytes()
    if path.suffix == ".png":
        w, h, depth, kind = struct.unpack(">IIBB", data[16:26])
        return f"{w}x{h} { {0: 'grey', 2: 'RGB', 3: 'palette', 4: 'grey+A', 6: 'RGBA'}[kind]} {depth}-bit"
    doc = json.loads(data[20:20 + struct.unpack_from("<I", data, 12)[0]])
    count = sum(doc["accessors"][p["indices"]]["count"] for m in doc["meshes"] for p in m["primitives"])
    return f"{count // 3} triangles"


def run(title: str, script: str, *args) -> None:
    print(f"\n=== {title}", flush=True)
    start = time.time()
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    code = subprocess.run([sys.executable, str(HERE / script), *map(str, args)], env=env).returncode
    if code:
        sys.exit(f"\nFAILED: {title} ({script} returned exit code {code}). No shipped asset was changed.")
    print(f"=== {title}: ok, {time.time() - start:.0f} s", flush=True)


def build(out: Path, a) -> None:
    """Generate and validate the selected assets in `out`."""
    if not a.models_only:
        run("textures", "generate.py", "--out", out, "--jobs", a.jobs, "--no-previews")
    if not a.textures_only:
        run("models", "blender/build_models.py", "--out", out / "models")
        run("model validation", "blender/validate_glb.py", out / "models")


def render_previews(out: Path, a) -> None:
    if not a.models_only:
        run("texture previews", "generate.py", "--out", out, "--previews-only", "--previews-dir", PREVIEWS)
    if not a.textures_only:
        run("model previews", "blender/render_previews.py", "--models", out / "models", "--out", PREVIEWS)


def install(out: Path, names: list[str]) -> int:
    """Move new or changed files into the demo, each one atomically."""
    changed = 0
    for name in names:
        target = ASSETS / name
        if target.exists() and sha256(target) == sha256(out / name):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f".{target.name}.tmp")
        shutil.copyfile(out / name, tmp)
        os.replace(tmp, target)
        changed += 1
    return changed


def read_checksums(patterns) -> dict[str, str]:
    if not CHECKSUMS.exists():
        return {}
    pairs = [line.split(maxsplit=1) for line in CHECKSUMS.read_text().splitlines() if line.strip()]
    folders = tuple(p.split("/")[0] + "/" for p in patterns)
    return {name.lstrip("*"): digest for digest, name in pairs if name.lstrip("*").startswith(folders)}


def verify(out: Path, patterns) -> bool:
    """Compare the rebuilt and the shipped files with checksums.sha256."""
    want = read_checksums(patterns)
    ok = bool(want)
    print(f"\n{'file':<32} {'rebuilt':<9} shipped")
    for name in sorted(set(want) | set(find(out, patterns)) | set(find(ASSETS, patterns))):
        def status(root):
            if not (root / name).exists():
                return "MISSING"
            if name not in want:
                return "UNLISTED"
            return "MATCH" if sha256(root / name) == want[name] else "DIFFERS"
        rebuilt, shipped = status(out), status(ASSETS)
        ok &= rebuilt == shipped == "MATCH"
        print(f"{name:<32} {rebuilt:<9} {shipped}")
    print(f"\nverify: {'all ' + str(len(want)) + ' files MATCH' if ok else 'NOT identical'}")
    if not ok:
        print("A different CPU, OS or package version can change a few bytes without a visible\n"
              "difference; see 'Reproducibility' in README.md.")
    return ok


def summary(patterns) -> None:
    print(f"\n{'file':<32} {'bytes':>10}  contents")
    for name in find(ASSETS, patterns):
        print(f"{name:<32} {(ASSETS / name).stat().st_size:>10,}  {describe(ASSETS / name)}")
    everything = find(ASSETS, TEXTURES + MODELS)
    total = sum((ASSETS / name).stat().st_size for name in everything)
    print(f"total shipped: {len(everything)} files, {total:,} bytes ({total / 1e6:.1f} MB)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    half = ap.add_mutually_exclusive_group()
    half.add_argument("--textures-only", action="store_true")
    half.add_argument("--models-only", action="store_true")
    ap.add_argument("--jobs", type=int, default=2, help="parallel texture workers (Blender always uses 2 threads)")
    ap.add_argument("--skip-previews", action="store_true")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--update-checksums", action="store_true")
    a = ap.parse_args()
    patterns = TEXTURES if a.textures_only else MODELS if a.models_only else TEXTURES + MODELS

    if a.update_checksums:
        if a.textures_only or a.models_only:
            ap.error("--update-checksums always covers every shipped asset")
        names = find(ASSETS, patterns)
        CHECKSUMS.write_text("".join(f"{sha256(ASSETS / n)}  {n}\n" for n in names))
        print(f"{CHECKSUMS}: {len(names)} files")
        return 0

    start = time.time()
    with tempfile.TemporaryDirectory(prefix="asset-build-") as tmp:
        out = Path(tmp)
        build(out, a)
        if a.verify:
            ok = verify(out, patterns)
            print(f"done in {time.time() - start:.0f} s")
            return 0 if ok else 1
        built = find(out, patterns)
        if not a.skip_previews:
            render_previews(out, a)
        changed = install(out, built)  # last, so that any failed step leaves the demo as it was
    summary(patterns)
    print(f"{changed} of {len(built)} rebuilt files differed from the shipped ones and were replaced")
    want = read_checksums(patterns)
    if any(want.get(n) != sha256(ASSETS / n) for n in find(ASSETS, patterns)):
        print("NOTE: the shipped assets no longer match checksums.sha256; if that is intended, "
              "run build_all.py --update-checksums")
    print(f"done in {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Fetch real public-domain planet maps and convert them to the demo's texture contract.

This is the documented ALTERNATIVE to the procedural textures the demo ships. Outputs go to a
git-ignored, Godot-ignored folder and are never written to the contract paths. See README.md for
provenance, licences and how to swap the maps in.

Every source is pinned to a git commit and a sha256. A download whose hash differs is discarded
before anything tries to decode it.

Output convention: equirectangular 2:1, row 0 = north, column 0 = longitude -180, east to the right.

    python fetch_realdata.py                     # everything
    python fetch_realdata.py --only earth mars
    python fetch_realdata.py --official-only     # only files hosted in NASA's own repositories

Needs numpy and Pillow; everything else is the standard library.
"""
import argparse
import hashlib
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "demos/01-solar-system/assets/alt-realdata"
MAX_BYTES = 32 * 1024 * 1024
FORMATS = ("TIFF", "JPEG", "PNG", "WEBP")
Image.MAX_IMAGE_PIXELS = 50_000_000

NASA_3D = ("nasa/NASA-3D-Resources", "11ebb4ee043715aefbba6aeec8a61746fad67fa7")
WORLDWIND = ("NASAWorldWind/WebWorldWind", "5ffe2dfc54ab4d744fc9e587af9639c9910db228")
MOON_REHOST = ("tysonfarrington-cmyk/lunar-estates-assets", "1eed1f486b0ce07797cce959aca6b16af9865663")


def nasa3d(name):
    return f"Images and Textures/{name}/{name}.tif"


# key: repo+commit, path, sha256, output, size, steps applied before resizing, hosted by NASA itself?
SOURCES = {
    "venus": dict(
        repo=NASA_3D, path=nasa3d("Venus"), out="textures/venus_albedo.png", steps=("edges", "seam"),
        sha256="23f5ac6cf4423aab75d83db70c0474e3eefd01a86a684ea18748c4190955fed8", official=True),
    "earth": dict(
        repo=WORLDWIND, path="images/BMNG_world.topo.bathy.200405.3.2048x1024.jpg",
        out="textures/earth_albedo.png", steps=(),
        sha256="7405c39a220bc37519474eba54625a0d1a02b6ad954895147c103a1bc8dd61fb", official=True),
    "earth_night": dict(
        repo=WORLDWIND, path="images/dnb_land_ocean_ice_2012.png",
        out="textures/earth_night.png", steps=("lights",),
        sha256="c1893c1a97634f9d9dc45a62f83916c77cae742d5128551f8d7c4e4f5296ed36", official=True),
    "moon": dict(
        repo=MOON_REHOST, path="moon-color-2k.webp", out="textures/moon_albedo.png", steps=(),
        sha256="79c3f75a3ead4d4e39391f2ebb7acdc3d881283e6162becbb0d827b234891398", official=False),
    "mars": dict(
        repo=NASA_3D, path=nasa3d("Mars"), out="textures/mars_albedo.png", steps=("edges", "seam"),
        sha256="fb094158273b465ba4c017be9d13e266a86921f3aa7ac0eb99d6943e0f3e5f47", official=True),
    "jupiter": dict(
        repo=NASA_3D, path=nasa3d("Jupiter"), out="textures/jupiter_albedo.png", steps=("edges", "seam"),
        sha256="4acd6f0f6b11cf914dd76e304aaeef25cac954661274b5e84b96121e9f2d8ebc", official=True),
    "saturn": dict(
        repo=NASA_3D, path=nasa3d("Saturn"), out="textures/saturn_albedo.png", steps=("edges", "seam"),
        sha256="aca2a8ae07c9b506d13b656ba89ecacb383f32f1e5ffe52fae6b8c16c581816f", official=True),
    "neptune": dict(
        repo=NASA_3D, path=nasa3d("Neptune"), out="textures/neptune_albedo.png", steps=("edges", "seam"),
        sha256="91028ea476144a139a7353e6c33b8785953327e17a4288ab043a229568ed7227", official=True),
    "starfield": dict(
        repo=NASA_3D, path=nasa3d("Tycho Star Map"), out="skybox/starfield.png", steps=("flip",),
        size=(4096, 2048),
        sha256="fc2d3ab9a05826719cefbf84e07832cb1177facf72cf402417df479022564dad", official=True),
}


def url_of(src):
    repo, commit = src["repo"]
    return f"https://raw.githubusercontent.com/{repo}/{commit}/{urllib.parse.quote(src['path'])}"


def download(key, src, cache):
    """Return the local path of a verified download, reusing a cached copy whose hash still matches."""
    dest = cache / (key + Path(src["path"]).suffix)
    if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == src["sha256"]:
        return dest, True
    request = urllib.request.Request(url_of(src), headers={"User-Agent": "fetch-realdata/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"{key}: larger than the {MAX_BYTES} byte limit")
    digest = hashlib.sha256(data).hexdigest()
    if digest != src["sha256"]:
        raise ValueError(f"{key}: sha256 mismatch, expected {src['sha256']}, got {digest}")
    dest.write_bytes(data)
    return dest, False


def repair_edges(a):
    """The JPL maps have darkened outermost columns/rows (an old resampling edge). Replace them."""
    a = a.copy()
    left, right = a[:, 2].copy(), a[:, -3].copy()
    for i, col in enumerate((-2, -1, 0, 1)):
        t = (i + 1) / 5
        a[:, col] = right * (1 - t) + left * t
    a[:2] = a[2]
    a[-3:] = a[-4]
    return a


def heal_seam(a, width_deg=8.0):
    """Remove the brightness step across the +-180 wrap with a ramp that fades out on both sides."""
    n = max(4, int(a.shape[1] * width_deg / 360))
    step = a[:, 0] - a[:, -1]
    kernel = np.ones(5, np.float32) / 5
    padded = np.pad(step, ((2, 2), (0, 0)), mode="edge")
    step = np.stack([np.convolve(padded[:, c], kernel, "valid") for c in range(3)], axis=1)
    ramp = 0.5 * (1 - np.arange(n, dtype=np.float32) / n)[None, :, None]
    a = a.copy()
    a[:, :n] -= step[:, None] * ramp
    a[:, -n:] += step[:, None] * ramp[:, ::-1]
    return a


def isolate_lights(a):
    """Black Marble tints land and ice blue; an emission map needs black there. Keep the warm light."""
    warm = np.clip((a[..., 0] - 0.62 * a[..., 2] - 4) / 30, 0, 1)[..., None]
    return a * warm


STEPS = {
    "edges": repair_edges,
    "seam": heal_seam,
    "lights": isolate_lights,
    "flip": lambda a: a[:, ::-1],
}


def resize_wrapped(a, size):
    """Bicubic resize that wraps in longitude, so resampling cannot reintroduce a seam."""
    h, w = a.shape[:2]
    if (w, h) == size:
        return a
    pad = 8
    padded = np.concatenate([a[:, -pad:], a, a[:, :pad]], axis=1)
    bands = [
        np.asarray(Image.fromarray(padded[..., c]).resize(
            size, Image.Resampling.BICUBIC, box=(pad, 0, pad + w, h)))
        for c in range(3)
    ]
    return np.stack(bands, axis=-1)


def convert(path, src, dest):
    with Image.open(path, formats=FORMATS) as im:
        source_size = im.size
        if im.width != 2 * im.height:
            raise ValueError(f"{path.name}: {im.size} is not a 2:1 equirectangular map")
        a = np.asarray(im.convert("RGB"), dtype=np.float32)
    for step in src["steps"]:
        a = STEPS[step](a)
    a = resize_wrapped(np.ascontiguousarray(a), src.get("size", (2048, 1024)))
    out = Image.fromarray(np.clip(np.rint(a), 0, 255).astype(np.uint8), "RGB")
    dest.parent.mkdir(parents=True, exist_ok=True)
    out.save(dest, optimize=True, compress_level=9)
    return source_size


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT,
                    help="output root; textures/ and skybox/ are created inside (default: %(default)s)")
    ap.add_argument("--only", nargs="+", choices=sorted(SOURCES), metavar="KEY",
                    help="subset of: " + ", ".join(sorted(SOURCES)))
    ap.add_argument("--official-only", action="store_true",
                    help="skip maps that are re-hosted by third parties (currently: moon)")
    args = ap.parse_args()

    cache = args.out / "downloads"
    cache.mkdir(parents=True, exist_ok=True)
    failed, total = [], 0
    for key, src in SOURCES.items():
        if args.only and key not in args.only:
            continue
        if args.official_only and not src["official"]:
            print(f"{key:12s} skipped (not hosted by NASA)")
            continue
        start = time.time()
        try:
            path, cached = download(key, src, cache)
            dest = args.out / src["out"]
            w, h = convert(path, src, dest)
        except (OSError, ValueError) as err:
            failed.append(key)
            print(f"{key:12s} FAILED: {err}", file=sys.stderr)
            continue
        size = dest.stat().st_size
        total += size
        print(f"{key:12s} {'cached' if cached else 'downloaded'} {path.stat().st_size / 1e6:5.2f} MB "
              f"({w}x{h}) -> {src['out']} {size / 1e6:5.2f} MB, {time.time() - start:.1f} s")
    print(f"total output {total / 1e6:.1f} MB in {args.out}")
    if failed:
        sys.exit("failed: " + ", ".join(failed))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Install MPFB2 (MakeHuman for Blender) and the CC0 asset files that build_warrior_b.py needs, outside the repo.

    python setup_mpfb.py --dir ~/.cache/mpfb-route-b [--with-viking]

Idempotent. Layout it creates under --dir:
    src/mpfb2/                git checkout of MPFB2 at the pinned commit (build tool, GPLv3, never shipped)
    home/.config/blender/...  a private Blender HOME in which that checkout is installed as an extension
    packs/<name>.zip          MakeHuman asset packs (CC0), sha256 checked
    assets/<name>/...         only the files we use, extracted from the packs
"""
import argparse, hashlib, os, shutil, subprocess, sys, urllib.request, zipfile
from pathlib import Path

MPFB_REPO = "https://github.com/makehumancommunity/mpfb2"
MPFB_COMMIT = "30c159e4632ce72a6c0c6ec9650987cf432608cc"          # v2.0.18
PACK_URL = "https://github.com/Makehuman-2/MH2_Asset_Repository_CCO/releases/download/CC0/{}.zip"
PACKS = {
    # name: (sha256, path prefixes to extract)
    "hm08-mh_system_CC0": (
        "344e7caee49f3b39d4c5474f32157ea819ff10a40edebd65c259e7d7e8cc3986",
        ["README", "manifest.json", "assets/skins/middleage_caucasian_male/", "assets/eyes/low-poly/",
         "assets/eyes/high-poly/", "assets/eyes/materials/"]),
}
VIKING = {
    # Only for the side experiment. NOT used in warrior_b.glb: the pack says CC0, but the .obj files inside
    # still carry an "AGPL3" comment written by the old MakeClothes exporter.
    "hm08-RP_Viking_set_CC0": (
        "3360490bc289399363a816cdc70f45f6509e8e334bc2c4bd894e6134a6610d03", ["README", "manifest.json", "assets/"]),
}
BLENDER_VERSION = "5.3"


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def git(*a, cwd=None):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.environ.get("MPFB_DIR"), required="MPFB_DIR" not in os.environ)
    ap.add_argument("--with-viking", action="store_true", help="also fetch the pack used by the side experiment")
    a = ap.parse_args()
    root = Path(a.dir).expanduser().resolve()
    src = root / "src" / "mpfb2"
    if not (src / ".git").exists():
        src.mkdir(parents=True, exist_ok=True)
        git("init", "-q", cwd=src)
        git("remote", "add", "origin", MPFB_REPO, cwd=src)
    try:
        head = git("rev-parse", "HEAD", cwd=src)
    except subprocess.CalledProcessError:
        head = ""
    if head != MPFB_COMMIT:
        git("fetch", "-q", "--depth", "1", "origin", MPFB_COMMIT, cwd=src)
        git("checkout", "-q", "FETCH_HEAD", cwd=src)
    assert git("rev-parse", "HEAD", cwd=src) == MPFB_COMMIT
    print("mpfb2", MPFB_COMMIT)

    ext = root / "home" / ".config" / "blender" / BLENDER_VERSION / "extensions" / "user_default"
    ext.mkdir(parents=True, exist_ok=True)
    link = ext / "mpfb"
    if not link.exists():
        link.symlink_to(src / "src" / "mpfb", target_is_directory=True)

    packs = dict(PACKS, **(VIKING if a.with_viking else {}))
    (root / "packs").mkdir(exist_ok=True)
    for name, (digest, prefixes) in packs.items():
        z = root / "packs" / f"{name}.zip"
        if not z.exists() or sha256(z) != digest:
            print("downloading", name)
            tmp = z.with_suffix(".part")
            with urllib.request.urlopen(PACK_URL.format(name)) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f)
            tmp.replace(z)
        got = sha256(z)
        if got != digest:
            sys.exit(f"sha256 mismatch for {z}: {got}")
        out = (root / "assets" / name).resolve()
        with zipfile.ZipFile(z) as zf:
            for i in zf.infolist():
                if i.is_dir() or not any(i.filename.startswith(p) for p in prefixes):
                    continue
                dst = (out / i.filename).resolve()
                if not dst.is_relative_to(out):
                    sys.exit(f"unsafe path in {z}: {i.filename}")
                if not dst.exists() or dst.stat().st_size != i.file_size:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(zf.read(i))
        print(name, "ok", digest[:12])
    print("ready:", root)


if __name__ == "__main__":
    main()

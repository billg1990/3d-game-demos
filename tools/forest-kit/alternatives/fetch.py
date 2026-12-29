#!/usr/bin/env python3
"""Download the third-party sources of the alternatives survey into a scratch directory.

    python3 fetch.py --dest /path/to/scratch/dl            # everything
    python3 fetch.py --dest /path/to/scratch/dl ez-tree    # one or more names
    python3 fetch.py --list

Nothing here is used by the shipped forest kit and nothing downloaded belongs in the repository.
Every source is pinned to a commit and fetched BY that commit id, so git itself guarantees the content; the id of
the checkout is compared again afterwards. Only the listed folders are downloaded (several of the repositories are
hundreds of megabytes). Only git, curl and the standard library are needed. Licences and findings: NOTES.md.
"""
import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path

# name: (owner/repo, commit, [paths to check out; empty = all])
SOURCES = {
    # --- Part A: CC0 models -------------------------------------------------------------------------------------
    "quaternius-megakit": ("petroulacl/fps-buildings-env-kit", "1dd8e932402deb82422920df2e7fd079391e55d3",
                           ["/README.md", "/environment/vegetation/", "/environment/ground-textures/ambientcg/Grass004_2K-JPG/",
                            "/environment/ground-textures/ambientcg/Ground037_2K-JPG/"]),
    "quaternius-ultimate": ("walterpalladino/godot-quaternius-ultimate-stylized-nature",
                            "d36a06461359a8e60039e17b95d50bedc96c1edc",
                            ["/LICENSE", "/ultimate-stylized-nature/sources/", "/ultimate-stylized-nature/materials/"]),
    "quaternius-site": ("Quaternius/quaternius.github.io", "554658aa3cac18bbb6523de03323d99c3c3ca262",
                        ["/license.html", "/faq.html", "/packs/stylizednaturemegakit.html", "/packs/ultimatestylizednature.html"]),
    "kenney-nature": ("GeorgeQLe/assets-3d-nature", "8f3134f5349c6f0393b106b83aff6a96e96b3439",
                      ["/README.md", "/LICENSES/", "/assets/kenney/nature-kit/Models/GLTF format/"]),
    "kaykit-hex": ("KayKit-Game-Assets/KayKit-Medieval-Hexagon-Pack-1.0", "84fa4e91af6a88989be7c99e0891cede11f2ca38",
                   ["/LICENSE.txt", "/README.md", "/addons/kaykit_medieval_hexagon_pack/Assets/gltf/decoration/nature/"]),
    # --- Part B: tree generators ------------------------------------------------------------------------------------
    "ez-tree": ("dgreenheck/ez-tree", "dcf309bd86bd521083d9c70f01f2de45fdc7c457", []),
    "sapling-52": ("irawanramadhan/add_curve_sapling", "878d950bec9fd8e01d933fda4a9a932e46f49905", []),
    "sapling-abpy": ("abpy/improved-sapling-tree-generator", "f7ae16ff2c73fba2ea6e0320bcd9d2976c27cfdf", []),
    "tree-gen": ("friggog/tree-gen", "01e872182a0f955349e51bb1a68ed4dfd665f81c", []),
    "modular-tree": ("MaximeHerpin/modular_tree", "36d556111c1b0784220f2035d053688bc8def4a5", []),
    "proctree-js": ("supereggbert/proctree.js", "c1ea9dc2c1b0d3cc37cb7645b50b27c984505382", []),
    "seedthree": ("SkyeShark/SeedThree", "da12dcc8432317151e00285afe4dbd94620bd271",
                  ["/LICENSE", "/README.md", "/package.json", "/docs/", "/src/", "/scripts/*.mjs"]),
    "ghibli-tree": ("fanhhh1103/ghibli-3d-tree-skill", "bd22ab89bca7165ecfd728ddfa70191d665276ce", []),
}


# Files stored with Git LFS that we need: a checkout holds only a pointer (hash and size); GitHub's media host has the data.
LFS = {
    "ez-tree": ("src/app/public/textures/leaves/", "src/app/public/textures/bark/"),
}


def git(*args, cwd=None):
    env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1", GIT_TERMINAL_PROMPT="0")
    r = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=cwd, env=env, text=True, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()[-400:]}")
    return r.stdout.strip()


def fetch_lfs(name, d):
    repo, commit, _ = SOURCES[name]
    for p in sorted(d.rglob("*")):
        rel = p.relative_to(d).as_posix()
        if not (p.is_file() and rel.startswith(LFS[name]) and p.stat().st_size < 400):
            continue
        text = p.read_text(errors="replace")
        if not text.startswith("version https://git-lfs"):
            continue
        fields = dict(line.split(" ", 1) for line in text.splitlines())
        url = f"https://media.githubusercontent.com/media/{repo}/{commit}/{rel}"
        r = subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "120", url], capture_output=True)
        if r.returncode or "sha256:" + hashlib.sha256(r.stdout).hexdigest() != fields["oid"]:
            raise RuntimeError(f"LFS file {rel}: download failed or wrong hash")
        p.write_bytes(r.stdout)


def fetch(name, dest):
    repo, commit, paths = SOURCES[name]
    d = dest / name
    if not (d / ".git").exists():
        d.mkdir(parents=True, exist_ok=True)
        git("init", "-q", cwd=d)
        git("remote", "add", "origin", f"https://github.com/{repo}", cwd=d)
    git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", commit, cwd=d)
    if paths:
        git("sparse-checkout", "set", "--no-cone", *paths, cwd=d)
    git("checkout", "-q", "--detach", commit, cwd=d)
    head = git("rev-parse", "HEAD", cwd=d)
    if head != commit:
        raise RuntimeError(f"{name}: expected {commit}, got {head}")
    if name in LFS:
        fetch_lfs(name, d)
    files = [p for p in d.rglob("*") if p.is_file() and ".git" not in p.relative_to(d).parts]
    print(f"OK  {name:22s} {commit[:10]}  {len(files):4d} files  {sum(p.stat().st_size for p in files) / 1e6:7.1f} MB  {repo}",
          flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--dest", type=Path)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        for n, (r, c, _) in SOURCES.items():
            print(f"{n:22s} https://github.com/{r} @ {c}")
        return 0
    if not a.dest:
        ap.error("--dest is required")
    dest = a.dest.resolve()
    if Path(__file__).resolve().parents[3] in [dest, *dest.parents]:
        ap.error("--dest must be outside the repository")
    unknown = [n for n in a.names if n not in SOURCES]
    if unknown:
        ap.error(f"unknown source(s): {', '.join(unknown)}")
    bad = 0
    for n in a.names or SOURCES:
        try:
            fetch(n, dest)
        except RuntimeError as e:
            bad += 1
            print(f"ERR {n}: {e}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

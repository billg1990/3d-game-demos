"""Recreate the vendored animation files from the original CC0 files on GitHub.

    python fetch_sources.py                 # download, check sha256, write both subsets
    python fetch_sources.py --source DIR    # use existing copies of the source files (flat folder)
    python fetch_sources.py --check         # rebuild in a temp folder and compare with the vendored files

ual_subset.glb     rig, mannequin and 10 clips of UAL 1 standard (24 fps glTF mirror)
ual30_subset.glb   clips only: the same UAL 1 clips at their native 30 fps, and the UAL 2 sword clips
Only needed to audit or extend the vendored subset; normal builds never use the network.
"""

import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from charlib import gltf_io as g  # noqa: E402

RAW = "https://raw.githubusercontent.com"
UAL = f"{RAW}/J-Ponzo/gltf-universal-animation-library/e24c23cf2a1323488a3faa226ea7ea21f644b73e/glTF"
UAL30 = f"{RAW}/Dallolz/moorfall-assets/1e83864f55ff8646e929ac9b73faa75df29161de/animations"
FILES = {  # name -> (folder URL, sha256)
    "AnimationLibrary_Godot_Standard.gltf":
        (UAL, "0ff075c7ad6855c5c2c37a171592ee8f0d6ab2f58259e2be77a9b63dd8027765"),
    "AnimationLibrary_Godot_Standard.bin":
        (UAL, "6e65377d81558333c4093dbb144a48fd19019343d82b1a3a7992a98ec0e0543c"),
    "UAL1.glb": (UAL30, "69591853d817488edaa8fd9bf8fc1d821eaeaf789f8627b3cd23b41c4ed67997"),
    "UAL2.glb": (UAL30, "0815dd05531cae9bc313fc9c0ba81330bc72f8e19ec45f73738e74ddc5796a43"),
}
CLIPS = ("Idle_Loop", "Walk_Loop", "Jog_Fwd_Loop", "Sprint_Loop", "Jump_Start", "Jump_Loop", "Jump_Land",
         "Sword_Idle", "Sword_Attack", "Roll")
CLIPS2 = ("Sword_Regular_A", "Sword_Regular_A_Rec", "Sword_Regular_B", "Sword_Regular_B_Rec")
OUT, OUT30 = HERE / "ual_subset.glb", HERE / "ual30_subset.glb"

# The second mirror ships the same skeleton (same joints, same rest axes) under Unreal-style names.
UNREAL_NAMES = {"pelvis": "DEF-hips", "spine_01": "DEF-spine.001", "spine_02": "DEF-spine.002",
                "spine_03": "DEF-spine.003", "neck_01": "DEF-neck", "Head": "DEF-head"}
for _s in "lr":
    for _a, _b in (("clavicle", "shoulder"), ("upperarm", "upper_arm"), ("lowerarm", "forearm"), ("hand", "hand"),
                   ("thigh", "thigh"), ("calf", "shin"), ("foot", "foot"), ("ball", "toe")):
        UNREAL_NAMES[f"{_a}_{_s}"] = f"DEF-{_b}.{_s.upper()}"
    for _f in ("index", "middle", "ring", "pinky", "thumb"):
        for _k in "123":
            UNREAL_NAMES[f"{_f}_0{_k}_{_s}"] = f"DEF-{'' if _f == 'thumb' else 'f_'}{_f}.0{_k}.{_s.upper()}"


def verify(folder):
    for name, (_, digest) in FILES.items():
        got = hashlib.sha256((folder / name).read_bytes()).hexdigest()
        if got != digest:
            raise SystemExit(f"{name}: sha256 {got}, expected {digest}")


def build(folder, out):
    """Mannequin + skeleton + the source clips we use, key values untouched.

    Dropped: the stray icosphere, the other 36 clips, and every translation or
    scale track that only repeats the rest pose."""
    source = g.Gltf.load(folder / "AnimationLibrary_Godot_Standard.gltf")
    rig = g.Rig.from_gltf(source)
    source.data["asset"]["generator"] += " (subset by character-pipeline/data/fetch_sources.py)"
    for mesh in source.data["meshes"]:
        for prim in mesh["primitives"]:
            prim["attributes"].pop("TEXCOORD_0", None)  # no textures in this file
            prim["attributes"].pop("TEXCOORD_1", None)
    clips = [g.read_clip(source, name, rig) for name in CLIPS]
    source.data["animations"] = []
    for clip in clips:
        g.write_clip(source, clip)
    return source.save(out)


def build30(folder, out):
    """Clips on the canonical skeleton, no mesh, from the 30 fps files."""
    from charlib import transfer

    model = g.Gltf.load(folder / "AnimationLibrary_Godot_Standard.gltf")
    rig = g.Rig.from_gltf(model)
    clips = []
    for file, names in (("UAL1.glb", CLIPS), ("UAL2.glb", CLIPS2)):
        source = g.Gltf.load(folder / file)
        for node in source.data["nodes"]:
            node["name"] = UNREAL_NAMES.get(node.get("name"), node.get("name"))
        source_rig = g.Rig.from_gltf(source)
        clips += [transfer.transfer_clip(g.read_clip(source, n, source_rig), source_rig, rig)[0] for n in names]
    g.strip_meshes(model)
    model.data["asset"]["generator"] = "3d-game-demos character-pipeline/data/fetch_sources.py"
    for clip in clips:
        g.write_clip(model, clip)
    return model.save(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, help="folder that already holds the two original files")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = args.source
        if folder is None:
            folder = Path(tmp)
            for name, (url, _) in FILES.items():
                subprocess.run(["curl", "-fsSL", "-o", folder / name, f"{url}/{name}"], check=True)
        verify(folder)
        bad = 0
        for make, out in ((build, OUT), (build30, OUT30)):
            target = Path(tmp) / out.name if args.check else out
            size = make(folder, target)
            if args.check:
                same = target.read_bytes() == out.read_bytes()
                bad += not same
                print(f"{out.name}: {'matches its sources' if same else 'DIFFERS from its sources'}")
            else:
                print(f"wrote {out} ({size / 1024:.0f} KB)")
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()

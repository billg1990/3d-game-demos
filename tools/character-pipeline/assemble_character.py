"""Combine one skinned mesh with one or more clip libraries into a contract GLB.

    python assemble_character.py --mesh knight.glb --clips clip_sets/clips_default.glb \\
        [--clips more.glb] [--rename Walk_Loop=walk] [--only idle,walk,run] --out warrior.glb

The mesh must be skinned to the canonical bone names (see README.md); clips it brings along are
dropped unless --keep-clips is given.  When two libraries hold the same clip name the later one
wins.  `weapon_r` is added when missing.  If the joints sit at other places than in the clip
library, the hips travel is scaled by the leg-length ratio; if bones have other rest axes, the
motion is transferred as global rotations.  Needs only numpy and scipy, not Blender.
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from charlib import gltf_io as g, measure, rigdef, transfer  # noqa: E402

CONTRACT = ("idle", "walk", "run", "jump_start", "fall", "land", "attack_1")


def assemble(mesh, libraries, out, rename=None, only=None, keep_clips=False, name=None, credit=None, log=print):
    rename = rename or {}
    model = g.Gltf.load(mesh)
    if not model.data.get("skins"):
        raise SystemExit(f"{mesh}: no skin; the mesh must be bound to the canonical skeleton")
    if keep_clips:
        libraries = [mesh, *libraries]
    model_rig = g.Rig.from_gltf(model)
    model.data["animations"] = []
    if rigdef.HAND not in model_rig.index:
        raise SystemExit(f"{mesh}: bone {rigdef.HAND} is missing; is this the canonical skeleton?")
    if rigdef.ensure_weapon_bone(model):
        log(f"added bone {rigdef.WEAPON} to {rigdef.HAND}")
    for i, node in enumerate(model.data["nodes"]):  # helper object some exports carry along
        if node.get("name", "").startswith("Icosphere") and not node.get("children"):
            g.drop_nodes(model, {node["name"]})
            log("dropped the stray Icosphere node")
            break
    rig = g.Rig.from_gltf(model)
    clips = {}
    for library in libraries:
        source = g.Gltf.load(library)
        source_rig = g.Rig.from_gltf(source)
        lacking = transfer.missing_bones(source_rig, rig)
        extra = transfer.missing_bones(rig, source_rig)
        (angle, bone), (dist, far) = transfer.rest_difference(source_rig, rig)
        log(f"{Path(library).name}: {len(source.data.get('animations', []))} clips; rest pose differs by at most "
            f"{angle:.2f} deg ({bone}) and {dist * 100:.2f} cm ({far})")
        if lacking:
            log(f"   WARNING bones without animation: {lacking}")
        if extra:
            log(f"   WARNING clip bones the mesh lacks: {extra}")
        for clip_name in g.clip_names(source):
            new = rename.get(clip_name, clip_name)
            if only and new not in only:
                continue
            clip = g.read_clip(source, clip_name, source_rig)
            clip.name = new
            clip, ratio, _ = transfer.transfer_clip(clip, source_rig, rig)
            if new in clips:
                log(f"   {new}: replaces the one from an earlier library")
            clips[new] = clip
        if ratio != 1.0:
            log(f"   hips travel scaled by the leg-length ratio {ratio:.4f} "
                f"(legs {transfer.leg_length(rig):.3f} m, clip rig {transfer.leg_length(source_rig):.3f} m)")
    order = [n for n in CONTRACT if n in clips] + [n for n in clips if n not in CONTRACT]
    for clip_name in order:
        g.write_clip(model, clips[clip_name])
    if name:
        model.data["nodes"][model.data["scenes"][model.data.get("scene", 0)]["nodes"][0]]["name"] = name
    credit = credit or model.data["asset"].get("copyright")  # who made what travels inside the file
    model.data["asset"] = {"version": "2.0", "generator": "3d-game-demos character-pipeline/assemble_character.py",
                           **({"copyright": credit} if credit else {})}
    size = model.save(out)
    absent = [n for n in CONTRACT if n not in clips]
    log(f"wrote {out}: {size / 1024:.0f} KB, {len(rig.names)} bones, clips {', '.join(order)}")
    if absent:
        log(f"WARNING contract clips missing: {', '.join(absent)}")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0], epilog=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mesh", type=Path, required=True)
    p.add_argument("--clips", type=Path, action="append", default=[])
    p.add_argument("--rename", action="append", default=[], metavar="OLD=NEW")
    p.add_argument("--only", help="comma-separated clip names (after renaming) to keep")
    p.add_argument("--keep-clips", action="store_true", help="also keep clips inside the mesh file")
    p.add_argument("--credit", help="text for the file's copyright field (default: keep what the mesh file says)")
    p.add_argument("--report", action="store_true", help="print loop, speed and sword measurements")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    out = assemble(a.mesh, a.clips, a.out, dict(r.split("=", 1) for r in a.rename),
                   a.only.split(",") if a.only else None, a.keep_clips, credit=a.credit)
    if a.report:
        print(json.dumps(measure._round(measure.report(out)), indent=1))


if __name__ == "__main__":
    main()

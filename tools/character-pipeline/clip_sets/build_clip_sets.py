"""Builds the three animation sets of the third-person game: skeleton + clips, no mesh.

    python build_clip_sets.py [--rig ../rigs/canonical_ual.json] [--out DIR] [--only clips_codegen]   default folder: this one

  clips_default.glb   the set to ship: per clip the better of the two sources (table SETS below)
  clips_library.glb   everything from the CC0 Quaternius library (library_clips.py)
  clips_codegen.glb   everything written as code (../anim_codegen/motion.py)
Each has a .json with length, loop flag, origin, ground speed, attack markers, blade heights and blend times.
Put a set on a character with  ../assemble_character.py --mesh X.glb --clips clip_sets/clips_default.glb --out Y.glb

Offline, no Blender, no randomness: the same input gives the same bytes.
"""
import argparse
import functools
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
PIPE = HERE.parent
sys.path[:0] = [str(PIPE), str(PIPE / "anim_codegen"), str(PIPE / "qa"), str(HERE)]
from charlib import gltf_io as g, measure, transfer  # noqa: E402
import anim_metrics  # noqa: E402
import build_clips_codegen as codegen  # noqa: E402
import glblib  # noqa: E402
import library_clips  # noqa: E402
import rig_cache  # noqa: E402

# ----------------------------------------------------------------------------------------------------------------------
# WHICH CLIP COMES FROM WHERE.  To change a set, edit one line: "code", or "library", or "library:<its name there>".
# One-shots written as code start and end in the first pose of that set's own `idle`, wherever that idle comes from.
SETS = {
    "clips_default": {
        "idle": "library",
        "walk": "code",
        "run": "code",
        "sprint": "library:run",        # Jog_Fwd_Loop, 5.9 m/s
        "jump_start": "library",
        "fall": "library",
        "land": "library",
        "attack_1": "code",
        "attack_2": "code",
        "sword_idle": "library",
    },
    "clips_library": {
        "idle": "library",
        "walk": "library",
        "run": "library",               # Jog_Fwd_Loop
        "sprint": "library",
        "jump_start": "library",
        "fall": "library",
        "land": "library",
        "attack_1": "library",
        "sword_idle": "library",        # no attack_2: the only candidate was made for a character that travels forward
    },
    "clips_codegen": {name: "code" for name in
                      ("idle", "walk", "run", "sprint", "jump_start", "fall", "land", "attack_1", "attack_2")},
}
# Recommended cross-fades into each clip, seconds.  Gaits should blend by speed with a shared phase instead (all of them have the
# left foot landing at phase 0).
BLEND_IN = {"idle": .20, "walk": .20, "run": .20, "sprint": .20, "jump_start": .06, "fall": .10, "land": .05, "attack_1": .08,
            "attack_2": .05, "sword_idle": .25}
GAITS = ("walk", "run", "sprint")
LIBRARY_ATTACK = {"recover_s": .60}    # chosen by eye; the hit window is measured from the blade
# ----------------------------------------------------------------------------------------------------------------------


def hit_window(rig, clip):
    """Frames around the fastest one in which the blade tip is faster than 15 m/s and moves with an edge leading."""
    speed, _, edge = measure.swing(rig, clip)
    good = (speed > 15) & (np.abs(edge) > .4)
    first = last = int(np.where(good, speed, 0).argmax())
    while good[first - 1]:
        first -= 1
    while good[last + 1]:
        last += 1
    return first / clip.fps, last / clip.fps, speed


def describe(rig, clip, origin, note, markers):
    row = {"length_s": round(clip.length, 4), "loop": clip.loop, "origin": origin, "blend_in_s": BLEND_IN[clip.name]}
    if note:
        row["note"] = note
    if clip.name.startswith("attack"):
        speed = measure.swing(rig, clip)[0]
        if markers:
            row.update({k + "_s": round(v, 4) for k, v in markers.items()})
        else:
            first, last, _ = hit_window(rig, clip)
            row.update(windup_end_s=round(first - 1 / clip.fps, 4), hit_start_s=round(first, 4), hit_end_s=round(last, 4),
                       end_s=round(clip.length, 4), **LIBRARY_ATTACK)
        row["peak_tip_speed_mps"] = round(float(speed.max()), 1)
    elif markers:
        row.update({k + "_s": round(v, 4) for k, v in markers.items()})
    return row


def ground_speeds(path):
    """The speed at which the planted foot stands still, measured exactly as qa/anim_metrics.py does."""
    glb = glblib.Glb(path)
    soles = anim_metrics.sole_points(glb, anim_metrics.find_body(glb))
    out = {}
    for name in GAITS:
        if name in glb.clips:
            times, _ = glb.clips[name].frame_times()
            world = glb.global_matrices(*glb.clips[name].sample(times))
            out[name] = round(float(anim_metrics.gait(world, soles, times[1] - times[0], None, True)["natural_speed"]), 3)
    return out


def build(name, table, rig, library, out):
    """library = function that returns (its Rig, clips, origins, notes); only called when the table asks for a library clip."""
    skeleton = rig_cache.skeleton_gltf(rig)
    skeleton.data["asset"]["generator"] = "3d-game-demos character-pipeline/clip_sets/build_clip_sets.py"
    target = g.Rig.from_gltf(skeleton)
    clips, rows = {}, {}
    for clip_name, source in table.items():
        if source.startswith("library"):
            lib_rig, lib_clips, lib_origin, lib_notes = library()
            theirs = source.partition(":")[2] or clip_name
            clip = transfer.transfer_clip(lib_clips[theirs], lib_rig, target)[0]
            clip.name, clips[clip_name] = clip_name, clip
            rows[clip_name] = (lib_origin[theirs], lib_notes.get(theirs), None)
    wanted = [n for n, source in table.items() if source == "code"]
    foreign = clips.get("idle")
    if wanted:
        made = codegen.build(rig, wanted, idle=foreign)
        for clip, plan in zip(made[2], made[3]):
            note = "starts and / or ends in the first pose of this set's idle" if foreign is not None and not clip.loop else None
            clips[clip.name], rows[clip.name] = clip, ("code", note, plan.markers)
    for clip_name in table:
        g.write_clip(skeleton, clips[clip_name])
    path = out / f"{name}.glb"
    size = skeleton.save(path)
    sheet = {n: describe(target, clips[n], *rows[n]) for n in table}
    for gait, speed in ground_speeds(path).items():
        sheet[gait]["ground_speed_mps"] = speed
        sheet[gait]["left_foot_lands_at_phase"] = 0.0
    doc = {"file": path.name, "fps": 30, "clips": sheet,
           "blade": {"guard_y_m": measure.BLADE[0], "tip_y_m": measure.BLADE[1], "bone": "weapon_r", "axis": "+Y"}}
    path.with_suffix(".json").write_text(json.dumps(doc, indent=1) + "\n")
    print(f"{path.name}: {size / 1024:.0f} KB")
    for n, r in sheet.items():
        print(f"  {n:<11} {r['length_s']:.3f} s  {r['origin']:<24}"
              + (f" {r['ground_speed_mps']:.2f} m/s" if "ground_speed_mps" in r else "")
              + (f" hit {r['hit_start_s']:.3f}-{r['hit_end_s']:.3f} s, tip {r['peak_tip_speed_mps']} m/s" if "hit_start_s" in r else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rig", type=Path, default=rig_cache.DEFAULT_RIG)
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--only", help="comma-separated set names")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    # read on demand: clips_codegen on our own rig table must not open any third-party file
    rig, library = rig_cache.load_rig(a.rig), functools.cache(library_clips.build)
    for name, table in SETS.items():
        if not a.only or name in a.only.split(","):
            build(name, table, rig, library, a.out)


if __name__ == "__main__":
    main()

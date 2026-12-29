"""The five shipped characters: what each is made of, and the facts file the game reads (characters.json).

Used by build_all.py. Every number in characters.json is measured on the shipped file itself or copied from the clip set that is
inside it; nothing is typed in by hand except the texts below and the two moments marked "by eye".
"""

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "qa"))
import anim_metrics  # noqa: E402
import glblib  # noqa: E402

UAL = "Quaternius, Universal Animation Library, CC0 1.0"
# file (relative to assets/character/) -> facts.  `clips` = clip set inside; `credit` goes into the file's copyright field.
CHARACTERS = {
    "warrior.glb": dict(
        display_name="Knight (built by code)", route="a_codegen", clips="clips_default",
        made_by="Body, armour, textures, walk, jog, attacks: AI agents. Skeleton, idle, sprint, jump: Quaternius (CC0).",
        credit=f"Mesh, skin weights, textures, clips walk/run/attack_1/attack_2: AI agents (code). Skeleton and other clips: {UAL}"),
    "alternates/warrior_agentmade.glb": dict(
        display_name="Knight, 100% agent-made", route="a_codegen on rigs/agent_rig.json", clips="clips_codegen",
        made_by="Body, armour, textures, skeleton and every movement: AI agents. No third-party file is used.",
        credit="Mesh, skin weights, textures, skeleton table and all clips: AI agents (code)"),
    "alternates/warrior_manatarms.glb": dict(
        display_name="Man-at-arms (MakeHuman body, coded armour)", route="b_mpfb", clips="clips_default",
        made_by="Armour, clothes, beard: AI agents. Head and hands: MakeHuman (CC0). Moves like the default knight.",
        credit=f"Armour, clothes, gear textures, clips walk/run/attack_1/attack_2: AI agents (code). Head, hands, eyes, face texture: "
               f"MakeHuman, CC0 1.0. Skeleton and other clips: {UAL}"),
    "alternates/warrior_ranger.glb": dict(
        display_name="Ranger (Quaternius library, CC0)", route="c_library", clips="clips_library",
        made_by="Model and all movement: Quaternius (CC0). Converted, dyed and trimmed by AI agents.", credit=None),
    "alternates/warrior_kaykit.glb": dict(
        display_name="KayKit knight (CC0 library)", route="c_library", clips=None, sword_file="alternates/sword_kaykit.glb",
        made_by="Model, sword and all movement: KayKit by Kay Lousberg (CC0). Converted by AI agents.", credit=None),
}
GAITS = ("walk", "run", "sprint")
MARKERS = ("windup_end_s", "hit_start_s", "hit_end_s", "chain_s", "recover_s", "end_s")

# The KayKit file brings its own clips, so there is no clip-set table to read.
KAYKIT_ORIGINS = {"idle": "Idle", "walk": "Walking_B", "run": "Running_A", "jump_start": "Jump_Start", "fall": "Jump_Idle",
                  "land": "Jump_Land", "attack_1": "1H_Melee_Attack_Slice_Diagonal", "attack_2": "1H_Melee_Attack_Chop"}
KAYKIT_BLADE = {"guard_y_m": 0.19, "tip_y_m": 0.88}         # top of the crossguard and tip of sword_kaykit.glb
KAYKIT_BY_EYE = {"attack_1": {"chain_s": 0.55, "recover_s": 0.667}, "attack_2": {"recover_s": 0.8}}
LEAST_HIT_WINDOW_S = 0.10


def on_key(seconds):
    """A marker rounded to 0.1 ms, put back on its 30 fps key: 0.4667 is 0.03 ms behind the key and could cost a game one step."""
    key = round(seconds * 30) / 30
    return round(key, 5) if abs(seconds - key) < 1e-4 else seconds


def hit_window(glb, clip, tip_y):
    """Seconds around the fastest frame in which the blade tip moves at more than half its top speed; at least 0.1 s long."""
    times, _ = glb.clips[clip].frame_times()
    grip = glb.global_matrices(*glb.clips[clip].sample(times))[:, glb.index["weapon_r"]]
    speed = np.linalg.norm(np.diff((grip @ np.array([0, tip_y, 0, 1.0]))[:, :3], axis=0), axis=1)
    first = last = int(speed.argmax())
    while first > 0 and speed[first - 1] > speed.max() / 2:
        first -= 1
    while last < len(speed) - 1 and speed[last + 1] > speed.max() / 2:
        last += 1
    start, end = times[first], times[last + 1]
    grow = max(0.0, LEAST_HIT_WINDOW_S - (end - start)) / 2
    return round(float(start - grow), 3), round(float(end + grow), 3)


def height(glb):
    """Highest vertex of the rest pose."""
    world = glb.global_matrices()
    return max(float(glb.vertices(n, s, p, world)[:, 1].max()) for n, s, _, p in glb.primitives())


def triangles(glb):
    return sum(glb.doc["accessors"][p["indices"]]["count"] // 3 for _, _, _, p in glb.primitives())


def ground_speeds(glb):
    """No-slide speed of each gait on this file's own soles, as qa/anim_metrics.py reports it."""
    soles = anim_metrics.sole_points(glb, anim_metrics.find_body(glb))
    out = {}
    for name in GAITS:
        if name in glb.clips:
            times, _ = glb.clips[name].frame_times()
            world = glb.global_matrices(*glb.clips[name].sample(times))
            out[name] = round(anim_metrics.gait(world, soles, times[1] - times[0], None, True)["natural_speed"], 2)
    return out


def facts(path, spec, sheet):
    """One entry of characters.json. sheet: the .json beside the clip set, or None."""
    glb = glblib.Glb(path)
    if sheet:
        origins = {n: row["origin"] for n, row in sheet["clips"].items()}
        attacks = {n: {k: on_key(row[k]) for k in MARKERS if k in row} for n, row in sheet["clips"].items() if n.startswith("attack")}
        blade = {k: sheet["blade"][k] for k in ("guard_y_m", "tip_y_m")}
        blend = {n: row["blend_in_s"] for n, row in sheet["clips"].items()}
    else:
        origins, blade, blend = {n: "library:" + s for n, s in KAYKIT_ORIGINS.items()}, KAYKIT_BLADE, None
        attacks = {}
        for n, by_eye in KAYKIT_BY_EYE.items():
            start, end = hit_window(glb, n, blade["tip_y_m"])
            attacks[n] = {"hit_start_s": start, "hit_end_s": end, **by_eye, "end_s": round(glb.clips[n].length, 3)}
    if set(origins) != set(glb.clips):
        raise SystemExit(f"{path}: the file has {sorted(glb.clips)}, its clip table {sorted(origins)}")
    entry = {k: spec[k] for k in ("display_name", "route", "made_by")}
    entry.update(height_m=round(height(glb), 3), ground_speed_mps=ground_speeds(glb), attacks=attacks, blade=blade)
    if "sword_file" in spec:
        entry["sword_file"] = spec["sword_file"]
    entry.update(clip_origins=origins, clip_lengths_s={n: round(c.length, 4) for n, c in glb.clips.items()})
    if blend:
        entry["blend_in_s"] = blend
    entry.update(triangles=triangles(glb), bones=len(glb.joints()))
    return entry


def write(folder, sheets, out):
    """characters.json for the files in `folder`. sheets: {clip set name: its parsed .json}."""
    doc = {"version": 1, "about": "Written by tools/character-pipeline/build_all.py. Speeds are measured on each file: the ground speed at "
           "which its feet do not slide. MANIFEST.md explains the rest.",
           "blade": {"guard_y_m": 0.07, "tip_y_m": 0.83},
           "characters": {file: facts(folder / file, spec, sheets.get(spec["clips"])) for file, spec in CHARACTERS.items()}}
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    return doc

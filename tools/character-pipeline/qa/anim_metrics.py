#!/usr/bin/env python3
"""Measures the animation clips of a character .glb with forward kinematics in numpy (no Blender, no engine).

    python3 anim_metrics.py warrior.glb [--speeds walk=1.4,run=4.5] [--json out.json]
    python3 anim_metrics.py Knight.glb --map idle=Idle,walk=Walking_A,run=Running_A

Reports loop wrap error, natural ground speed and foot slide, ground contact, single-frame pops and the
jumps between clips that the game blends. README.md says how to read the numbers. Exit code 1 on FAIL.
"""

import argparse
import json
import sys

import numpy as np

import glblib
from glblib import Glb, GlbError, Report, names

STANCE_HEIGHT = 0.03        # a sole point this close to the ground counts as "down" (m)
LOOP_RATIO = (0.5, 1.5)     # wrap step / ordinary step of the same joint: warn, fail
LOOP_CM = (0.5, 2.0)        # smaller wraps are invisible whatever the ratio: warn, fail
SLIDE_CM = (3.0, 8.0)       # drift per stance at the stated speed: warn, fail
SINK_CM = (2.0, 5.0)        # sole below the ground: warn, fail
POP_DEGREES = (20.0, 60.0)  # a one-frame jump counts as a pop when it turns this far (warn, fail) ...
POP_FACTOR = 3.0            # ... and is this many times the step before and after
FINGERS = ("f_", "thumb", "index", "middle", "ring", "pinky")
SEAMS = [("jump_start", "fall"), ("fall", "land"), ("land", "idle"), ("attack_1", "idle"), ("attack_2", "idle")]
# Joint names on the canonical rig, then words that find the same joint on other rigs.
BODY = {"hips": ("DEF-hips", ["hips", "pelvis"]), "head": ("DEF-head", ["head"]),
        "foot_l": ("DEF-foot.L", ["foot.l", "foot_l", "leftfoot"]), "foot_r": ("DEF-foot.R", ["foot.r", "foot_r", "rightfoot"]),
        "toe_l": ("DEF-toe.L", ["toes.l", "toe.l", "ball_l", "toe_l", "lefttoe"]),
        "toe_r": ("DEF-toe.R", ["toes.r", "toe.r", "ball_r", "toe_r", "righttoe"]),
        "hand_l": ("DEF-hand.L", ["hand.l", "hand_l", "lefthand"]), "hand_r": ("DEF-hand.R", ["hand.r", "hand_r", "righthand"])}


def find_body(glb):
    """{role: node index} for the joints the measurements need."""
    joints = glb.joints() or list(range(len(glb.nodes)))
    out = {}
    for role, (name, words) in BODY.items():
        if name in glb.index:
            out[role] = glb.index[name]
            continue
        for word in words:
            found = [j for j in joints if glb.names[j].lower() == word]
            found = found or [j for j in joints if glb.names[j].lower().endswith(word) and "ik" not in glb.names[j].lower()]
            if found:
                out[role] = found[0]
                break
    return out


def is_finger(name):
    return any(w in name.lower() for w in FINGERS)


def sole_points(glb, body):
    """Per foot: [(joint, point in joint space)] of the underside of the foot in the rest pose.

    Taken from the mesh (lowest vertices of the foot, bound to the joint that moves them most). A file without
    a mesh gets three guessed points: heel, ball and toe tip (proportions of the Quaternius mannequin).
    """
    world = glb.global_matrices()
    out = {}
    cloud, owner = [], []
    for node, skin, _, primitive in glb.primitives():
        if skin is not None and "JOINTS_0" in primitive["attributes"]:
            cloud.append(glb.vertices(node, skin, primitive, world))
            weights = glb.accessor(primitive["attributes"]["WEIGHTS_0"])
            joints = glb.accessor(primitive["attributes"]["JOINTS_0"])
            strongest = joints[np.arange(len(joints)), weights.argmax(1)]
            owner.append(np.array(glb.doc["skins"][skin]["joints"])[strongest])
    cloud, owner = (np.concatenate(cloud), np.concatenate(owner)) if cloud else (np.zeros((0, 3)), np.zeros(0, int))
    for side in "lr":
        foot, toe = body.get(f"foot_{side}"), body.get(f"toe_{side}")
        if foot is None or toe is None:
            continue
        ankle, ball = world[foot, :3, 3], world[toe, :3, 3]
        mine = np.nonzero((owner == foot) | (owner == toe))[0]
        if len(mine) >= 8:
            sole = mine[cloud[mine, 1] < cloud[mine, 1].min() + 0.015]
            # The outline is enough: the extreme points in 16 directions, plus the lowest vertex.
            angle = np.arange(16) * np.pi / 8
            keep = {int(sole[(cloud[sole, 0] * np.cos(a) + cloud[sole, 2] * np.sin(a)).argmax()]) for a in angle}
            keep.add(int(mine[cloud[mine, 1].argmin()]))
            out[side] = [(int(owner[v]), np.linalg.inv(world[owner[v]]) @ np.append(cloud[v], 1.0)) for v in sorted(keep)]
            continue
        length = ball[2] - ankle[2]
        points = [(foot, [ankle[0], 0.01, ankle[2] - 0.4 * length]), (foot, [ball[0], 0, ball[2]]),
                  (toe, [ball[0], 0.01, ball[2] + 0.6 * length])]
        out[side] = [(j, np.linalg.inv(world[j]) @ np.append(p, 1.0)) for j, p in points]
    return out


def loop_error(world, local_r, joints, glb):
    """Pose step from the last frame back to the first, against the ordinary frame-to-frame steps."""
    p = world[:, joints][..., :3, 3]
    steps = np.linalg.norm(np.diff(p, axis=0), axis=2)
    wrap = np.linalg.norm(p[0] - p[-1], axis=1)
    typical = np.median(steps, axis=0)
    # The worst joint is the one that jumps furthest beyond its own usual step; tiny wraps do not count.
    ratios = np.where(wrap > LOOP_CM[0] / 100, wrap / np.maximum(typical, 1e-3), 0)
    k = int(ratios.argmax()) if ratios.max() > 0 else int(wrap.argmax())
    ordinary = float(np.median(steps.max(1)))
    turn = glblib.quat_angle(local_r[0, joints], local_r[-1, joints])
    # What the eye notices at the seam is a jump in velocity: compare the step before it with the step after it.
    seam = np.linalg.norm((p[1] - p[0]) - (p[-1] - p[-2]), axis=1).max()
    inside = np.linalg.norm(np.diff(p, n=2, axis=0), axis=2).max(1)
    held = steps[-1].max() < 0.15 * ordinary and ordinary > 1e-3 and steps[-1].max() < 0.15 * steps[-2].max()
    return {"wrap_cm": 100 * float(wrap[k]), "worst_joint": glb.names[joints[k]], "wrap_degrees": float(turn.max()),
            "ordinary_step_cm": 100 * float(typical[k]), "ratio": float(wrap[k] / max(typical[k], 1e-3)),
            "velocity_jump_ratio": float(seam / max(np.percentile(inside, 95), 1e-5)), "last_frame_held": bool(held)}


def contact_track(world, points):
    """Lowest sole point per frame: (height, forward step to the next frame, side step), steps of that same point."""
    p = np.stack([(world[:, j] @ q)[:, :3] for j, q in points], 1)     # [frame, point, 3]
    lowest = p[:, :, 1].argmin(1)
    frames = np.arange(len(p) - 1)
    # The point that carries the weight between frames i and i+1 is the one that is lowest on average.
    carrier = (p[:-1, :, 1] + p[1:, :, 1]).argmin(1)
    step = p[frames + 1, carrier] - p[frames, carrier]
    return p[np.arange(len(p)), lowest, 1], step[:, 2], step[:, 0]


def runs(mask, wrap):
    """[(start, length)] of the True stretches; with `wrap` a stretch may continue over the end."""
    n = len(mask)
    if mask.all():
        return [(0, n)]
    if not mask.any():
        return []
    first = int(np.argmin(mask)) if wrap else 0
    out, start = [], None
    for i in range(first, first + n + 1):
        on = i < first + n and mask[i % n]
        if on and start is None:
            start = i
        elif not on and start is not None:
            out.append((start % n, i - start))
            start = None
    return out


def gait(world, soles, dt, speed, looping):
    """Stance phases, natural ground speed and slide at `speed` (default: the natural speed)."""
    feet, pooled = {}, []
    for side, points in soles.items():
        height, forward, sideways = contact_track(world, points)
        # Heels that sink into the floor must not hide the flat-foot frames: the ground is y = 0, or higher
        # only when the whole clip floats.
        ground = max(0.0, float(np.percentile(height, 5)))
        down = (height[:-1] < ground + STANCE_HEIGHT) & (height[1:] < ground + STANCE_HEIGHT)
        feet[side] = {"height": height, "forward": forward, "side": sideways, "down": down}
        pooled.append(-forward[down & (forward < 0)] / dt)
    pooled = np.concatenate(pooled) if pooled else np.zeros(0)
    if len(pooled) < 2:
        return None
    # A planted foot moves back at one constant speed, a landing or swinging one at any speed. So take the most
    # common speed (peak of a kernel density), not the average, and then the mean of the frames around it.
    density = np.exp(-((pooled[:, None] - pooled[None]) / (0.1 * np.median(pooled) + 0.02)) ** 2).sum(1)
    natural = pooled[int(density.argmax())]
    natural = float(np.mean(pooled[np.abs(pooled - natural) < 0.15 * natural + 0.02]))
    used = natural if speed is None else speed
    stances = []
    for side, foot in feet.items():
        planted = foot["down"] & (np.abs(-foot["forward"] / dt - natural) < 0.75 * natural)
        for start, count in runs(planted, looping):
            if count < 2:
                continue
            i = np.arange(start, start + count) % len(planted)
            # The stance runs from the first to the last frame at about full speed; what comes before and after is
            # the foot landing or lifting off, not sliding.
            steady = np.nonzero(np.abs(-foot["forward"][i] / dt - natural) < 0.25 * natural)[0]
            if len(steady) < 2:
                continue
            i, start, count = i[steady[0]:steady[-1] + 1], int(i[steady[0]]), int(steady[-1] - steady[0] + 1)
            slip = foot["forward"][i] + used * dt
            stances.append({"foot": side, "start_s": round(start * dt, 3), "length_s": round(count * dt, 3),
                            "drift_cm": 100 * float(slip.sum()), "path_cm": 100 * float(np.abs(slip).sum()),
                            "side_cm": 100 * float(foot["side"][i].sum()),
                            "float_cm": 100 * float(foot["height"][i].max()), "sink_cm": 100 * float(-foot["height"][i].min())})
    return {"natural_speed": natural, "stated_speed": speed, "stances": stances,
            "planted_share": float(np.mean([f["down"].mean() for f in feet.values()]))}


def pops(local_r, joints, glb, fps, looping):
    """Fastest joint rotation, and joints that jump for a single frame."""
    if len(local_r) < 4:
        return 0.0, "", []
    step = glblib.quat_angle(local_r[1:, joints], local_r[:-1, joints])
    fastest = np.unravel_index(int(step.argmax()), step.shape)
    before = np.vstack([step[-1:] if looping else step[1:2], step[:-1]])
    after = np.vstack([step[1:], step[:1] if looping else step[-2:-1]])
    # A step is a pop when both neighbours are much smaller; a one-frame spike makes two large steps in a row.
    single = (step > POP_DEGREES[0]) & (step > POP_FACTOR * np.maximum(before, after))
    skip = glblib.quat_angle(local_r[2:, joints], local_r[:-2, joints])
    spike = np.zeros_like(single)
    big = np.minimum(step[:-1], step[1:])
    spike[:-1] = (big > POP_DEGREES[0]) & (skip < big / POP_FACTOR)
    # Parents lead: report each frame once, by the joint that turns most.
    found = []
    for frame in np.nonzero((single | spike).any(1))[0]:
        k = int(np.where((single | spike)[frame], step[frame], 0).argmax())
        found.append({"time_s": round((frame + 1) / fps, 3), "joint": glb.names[joints[k]], "degrees": round(float(step[frame, k]), 1)})
    return float(step.max() * fps), glb.names[joints[fastest[1]]], found


def mesh_lowest(glb, world, every):
    """Lowest vertex height of the skinned mesh over the sampled frames (every n-th), in metres; None without mesh."""
    parts = [(n, s, p) for n, s, _, p in glb.primitives() if s is not None]
    if not parts:
        return None
    return min(float(glb.vertices(n, s, p, world[f])[:, 1].min()) for f in range(0, len(world), every) for n, s, p in parts)


def pose_gap(glb, a, b, joints, hips):
    """Difference between two poses: worst and mean joint distance relative to the hips, plus the hips' own move."""
    joints = np.array([j for j in joints if not is_finger(glb.names[j])])
    pa, pb = a[joints, :3, 3], b[joints, :3, 3]
    ha, hb = (a[hips, :3, 3], b[hips, :3, 3]) if hips is not None else (0, 0)
    gap = np.linalg.norm((pa - ha) - (pb - hb), axis=1)
    k = int(gap.argmax())
    return {"worst_cm": 100 * float(gap[k]), "worst_joint": glb.names[joints[k]], "mean_cm": 100 * float(gap.mean()),
            "hips_cm": 100 * float(np.linalg.norm(np.asarray(ha) - hb))}


def measure(glb, options, report):
    body = find_body(glb)
    soles = sole_points(glb, body)
    # Fingers have their own noise and helper bones do not deform anything; everything else counts.
    joints = np.array([j for j in glb.joints() if not any(w in glb.names[j].lower() for w in ("ik", "control"))]
                      or range(len(glb.nodes)))
    if len(soles) < 2:
        report.add("WARN", "rig", "feet", f"no foot and toe joints found among {names(glb.names)}: no ground measurements")
    chosen = options.clips.split(",") if options.clips else [
        c for c in glb.clips if c in glblib.REQUIRED_CLIPS + glblib.OPTIONAL_CLIPS + glblib.LOOPING_CLIPS] or list(glb.clips)
    order = glblib.REQUIRED_CLIPS + glblib.OPTIONAL_CLIPS
    chosen.sort(key=lambda c: order.index(c) if c in order else 99)
    out, poses = {}, {}
    for name in chosen:
        if name not in glb.clips:
            report.add("FAIL", name, "clip exists", f"the file has {names(glb.clips)}")
            continue
        out[name], poses[name] = measure_clip(glb, glb.clips[name], options, report, body, soles, joints)
    seams = {}
    for first, second in SEAMS:
        if first in poses and second in poses:
            gap = pose_gap(glb, poses[first][-1], poses[second][0], joints, body.get("hips"))
            seams[f"{first}>{second}"] = gap
            report.check(gap["worst_cm"] < 40, "blends", f"{first} end to {second} start",
                         f"worst {gap['worst_cm']:.1f} cm ({gap['worst_joint']}), mean {gap['mean_cm']:.1f} cm, "
                         f"hips {gap['hips_cm']:.1f} cm", "WARN")
    return {"file": str(options.glb), "clips": out, "blends": seams}


def measure_clip(glb, clip, options, report, body, soles, joints):
    name = clip.name
    looping = name in options.loops or (not options.loops and (name in glblib.LOOPING_CLIPS or "loop" in name.lower()))
    times, fps = clip.frame_times()
    local = clip.sample(times)
    world = glb.global_matrices(*local)
    rate = fps or 30.0
    dt = times[1] - times[0]
    result = {"length_s": clip.length, "fps": fps, "frames": len(times), "loop": looping}
    report.add("INFO", name, "clip", f"{clip.length:.3f} s, {len(times)} frames at {fps:.0f} fps, {'loops' if looping else 'one-shot'}")

    if looping and len(times) > 3:
        e = result["loop_wrap"] = loop_error(world, local[1], joints, glb)
        level, hint = "PASS", ""
        if e["wrap_cm"] > LOOP_CM[1] and e["ratio"] > LOOP_RATIO[1]:
            level, hint = "FAIL", "; visible pop"
        elif e["wrap_cm"] > LOOP_CM[0] and e["ratio"] > LOOP_RATIO[0]:
            level, hint = "WARN", "; small pop, or the end frame (a copy of the first) is missing"
        report.add(level, name, "loop wrap", f"{e['wrap_cm']:.2f} cm at {e['worst_joint']}, {e['wrap_degrees']:.1f} deg; "
                   f"{e['ratio']:.2f} x an ordinary step ({e['ordinary_step_cm']:.2f} cm){hint}")
        if e["last_frame_held"]:
            report.add("WARN", name, "loop hitch", "the last frame repeats the one before it: the motion stops for a frame")
        elif e["velocity_jump_ratio"] > 2 and e["ordinary_step_cm"] > 0.2:
            report.add("WARN", name, "loop velocity", f"speed changes {e['velocity_jump_ratio']:.1f} x more at the seam than inside the clip")

    if len(soles) == 2 and len(times) > 3:
        lowest = np.min([contact_track(world, p)[0] for p in soles.values()], 0)
        result["sole_height_cm"] = {"lowest": 100 * float(lowest.min()), "highest": 100 * float(lowest.max())}
        moves = name in options.speeds or name in ("walk", "run", "sprint") or (
            looping and any(w in name.lower() for w in ("walk", "run", "jog", "sprint")))
        if moves:
            g = result["gait"] = gait(world, soles, dt, options.speeds.get(name), looping)
            report_gait(name, g, report)
        depth = -result["sole_height_cm"]["lowest"]
        airborne = name in ("fall", "jump_start")
        text = f"lowest sole point {-depth:+.1f} cm; the lower foot rises to {result['sole_height_cm']['highest']:.1f} cm"
        if airborne:
            report.add("INFO", name, "ground contact", text + " (airborne clip, not judged)")
        else:
            report.add("FAIL" if depth > SINK_CM[1] else "WARN" if depth > SINK_CM[0] else "PASS", name, "ground contact", text)
            if name in ("idle", "attack_1", "attack_2", "land") and lowest[-1] > 0.02:
                report.add("WARN", name, "feet on the ground at the end", f"soles are {lowest[-1] * 100:.1f} cm up")
    low = mesh_lowest(glb, world, max(1, len(times) // 12)) if not options.no_mesh else None
    if low is not None:
        result["mesh_lowest_cm"] = 100 * low

    speed, joint, found = pops(local[1], joints, glb, rate, looping)
    result.update({"max_joint_speed_deg_s": speed, "fastest_joint": joint, "pops": found})
    # Fingers may jump unseen; a body joint that jumps far is a defect.
    severe = any(p["degrees"] > POP_DEGREES[1] and not is_finger(p["joint"]) for p in found)
    report.check(not found, name, "no single-frame pops",
                 names([f"{p['joint']} jumps {p['degrees']} deg at {p['time_s']} s" for p in found], 4) if found
                 else f"fastest joint {joint} at {speed:.0f} deg/s", "FAIL" if severe else "WARN")
    if "hand_r" in body:
        travel = np.linalg.norm(np.diff(world[:, body["hand_r"], :3, 3], axis=0), axis=1) / dt
        k = int(travel.argmax())
        result["right_hand"] = {"peak_m_s": float(travel[k]), "peak_time_s": float(times[k] + dt / 2)}
        if name.startswith("attack"):
            report.add("INFO", name, "swing", f"right hand is fastest at {times[k] + dt / 2:.2f} s ({travel[k]:.1f} m/s)")
    return result, world


def report_gait(name, g, report):
    if not g or not g["stances"]:
        report.add("WARN", name, "foot slide", "no stance phase found: the feet never travel backwards on the ground")
        return
    stated = g["stated_speed"]
    used = g["natural_speed"] if stated is None else stated
    report.add("INFO", name, "natural speed", f"{g['natural_speed']:.2f} m/s (the ground speed at which the planted foot stands still)")
    worst = max(g["stances"], key=lambda s: abs(s["drift_cm"]))
    drift = abs(worst["drift_cm"])
    report.add("FAIL" if drift > SLIDE_CM[1] else "WARN" if drift > SLIDE_CM[0] else "PASS", name, "foot slide",
               f"at {used:.2f} m/s{'' if stated else ' (natural)'}: " + ", ".join(
                   f"{s['foot'].upper()} {s['drift_cm']:+.1f} cm in {s['length_s']:.2f} s" for s in g["stances"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("glb")
    parser.add_argument("--speeds", type=lambda t: glblib.parse_pairs(t, float), default={}, metavar="walk=1.4,run=4.5",
                        help="ground speeds (m/s) the game moves the character at; default: the natural speed")
    parser.add_argument("--map", type=glblib.parse_pairs, default={}, metavar="NEW=OLD,...")
    parser.add_argument("--clips", help="comma-separated clips to measure (default: the contract clips)")
    parser.add_argument("--loops", type=lambda t: t.split(","), default=[], help="clips that must loop (default: contract)")
    parser.add_argument("--no-mesh", action="store_true", help="skip the mesh ground check (faster)")
    parser.add_argument("--json")
    options = parser.parse_args()
    report = Report()
    try:
        glb = Glb(options.glb)
        glblib.rename_clips(glb, options.map)
        result = measure(glb, options, report)
    except (GlbError, OSError) as error:
        print(f"FAIL  {options.glb}: {error}")
        return 2
    print(options.glb)
    print(report.table())
    print("RESULT:", "FAIL" if report.count("FAIL") else "PASS", "-", report.summary())
    if options.json:
        with open(options.json, "w") as f:
            json.dump({"ok": not report.count("FAIL"), **result, "checks": report.rows}, f, indent=1)
    return 1 if report.count("FAIL") else 0


if __name__ == "__main__":
    sys.exit(main())

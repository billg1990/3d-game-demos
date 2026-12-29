"""Numeric checks on the sampled clips: cheap, and they catch choreography bugs that a contact sheet can hide."""
import math

from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import rifle_spec as S
from anim.rig import camera_from_root, matrix, outside_view

DURATION = {S.CLIP_IDLE: (3.0, 5.0), S.CLIP_FIRE: (0.25, 0.35), S.CLIP_RELOAD: (2.0, 2.5),
            "draw": (0.5, 0.6), "inspect": (3.0, 4.0)}
ASPECTS = (16 / 9, 16 / 10, 21 / 9)       # window shapes for which "off screen" has to hold
MIN_HIDDEN = 0.15                         # seconds the magazine must be off screen between old and new
SEAT_STROKE = (0.05, 0.12)                # seconds from the lips touching the well to the magazine hitting its stop
RELOAD_ORDER = ("mag_out", "mag_touch", "mag_in", "handle_pull", "handle_back", "charge", "bolt_home", "ready")
MAY_TOUCH = ((S.MAGAZINE, S.BODY), (S.MAGAZINE, S.TRIGGER), (S.MAGAZINE, S.BOLT), (S.BOLT, S.BODY), (S.CHARGING_HANDLE, S.BODY),
             (S.CHARGING_HANDLE, S.BOLT), (S.TRIGGER, S.BODY))      # the selector's hub sits inside its boss by design


def _degrees(rotation):
    return math.degrees(2 * math.acos(min(1.0, abs(rotation.w))))


def _at_rest(row, tolerance=1e-5):
    return all(offset.length <= tolerance and max(abs(turn.x), abs(turn.y), abs(turn.z)) <= tolerance
               for offset, turn in row.values())


def hidden_frames(rig, rows, node):
    """For every frame: is `node` completely off screen in the default first-person view, for all ASPECTS?"""
    camera = camera_from_root()
    result = []
    for row in rows:
        m = camera @ matrix(rig.rest[S.BODY] + row[S.BODY][0], row[S.BODY][1])
        if node != S.BODY:
            m = m @ matrix(rig.rest[node] + row[node][0], row[node][1])
        points = [m @ p for p in rig.points[node]]
        result.append(all(outside_view(points, aspect) for aspect in ASPECTS))
    return result


def longest_run(flags):
    best = run = 0
    for flag in flags:
        run = run + 1 if flag else 0
        best = max(best, run)
    return best


def check_clips(rig, clips, samples):
    """Returns (list of problems, dict of measured facts)."""
    problems, facts = [], {}

    def expect(condition, message):
        if not condition:
            problems.append(message)

    for clip in clips:
        rows, name = samples[clip.name], clip.name
        low, high = DURATION[name]
        expect(low <= clip.duration <= high, f"{name}: {clip.duration} s outside {low}-{high} s")
        expect(abs(clip.frames / S.FPS - clip.duration) < 1e-9, f"{name}: {clip.duration} s is not a whole number of frames")
        expect(all(0 <= t <= clip.duration for t in clip.events.values()), f"{name}: event outside the clip")
        expect(all(abs(t * S.FPS - round(t * S.FPS)) < 1e-6 for t in clip.events.values()), f"{name}: event between two frames")
        if clip.loop:
            gap = max((rows[0][n][0] - rows[-1][n][0]).length + (rows[0][n][1] - rows[-1][n][1]).magnitude for n in rows[0])
            expect(gap < 1e-5, f"{name}: loop does not close ({gap:.2g})")
        else:
            expect(_at_rest(rows[-1]), f"{name}: does not end at rest")
            expect(name == "draw" or _at_rest(rows[0]), f"{name}: does not start at rest")

        for frame, row in enumerate(rows):
            where = f"{name} @ {frame / S.FPS:.3f} s"
            offset, turn = row[S.MAGAZINE]
            travel = offset.dot(rig.mag_down)
            expect(travel > -1e-6, f"{where}: magazine {travel * 1000:.2f} mm above its seat")
            if travel < S.MAG_INSERT_DEPTH:
                lateral = (offset - rig.mag_down * travel).length
                expect(lateral < 0.001, f"{where}: magazine {lateral * 1000:.1f} mm off its axis inside the well")
                expect(_degrees(turn) < 1.0, f"{where}: magazine turned {_degrees(turn):.1f} deg inside the well")
            for node, limit in ((S.BOLT, S.BOLT_TRAVEL), (S.CHARGING_HANDLE, S.HANDLE_TRAVEL)):
                offset, turn = row[node]
                along = offset.dot(rig.back)
                expect(-1e-6 <= along <= limit + 1e-6, f"{where}: {node} travel {along * 1000:.2f} mm")
                expect((offset - rig.back * along).length < 1e-6 and _degrees(turn) < 1e-3, f"{where}: {node} leaves its slide")
            offset, turn = row[S.TRIGGER]
            pull = -math.degrees(2 * math.atan2(turn.x, turn.w))
            expect(offset.length < 1e-6 and -1e-3 <= pull <= S.TRIGGER_PULL_DEG + 1e-3, f"{where}: trigger at {pull:.2f} deg")

    by_name = {clip.name: clip for clip in clips}
    events = by_name[S.CLIP_RELOAD].events
    order = [events[k] for k in RELOAD_ORDER]
    if order != sorted(set(order)):
        return problems + [f"reload: events out of order {events}"], facts     # the checks below rely on the order
    stroke = events["mag_in"] - events["mag_touch"]
    expect(SEAT_STROKE[0] <= stroke <= SEAT_STROKE[1], f"reload: {stroke:.3f} s from mag_touch to mag_in")
    hidden = hidden_frames(rig, samples[S.CLIP_RELOAD], S.MAGAZINE)
    a, b = (round(events[k] * S.FPS) for k in ("mag_out", "mag_in"))
    gone = longest_run(hidden[a:b]) / S.FPS
    facts["reload_magazine_off_screen_s"] = round(gone, 3)
    expect(gone >= MIN_HIDDEN, f"reload: magazine off screen for only {gone:.3f} s between old and new")
    # the jump from old to new happens inside one frame step: both of its frames have to be hidden
    centres = [row[S.MAGAZINE][0] for row in samples[S.CLIP_RELOAD]]
    jump = max(range(a, b), key=lambda i: (centres[i + 1] - centres[i]).length)
    expect(hidden[jump] and hidden[jump + 1], f"reload: magazine jumps in view at {jump / S.FPS:.3f} s")
    if "draw" in samples:
        for node in S.ANIMATED_NODES:
            expect(hidden_frames(rig, samples["draw"][:1], node)[0], f"draw: {node} is already visible on the first frame")
    facts["idle_body_mm"] = round(max(r[S.BODY][0].length for r in samples[S.CLIP_IDLE]) * 1000, 2)
    facts["fire_kick_mm"] = round(max(-r[S.BODY][0].y for r in samples[S.CLIP_FIRE]) * 1000, 1)
    facts["fire_rise_deg"] = round(max(_degrees(r[S.BODY][1]) for r in samples[S.CLIP_FIRE]), 2)
    return problems, facts


def check_clearances(nodes, samples):
    """Do moving parts cut into each other or into the body? Tested triangle by triangle on every frame.
    Returns a list of problems, one per clip and pair of parts.

    Only for the detailed model: the parts of the blockout are plain boxes without clearances."""
    meshes = {}
    for node in S.ANIMATED_NODES:
        mesh = nodes[node].data
        mesh.calc_loop_triangles()
        meshes[node] = [v.co.copy() for v in mesh.vertices], [tuple(t.vertices) for t in mesh.loop_triangles]

    def tree(node, m):
        points, triangles = meshes[node]
        return BVHTree.FromPolygons([m @ p for p in points], triangles)

    body, found = tree(S.BODY, Matrix()), {}
    for name, rows in samples.items():
        tested = None
        for frame, row in enumerate(rows):
            pose = [tuple(value) for node in S.ANIMATED_NODES[1:] for value in row[node]]
            if pose == tested:                      # only the whole weapon moved
                continue
            tested = pose
            trees = {node: tree(node, matrix(Vector(nodes[node].location) + row[node][0], row[node][1])) for node in S.ANIMATED_NODES[1:]}
            trees[S.BODY] = body
            for a, b in MAY_TOUCH:
                if trees[a].overlap(trees[b]):
                    found.setdefault((name, a, b), []).append(frame / S.FPS)
    return [f"{name}: {a} cuts into {b} at {times[0]:.3f} s ({len(times)} different poses)" for (name, a, b), times in found.items()]

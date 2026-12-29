"""Independent checks of a finished map folder. Exit code 1 when anything fails.

    python tools/forest-kit/forestgen/validate.py [shared/forest-kit | path/to/map.json] [--schema-only]

Everything is recomputed from the files a game would load, never from the generator's own state.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "forestgen"

import numpy as np
from PIL import Image
from scipy.ndimage import label
from scipy.spatial import cKDTree

from .mapio import _split, grid_sample, height_at, iter_instances, load_heights, load_map
from .walk import MAX_SLOPE, Walk

CAPS = {"trees inside": 650, "trees border": 350, "rock_a/b/c": 90, "rock_d/e": 220, "bush": 300, "fern_a": 600,
        "grass tufts": 9000, "flower_a": 700, "reed_a": 300, "log_a": 10, "stump_a": 12}


class Report:
    def __init__(self):
        self.failures, self.pending, self.lines, self.warnings = [], [], [], []

    def warn(self, bad, name, detail=""):
        """A weakness worth knowing that does not make the map invalid (the result line counts them)."""
        self.say(f"  {'WARN' if bad else 'ok  '} {name}" + (f": {detail}" if detail != "" else ""))
        if bad:
            self.warnings.append(name)
        return not bad

    def check(self, ok, name, detail=""):
        self.say(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f": {detail}" if detail != "" else ""))
        if not ok:
            self.failures.append(name)
        return ok

    def say(self, s):
        self.lines.append(s)
        print(s)


def finite(o):
    if isinstance(o, dict):
        return all(finite(v) for v in o.values())
    if isinstance(o, list):
        return all(finite(v) for v in o)
    return not isinstance(o, float) or math.isfinite(o)


def check_schema(m, folder, R, kit):
    R.say("schema")
    for k in ("version", "name", "world", "terrain", "water", "models", "instances", "gameplay", "environment", "views"):
        if k not in m:
            R.check(False, f"has '{k}'")
    R.check(m.get("version") == 1 and finite(m), "version 1, all numbers finite")
    t, w = m["terrain"], m["world"]
    need = {"terrain": ["samples", "height_file", "height_min_m", "height_max_m", "splat_file", "splat_channels", "base_layer", "layers"],
            "world": ["size_m", "playable_min", "playable_max", "chunk_size_m"], "water": ["level_m", "river", "appearance"],
            "gameplay": ["spawn", "targets", "landmarks", "paths"], "environment": ["sun", "ambient", "sky", "fog", "wind"]}
    miss = [f"{a}.{b}" for a, bs in need.items() for b in bs if b not in m[a]]
    R.check(not miss, "required fields", ", ".join(miss) or "all present")
    R.check(set(t["splat_channels"]) | {t["base_layer"]} == set(t["layers"]), "every splat layer is described")
    bad = [e["model"] for e in m["instances"] if e["model"] not in m["models"] or len(e["data"]) != 5 * e["count"]]
    R.check(not bad, "instances: known model, 5 numbers each", bad or f"{len(m['instances'])} entries")
    R.check(len({e["model"] for e in m["instances"]}) == len(m["instances"]), "one entry per model")
    bad = []
    for k, v in m["models"].items():
        ok = re.fullmatch(r"[a-z0-9_]+", k) and v["lods"] and len(v["lod_distances_m"]) == len(v["lods"]) - 1
        ok = ok and v["category"] in ("tree", "rock", "bush", "groundcover", "prop") and v["wind"] in ("tree", "plant", "none")
        ok = ok and {"file", "bounds", "colliders", "cull_distance_m", "cast_shadow"} <= set(v)
        bad += [] if ok else [k]
    R.check(not bad, "model entries well-formed", bad or len(m["models"]))
    cols = re.findall(r'"(#[^"]*)"', json.dumps(m))
    R.check(all(re.fullmatch(r"#[0-9a-f]{6}", c) for c in cols), "colours are #rrggbb", len(cols))
    d = np.array(m["environment"]["sun"]["direction"])
    R.check(abs(np.linalg.norm(d) - 1) < 1e-3, "sun direction is a unit vector", f"elevation {math.degrees(math.asin(d[1])):.1f} deg")
    # files
    n = t["samples"]
    p = folder / t["height_file"]
    R.check(p.exists() and p.stat().st_size == 2 * n * n, "height file length", f"{p.stat().st_size if p.exists() else 'missing'} bytes for {n} x {n}")
    im = Image.open(folder / t["splat_file"])
    a = np.asarray(im)
    R.check(im.mode == "RGB" and a.astype(int).sum(-1).max() <= 255, "splat map is RGB with R+G+B <= 255", f"{im.size}, max sum {a.astype(int).sum(-1).max()}")
    if "tint_file" in t:
        im = Image.open(folder / t["tint_file"])
        b = np.asarray(im)
        R.check(im.mode == "RGB" and 90 <= b.min() and b.max() <= 166, "tint map is RGB near mid-grey", f"{im.size}, {b.min()}..{b.max()}, mean {b.mean((0, 1)).round(1).tolist()}")
    if "height_preview" in t:
        im = Image.open(folder / t["height_preview"])
        raw = np.fromfile(p, "<u2").reshape(n, n)
        R.check(im.size == (n, n) and (np.asarray(im).astype(int) == raw).all(), "height PNG equals the .bin")
    refs = {v["file"] for v in m["models"].values()} | {f for l in t["layers"].values() for f in (l["albedo"], l["normal"])}
    refs |= {f for f in (m["water"].get("surface", {}).get("file"), m["water"]["appearance"].get("normal_map"), m["environment"]["sky"].get("texture")) if f}
    R.pending = sorted(f for f in refs if not (folder / f).exists() and not (kit / f).exists())
    R.say(f"  note referenced files: {len(refs) - len(R.pending)} present, {len(R.pending)} pending" + (" (" + ", ".join(R.pending) + ")" if R.pending else ""))


def river_distance(m):
    """Function (x, z) -> (distance outside the waterline, half width) using the map's river points."""
    p = np.array(m["water"]["river"]["points"], float)
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))])
    ss = np.arange(0, s[-1], 0.25)
    q = np.stack([np.interp(ss, s, p[:, k]) for k in range(3)], 1)
    ends = [q[0, :2] - q[8, :2], q[-1, :2] - q[-9, :2]]                    # extend straight beyond the world edge
    ext = [np.column_stack([q[i, :2] + e / np.linalg.norm(e) * np.arange(1, 25)[:, None] * 0.5, np.full(24, q[i, 2])]) for i, e in ((0, ends[0]), (-1, ends[1]))]
    q = np.concatenate([q, *ext])
    tree = cKDTree(q[:, :2])

    def at(x, z):
        d, i = tree.query(np.stack([np.ravel(x), np.ravel(z)], 1))
        return (d - q[i, 2]).reshape(np.shape(x)), q[i, 2].reshape(np.shape(x))
    return at


def path_distance(m):
    pts, half = [], []
    for p in m["gameplay"]["paths"]:
        a = np.array(p["points"], float)
        s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(a, axis=0).T))])
        ss = np.arange(0, s[-1], 0.2)
        pts.append(np.stack([np.interp(ss, s, a[:, 0]), np.interp(ss, s, a[:, 1])], 1))
    tree = cKDTree(np.concatenate(pts))
    return lambda x, z: tree.query(np.stack([np.ravel(x), np.ravel(z)], 1))[0], pts


def check_geometry(m, H, R):
    R.say("geometry")
    world = m["world"]["size_m"]
    cat = {k: v["category"] for k, v in m["models"].items()}
    river, (pathd, _) = river_distance(m), path_distance(m)
    lvl = m["water"]["level_m"]
    spawn = np.array(m["gameplay"]["spawn"]["position"])
    n = H.shape[0]
    gz, gx = np.gradient(H.astype(np.float64), world / (n - 1))
    slope = np.degrees(np.arctan(np.hypot(gx, gz)))
    worst, wet, on_trail, in_spawn, outside = 0.0, [], [], [], 0
    trunks = []
    for mid, r in iter_instances(m):
        outside += int((np.abs(r[:, [0, 2]]) > world / 2).any(1).sum())
        if mid.startswith("bridge"):
            continue
        g = height_at(H, m, r[:, 0], r[:, 2])
        worst = max(worst, float(np.abs(g - r[:, 1]).max()))
        if mid not in ("reed_a", "rock_d", "rock_e"):
            k = int((g < lvl).sum())
            wet += [f"{mid} x{k}"] if k else []
        d = pathd(r[:, 0], r[:, 2])
        need = 0.6 if cat[mid] == "groundcover" else 0.8 + (0.5 if cat[mid] == "tree" else 0.3)
        if cat[mid] == "tree":
            need = 1.5 + 0.3
            s = grid_sample(slope, world, r[:, 0], r[:, 2])
            R.check(s.max() <= 30 and (g >= lvl + 0.3).all(), f"{mid}: slope <= 30 deg, >= 0.3 m above water", f"max {s.max():.1f} deg, min {g.min() - lvl:.2f} m")
        stepping = mid == "rock_e"
        k = int((d < need).sum())
        if k and not (stepping and (river(r[d < need, 0], r[d < need, 2])[0] < 0).all()):
            on_trail.append(f"{mid} x{k}")
        rs = np.hypot(r[:, 0] - spawn[0], r[:, 2] - spawn[2])
        lim = 9.0 if cat[mid] == "tree" else 8.0
        if cat[mid] != "groundcover" and (rs < lim).any():
            in_spawn.append(f"{mid} at {rs.min():.1f} m")
        if cat[mid] == "tree":
            trunks += [(x, z, 0.0) for x, z in r[:, [0, 2]]]
        if mid in ("rock_a", "rock_b"):
            trunks += [(x, z, 1.0) for x, z in r[:, [0, 2]]]
    br = [r[0, [0, 2]] for k, r in iter_instances(m) if k.startswith("bridge")]
    if br:
        d = min(float(np.hypot(r[:, 0] - br[0][0], r[:, 2] - br[0][1]).min()) for k, r in iter_instances(m) if cat[k] == "tree")
        R.check(d >= 5 + 6 * 0.6, "trees keep away from the bridge", f"nearest trunk {d:.1f} m from its middle")
    R.check(worst <= 0.002, "instance y equals the ground height", f"worst {worst * 1000:.2f} mm")
    R.check(not wet, "nothing but reeds and small stones stands in water", wet)
    R.check(not on_trail, "trails are free of objects", on_trail)
    R.check(not in_spawn, "8 m around the spawn is clear (trees 9 m)", in_spawn)
    R.check(outside == 0, "all instances inside the world")
    t = np.array(trunks)
    pairs = cKDTree(t[:, :2]).query_pairs(2.4, output_type="ndarray") if len(t) else np.zeros((0, 2), int)
    pairs = [p for p in pairs if not (t[p[0], 2] and t[p[1], 2])]
    R.check(not pairs, "trunks >= 2.4 m from each other and from large boulders", len(pairs))
    a = np.arange(0, 360, 10) * math.pi / 180
    rr = np.arange(0, 8.1, 1)[:, None]
    X, Z = spawn[0] + np.cos(a) * rr, spawn[2] + np.sin(a) * rr
    g, s = height_at(H, m, X, Z), grid_sample(slope, world, X, Z)
    R.check(s.max() < 6 and g.min() > lvl + 0.5, "8 m around the spawn is flat and dry", f"mean slope {s.mean():.1f}, max {s.max():.1f} deg, {g.min() - lvl:.1f} m above water")
    return slope


def check_water(m, H, folder, R):
    R.say("water")
    world, lvl, n = m["world"]["size_m"], m["water"]["level_m"], H.shape[0]
    c = np.linspace(-world / 2, world / 2, n)
    X, Z = np.meshgrid(c, c)
    e, _ = river_distance(m)(X, Z)
    R.check(not ((H < lvl) & (e > 1.2)).any(), "ground is below the water only in the river", f"{int(((H < lvl) & (e > 1.2)).sum())} cells outside")
    far = H[e > 4.5]
    R.check(far.min() >= lvl + 0.3, "elsewhere at least 0.3 m above the water", f"min {far.min() - lvl:.2f} m")
    deep = float(lvl - H.min())
    R.check(0.8 <= deep <= 1.4, "river depth", f"{deep:.2f} m at the deepest point")
    s = m["water"].get("surface")
    if s and (folder / s["file"]).exists():
        P, UV, F = read_glb_mesh(folder / s["file"], s["node"])
        row = np.nonzero(UV[:, 0] <= 1e-6)[0]
        left = P[UV[:, 0] <= 1e-6]
        right = P[UV[:, 0] >= 1 - 1e-6]
        low = 1e9
        for side in (left, right):
            seg = np.hypot(*np.diff(side[:, [0, 2]], axis=0).T)
            ss = np.concatenate([[0], np.cumsum(seg)])
            q = np.arange(0, ss[-1], 1.0)
            x, z = np.interp(q, ss, side[:, 0]), np.interp(q, ss, side[:, 2])
            keep = (np.abs(x) <= world / 2) & (np.abs(z) <= world / 2)
            low = min(low, float((height_at(H, m, x[keep], z[keep]) - lvl).min()))
        R.check(low > 0.05, "both edges of the water ribbon are buried in the banks", f"at least {low:.2f} m below ground, {len(F)} triangles")
        up = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])[:, 1]
        R.check((up > 0).all() and len(row) > 2, "water ribbon triangles face up")


def read_glb_mesh(path, node):
    raw = Path(path).read_bytes()
    jl = int.from_bytes(raw[12:16], "little")
    doc = json.loads(raw[20:20 + jl])
    blob = raw[20 + jl + 8:]
    nd = next(x for x in doc["nodes"] if x["name"] == node)
    pr = doc["meshes"][nd["mesh"]]["primitives"][0]

    def acc(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        dt = {5126: "<f4", 5123: "<u2", 5125: "<u4"}[a["componentType"]]
        k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
        return np.frombuffer(blob, dt, a["count"] * k, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k)
    return acc(pr["attributes"]["POSITION"]), acc(pr["attributes"]["TEXCOORD_0"]), acc(pr["indices"]).reshape(-1, 3).astype(int)


def check_walk(m, H, R):
    R.say("walkability")
    W = Walk(m, H)
    sp = m["gameplay"]["spawn"]["position"]
    reach = W.fill((sp[0], sp[2]))
    dry = ~W.wet & ~W.collider
    share = (reach & dry).sum() / max(1, dry.sum())
    R.check(share >= 0.85, "share of the dry playable area that can be reached", f"{share * 100:.1f} %")
    lost = [l["name"] for l in m["gameplay"]["landmarks"] if not W.near(reach, l["position"][0], l["position"][2], 1.0)]
    R.check(not lost, "every landmark reachable", lost)
    lost = [k for k, t in enumerate(m["gameplay"]["targets"]) if not W.near(reach, t["position"][0], t["position"][2], 1.0)]
    R.check(not lost, "every target on reachable ground", lost or len(m["gameplay"]["targets"]))
    for p in m["gameplay"]["paths"]:
        bad = [q for q in p["points"] if not W.near(reach, q[0], q[1], 0.8)]
        R.check(not bad, f"trail '{p['name']}' walkable along its whole length", bad)
    blocked = W.walkable.copy()
    for l in m["gameplay"]["landmarks"]:
        if l["type"] in ("bridge", "ford"):
            blocked &= np.hypot(W.X - l["position"][0], W.Z - l["position"][2]) > l["radius_m"]
    blocked &= ~W.deck
    south = W.fill((sp[0], sp[2]), blocked)
    # the north bank: any landmark, trail or target that the spawn can only reach by a crossing
    pts = [l["position"] for l in m["gameplay"]["landmarks"] if l["name"] in ("north_glade", "outcrop")]
    R.check(bool(pts) and not any(W.near(south, p[0], p[2], 1.0) for p in pts), "without bridge and ford the north bank is cut off",
            f"{south.sum() / reach.sum() * 100:.0f} % of the reachable area is on the spawn side")
    # wade or fall in: with depth ignored, is every wet cell connected to land without a steep step?
    free = (W.slope <= MAX_SLOPE) & ~W.collider
    out = W.fill((sp[0], sp[2]), free | (W.deck & W.walkable))
    wet = W.wet & ~W.collider
    river, _ = label(W.wet)                                                # a bend that only touches the playable corner behind a crag does not count
    main = np.bincount(river[river > 0]).argmax()
    wet &= river == main
    trapped = wet & ~out
    near = np.zeros_like(wet)
    near[1:-1, 1:-1] = out[:-2, 1:-1] | out[2:, 1:-1] | out[1:-1, :-2] | out[1:-1, 2:]
    R.check((trapped & ~near).sum() <= 0.01 * wet.sum(), "a player who falls into the river can walk out", f"{int((trapped & ~near).sum())} of {int(wet.sum())} wet cells cut off by slopes > {MAX_SLOPE:.0f} deg")
    inner = np.maximum(np.abs(W.X), np.abs(W.Z)) < 74
    e, _ = river_distance(m)(W.X, W.Z)
    b = inner & (e > -9) & (e < 1.8) & ~W.deck
    br = next((l for l in m["gameplay"]["landmarks"] if l["type"] == "bridge"), None)
    R.say(f"  note river banks and bed (gorges excluded): 99th percentile {np.percentile(W.slope[b], 99):.1f} deg, max {W.slope[b].max():.1f} deg, share over 35 deg {(W.slope[b] > 35).mean() * 100:.2f} %")
    if br:
        inst = next(r[0] for k, r in iter_instances(m) if k.startswith("bridge"))
        L, worst = 6.0, 0.0
        ax = np.array([math.sin(inst[3]), math.cos(inst[3])])
        for s in (-1, 1):
            for al in np.arange(L, L + 2.01, 0.25):
                for la in np.arange(-1.0, 1.01, 0.25):
                    q = inst[[0, 2]] + ax * s * al + np.array([ax[1], -ax[0]]) * la
                    worst = max(worst, abs(float(height_at(H, m, *q)) - inst[1]))
        R.check(worst <= 0.03, "ground is flush with the deck for 2 m beyond both bridge ends", f"worst {worst * 100:.1f} cm; deck {inst[1] - m['water']['level_m']:.2f} m above the water")
    return W, reach


def check_targets(m, H, W, R):
    R.say("targets")
    _, paths = path_distance(m)
    P = np.concatenate(paths)[::5]
    sp = m["gameplay"]["spawn"]["position"]
    ring = [(sp[0] + r * math.sin(a), sp[2] + r * math.cos(a)) for r in (0, 3, 6, 8) for a in np.arange(12) * math.pi / 6]
    P = np.concatenate([np.array(ring), P])
    P = P[[W.near(W.walkable, x, z, 0.6) for x, z in P]]
    circ = np.array([(s[2], s[3], s[4] if s[1] == "circle" else max(s[4], s[5])) for s in W.solids if not s[0].startswith("bridge")])
    t = np.linspace(0, 1, 120)
    for k, tg in enumerate(m["gameplay"]["targets"]):
        x1, y1, z1 = tg["position"]
        good = []
        for (x0, z0) in P:
            d = math.hypot(x1 - x0, z1 - z0)
            if not 12 <= d <= 60:
                continue
            f = np.clip(((circ[:, 0] - x0) * (x1 - x0) + (circ[:, 1] - z0) * (z1 - z0)) / d ** 2, 0, 1)
            if (np.hypot(circ[:, 0] - x0 - f * (x1 - x0), circ[:, 1] - z0 - f * (z1 - z0)) < circ[:, 2] + 0.15).any():
                continue
            eye = float(height_at(H, m, x0, z0)) + 1.6
            line = eye + (y1 + 1.0 - eye) * t
            if (height_at(H, m, x0 + (x1 - x0) * t, z0 + (z1 - z0) * t)[:-2] < line[:-2] - 0.05).all():
                good.append(d)
        R.check(bool(good), f"target {k} at ({x1:.0f}, {z1:.0f}) has a clear sightline", f"{math.hypot(x1 - sp[0], z1 - sp[2]):.0f} m from the spawn; {len(good)} firing spots in the clearing or on trails, {min(good):.0f}-{max(good):.0f} m away" if good else "")
    far = sorted(math.hypot(t["position"][0] - sp[0], t["position"][2] - sp[2]) for t in m["gameplay"]["targets"])
    R.check(15 <= far[0] and far[-1] <= 60, "targets are 15-60 m from the spawn", ", ".join(f"{d:.0f}" for d in far))
    # range targets: seen from the spawn POINT, in front of the player, turned to face it; and room around every target
    face = m["gameplay"]["spawn"]["yaw"]
    body = []                                              # x, z, radius of everything that would stand in the way of a 1 m target
    low = []                                               # the same for things without colliders that hide a target: x, z, radius, height
    for mid, r in iter_instances(m):
        c = m["models"][mid]
        if mid.startswith("bridge") or c["category"] == "groundcover":
            if mid in ("grass_tuft_b", "reed_a"):
                low += [(a[0], a[2], 0.3 * a[4], c["bounds"]["height_m"] * a[4]) for a in r]
            continue
        cyl = [s["radius"] for s in c["colliders"] if s["type"] == "cylinder"]
        rad = cyl[0] if c["category"] == "tree" and cyl else c["bounds"]["radius_m"]
        body += [(a[0], a[2], rad * a[4]) for a in r]
        if c["category"] == "bush" or "pine" in mid:
            low += [(a[0], a[2], (0.75 if c["category"] == "bush" else 0.85) * c["bounds"]["radius_m"] * a[4], 9.0) for a in r]
    body, low = np.array(body), np.array(low)
    seen, tt = [], np.linspace(0, 1, 200)
    for k, tg in enumerate(m["gameplay"]["targets"]):
        x1, y1, z1 = tg["position"]
        gap = float((np.hypot(body[:, 0] - x1, body[:, 1] - z1) - body[:, 2]).min())
        R.check(gap >= 1.0, f"target {k}: 1 m of room to the nearest trunk, rock, bush or log", f"{gap:.2f} m")
        e = 0.5
        sl = math.degrees(math.atan(math.hypot(float(height_at(H, m, x1 + e, z1) - height_at(H, m, x1 - e, z1)), float(height_at(H, m, x1, z1 + e) - height_at(H, m, x1, z1 - e)))))
        R.check(sl <= 15.0, f"target {k}: ground not steep", f"{sl:.1f} deg")
        if not tg.get("visible_from_spawn"):
            continue
        dx, dz = x1 - sp[0], z1 - sp[2]
        d = math.hypot(dx, dz)
        off = math.degrees((math.atan2(dx, dz) - face + math.pi) % (2 * math.pi) - math.pi)
        turn = math.degrees((tg["yaw"] - math.atan2(-dx, -dz) + math.pi) % (2 * math.pi) - math.pi)
        eye = sp[1] + 1.7
        line = eye + (y1 + 0.9 - eye) * tt                 # to 0.9 m above the foot of the target: its lower edge
        gx, gz = sp[0] + dx * tt, sp[2] + dz * tt
        ground = bool((height_at(H, m, gx, gz)[4:-3] < line[4:-3] - 0.10).all())
        f = np.clip(((body[:, 0] - sp[0]) * dx + (body[:, 1] - sp[2]) * dz) / d ** 2, 0, 1)
        trunks = bool((np.hypot(body[:, 0] - sp[0] - f * dx, body[:, 1] - sp[2] - f * dz) >= body[:, 2] + 0.5).all())
        f = np.clip(((low[:, 0] - sp[0]) * dx + (low[:, 1] - sp[2]) * dz) / d ** 2, 0, 1)
        near = np.hypot(low[:, 0] - sp[0] - f * dx, low[:, 1] - sp[2] - f * dz) < low[:, 2] + 0.35
        top = height_at(H, m, low[:, 0], low[:, 1]) + low[:, 3]
        soft = not bool((near & (top > eye + (y1 + 0.9 - eye) * f)).any())
        ok = ground and trunks and soft and abs(off) <= 45 and abs(turn) <= 30
        R.check(ok, f"target {k}: seen from the spawn point", f"{d:.1f} m, {off:+.0f} deg off the spawn direction, turned {abs(turn):.0f} deg" + ("" if ok else f"; ground {ground}, trunks {trunks}, bushes/pines/tall grass {soft}"))
        seen.append(d)
    R.check(len(seen) >= 4, "at least four targets are seen from the spawn point", ", ".join(f"{d:.0f} m" for d in sorted(seen)))


def check_horizon(m, H, W, reach, R, need=1.0):
    """Skyline elevation from reachable points every 10 m, eye 1.7 and 4.0 m, 180 azimuths, terrain only."""
    R.say("horizon")
    world = m["world"]["size_m"]
    half = world / 2
    lim = m["world"]["playable_max"][0]
    g = np.unique(np.concatenate([np.arange(-80, 81, 10.0), [-lim, lim]]))
    pts = [(x, z) for x in g for z in g if W.near(reach, x, z, 0.3)]
    l = next((l for l in m["gameplay"]["landmarks"] if l["name"] == "outcrop"), None)
    if l:
        pts.append((l["position"][0], l["position"][2]))
    az = np.arange(180) * 2 * math.pi / 180
    dx, dz = np.cos(az), np.sin(az)
    best = (1e9, None)
    bad = []
    for (x, z) in pts:
        g0 = float(height_at(H, m, x, z))
        with np.errstate(divide="ignore"):
            tx = np.where(dx > 0, (half - x) / dx, np.where(dx < 0, (-half - x) / dx, 1e9))
            tz = np.where(dz > 0, (half - z) / dz, np.where(dz < 0, (-half - z) / dz, 1e9))
        end = np.minimum(tx, tz)
        f = np.linspace(0, 1, 260)[1:, None]
        r = f * end
        h = height_at(H, m, x + dx * r, z + dz * r)
        for eye in (1.7, 4.0):
            el = np.degrees(np.arctan2(h - g0 - eye, r)).max(0)
            k = int(el.argmin())
            if el[k] < best[0]:
                best = (float(el[k]), (x, z, eye, float(np.degrees(np.arctan2(dx[k], -dz[k])) % 360)))
            for q in np.nonzero(el < need)[0]:
                bad.append((round(float(el[q]), 2), x, z, eye, int(np.degrees(np.arctan2(dx[q], -dz[q])) % 360)))
    x, z, eye, comp = best[1]
    R.check(not bad, f"terrain skyline >= {need} deg above eye level everywhere", f"min {best[0]:.2f} deg from ({x:.0f}, {z:.0f}) eye {eye} m looking {comp:.0f} deg (0 = north, 90 = east); {len(pts)} points, {len(bad)} bad rays")
    return bad


def check_rocks(m, H, kit, R):
    """Rocks get `y` = ground under their centre and reach only 0.2-0.3 m below it, so on a steep slope the downhill side
    hangs in the air. Measured from the mesh: in which 30 degree sector is the lowest vertex of the rim above the ground?
    A warning, not a failure: found on the final kit of 29 Dec 2026 when both games were already using it."""
    from .measure import accessor, read_glb
    R.say("rocks on slopes")
    gaps, docs = [], {}
    for mid, r in iter_instances(m):
        c = m["models"][mid]
        f = Path(kit) / c["file"]
        if c["category"] != "rock" or not f.is_file():
            continue
        if f not in docs:
            docs[f] = read_glb(f)
        doc, blob = docs[f]
        nd = next((x for x in doc["nodes"] if x.get("name") == c["lods"][0]["node"]), None)
        if nd is None:
            continue
        V = np.concatenate([accessor(doc, blob, pr["attributes"]["POSITION"]) for pr in doc["meshes"][nd["mesh"]]["primitives"]]).astype(np.float64)
        for x, y, z, yaw, s in r:
            co, si = math.cos(yaw), math.sin(yaw)
            X, Z = x + s * (V[:, 0] * co + V[:, 2] * si), z + s * (-V[:, 0] * si + V[:, 2] * co)
            d = y + s * V[:, 1] - height_at(H, m, X, Z)
            rad = np.hypot(X - x, Z - z)
            az = ((np.arctan2(Z - z, X - x) + math.pi) / (math.pi / 6)).astype(int) % 12
            rim = rad > 0.35 * rad.max()
            gaps.append((max(float(d[rim & (az == k)].min()) for k in range(12) if (rim & (az == k)).any()), mid, x, z, c["bounds"]["radius_m"]))
    if not gaps:
        R.say("  note no rock models to measure")
        return
    big = sorted((g for g in gaps if g[4] >= 0.7), reverse=True)          # by the model's size at scale 1: rock_a, rock_b, rock_c
    small = [g for g in gaps if g[4] < 0.7]
    n5, n50 = sum(g[0] > 0.05 for g in big), sum(g[0] > 0.5 for g in big)
    worst = ", ".join(f"{g[1]} at ({g[2]:.1f}, {g[3]:.1f}) {g[0]:.2f} m" for g in big[:3] if g[0] > 0.05)
    R.warn(n5 > 0, "larger rocks sit on the ground all round", f"{n5} of {len(big)} leave more than 5 cm open under one side, {n50} more than 50 cm" + (f"; worst: {worst}" if worst else ""))
    if small:
        R.warn(sum(g[0] > 0.10 for g in small) > 0, "small rocks sit on the ground all round", f"{sum(g[0] > 0.10 for g in small)} of {len(small)} leave more than 10 cm open; worst {max(g[0] for g in small):.2f} m")


def check_budget(m, R):
    R.say("budget")
    lo, hi = np.array(m["world"]["playable_min"]), np.array(m["world"]["playable_max"])
    n = {k: 0 for k in CAPS}
    sp = np.array(m["gameplay"]["spawn"]["position"])
    t0 = t1 = shown = 0
    R.say(f"       {'model':14s} {'count':>6s} {'tris lod0':>10s} {'all lod0':>11s} {'from spawn':>11s}")
    for mid, r in iter_instances(m):
        c = m["models"][mid]
        if c["category"] == "tree":
            ins = ((r[:, [0, 2]] >= lo) & (r[:, [0, 2]] <= hi)).all(1).sum()
            n["trees inside"] += int(ins)
            n["trees border"] += int(len(r) - ins)
        key = {"rock_a": "rock_a/b/c", "rock_b": "rock_a/b/c", "rock_c": "rock_a/b/c", "rock_d": "rock_d/e", "rock_e": "rock_d/e", "bush_a": "bush",
               "bush_b": "bush", "grass_tuft_a": "grass tufts", "grass_tuft_b": "grass tufts"}.get(mid, mid)
        if key in n:
            n[key] += len(r)
        d = np.hypot(r[:, 0] - sp[0], r[:, 2] - sp[2])
        tr = [l["triangles"] for l in c["lods"]]
        lod = np.searchsorted(c["lod_distances_m"], d)
        vis = d <= (c["cull_distance_m"] or 1e9)
        now = int((np.array(tr)[lod] * vis).sum())
        R.say(f"       {mid:14s} {len(r):6d} {tr[0]:10d} {tr[0] * len(r):11d} {now:11d}")
        t0, t1, shown = t0 + tr[0] * len(r), t1 + now, shown + int(vis.sum())
    R.say(f"       {'total':14s} {sum(e['count'] for e in m['instances']):6d} {'':10s} {t0:11d} {t1:11d}   (all directions, before frustum culling; {shown} instances)")
    for k, v in n.items():
        R.check(v <= CAPS[k], f"{k}", f"{v} of {CAPS[k]}")


def validate(path, schema_only=False, kit=None):
    """`kit`: folder where models and textures live, when the map files are checked before they are installed there."""
    folder, file = _split(path)
    m = load_map(path)
    R = Report()
    R.say(f"map: {file}")
    check_schema(m, folder, R, Path(kit or folder))
    H = load_heights(m, path)
    R.walk = None
    if not schema_only:
        check_geometry(m, H, R)
        check_water(m, H, folder, R)
        W, reach = check_walk(m, H, R)
        check_targets(m, H, W, R)
        R.horizon = check_horizon(m, H, W, reach, R)
        check_rocks(m, H, Path(kit or folder), R)
        check_budget(m, R)
        R.walk = (W, reach)
    warned = f"; {len(R.warnings)} warning(s): " + "; ".join(R.warnings) if R.warnings else ""
    R.say(f"RESULT: {'FAIL (' + str(len(R.failures)) + '): ' + '; '.join(R.failures) if R.failures else 'all checks passed'}{warned}")
    return R


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?", default=str(Path(__file__).resolve().parents[3] / "shared" / "forest-kit"))
    ap.add_argument("--schema-only", action="store_true", help="only sections 'schema' (for hand-made or partial maps)")
    a = ap.parse_args()
    return 1 if validate(a.path, a.schema_only).failures else 0


if __name__ == "__main__":
    sys.exit(main())

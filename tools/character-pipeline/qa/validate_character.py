#!/usr/bin/env python3
"""Checks a character .glb against the demo 02 asset contract. Pure Python + numpy, runs in about a second.

    python3 validate_character.py warrior.glb [--sword sword.glb] [--json out.json]
    python3 validate_character.py Knight.glb --lenient --map idle=Idle,walk=Walking_A

--lenient reports on characters that were never meant to follow the contract: other bone names, missing
clips, size and budgets become warnings; damage that breaks any character (bad weights, NaNs, compression)
still fails. Exit code 1 when any check fails, 2 when the file cannot be read.
"""

import argparse
import json
import struct
import sys

import numpy as np

import glblib
from glblib import Glb, GlbError, Report, names

BANNED = ["KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_meshopt_compression", "KHR_mesh_quantization"]
WEAPON_BONE, WEAPON_PARENT = "weapon_r", "DEF-hand.R"
# A humanoid mesh that leaves one of these without vertices is broken; the other bones only get a warning.
MAJOR = ["DEF-hips", "DEF-spine.003", "DEF-head"] + [
    f"DEF-{part}.{side}" for part in ("upper_arm", "forearm", "hand", "thigh", "shin", "foot") for side in "LR"]
TRANSLATED = {"root", "DEF-hips"}


def image_size(data):
    """(kind, width, height) from the header of a PNG or JPEG; None for anything else."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ("PNG", *struct.unpack(">II", data[16:24]))
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data) and data[i] == 0xFF:
            marker, size = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                height, width = struct.unpack(">HH", data[i + 5:i + 9])
                return "JPEG", width, height
            i += 2 + size
    return None


def check_container(glb, report, options, extra_bytes, label="container"):
    doc = glb.doc
    soft = "WARN" if options.lenient else "FAIL"
    report.check(doc.get("asset", {}).get("version") == "2.0", label, "glTF 2.0",
                 doc.get("asset", {}).get("generator", "no generator"))
    report.check(glb.is_binary and not glb.external, label, "one self-contained .glb",
                 f"external files: {names(glb.external)}" if glb.external else "", soft)
    required, used = doc.get("extensionsRequired", []), doc.get("extensionsUsed", [])
    banned = [e for e in BANNED if e in required + used]
    report.check(not banned, label, "no Draco / meshopt / quantization",
                 f"{names(banned)}: Godot 4.8 cannot load this" if banned else "")
    rest = [e for e in required if e not in banned]
    report.check(not rest, label, "no required extensions", names(rest))
    if [e for e in used if e not in required + banned]:
        report.add("INFO", label, "optional extensions", names([e for e in used if e not in required + banned]))
    wrong = {doc["accessors"][p["attributes"]["POSITION"]]["componentType"]
             for m in doc.get("meshes", []) for p in m["primitives"]} - {5126}
    report.check(not wrong, label, "float positions", f"component types {wrong}" if wrong else "")
    bad, sizes = [], []
    for i, image in enumerate(doc.get("images", [])):
        data, embedded = glb.image_bytes(image)
        info = image_size(data) if data else None
        name = image.get("name", f"image {i}")
        if info is None or not embedded:
            bad.append(f"{name} ({'external' if info else 'not PNG/JPEG or missing'})")
        else:
            sizes.append(f"{name} {info[1]}x{info[2]} {info[0]} {len(data) // 1024} KB")
            if max(info[1:]) > options.max_texture:
                report.add("WARN", label, "texture size", f"{sizes[-1]} is over {options.max_texture} px")
    report.check(not bad, label, "images embedded as PNG/JPEG", names(bad or sizes) or "no images", soft)
    total = glb.size + extra_bytes
    report.check(total <= options.max_mb * 1e6, label, f"file size <= {options.max_mb:g} MB",
                 f"{glb.size / 1e6:.2f} MB" + (f" + sword {extra_bytes / 1e6:.2f} MB" if extra_bytes else ""), soft)


def check_materials(glb, report):
    for i, material in enumerate(glb.doc.get("materials", [])):
        name = material.get("name", f"material {i}")
        pbr = material.get("pbrMetallicRoughness", {})
        maps = [k for k in ("baseColorTexture", "metallicRoughnessTexture") if k in pbr] + [
            k for k in ("normalTexture", "occlusionTexture", "emissiveTexture") if k in material]
        detail = (f"metal {pbr.get('metallicFactor', 1):.2f}, rough {pbr.get('roughnessFactor', 1):.2f}, "
                  f"{material.get('alphaMode', 'OPAQUE')}{', double-sided' if material.get('doubleSided') else ''}; "
                  f"{names([m.replace('Texture', '') for m in maps]) or 'no maps'}")
        blended = material.get("alphaMode") == "BLEND"
        report.add("WARN" if blended else "INFO", "materials", name,
                   detail + ("; blended surfaces sort badly, prefer OPAQUE or MASK" if blended else ""))


def check_skeleton(glb, report, options):
    skins = glb.doc.get("skins", [])
    soft = "WARN" if options.lenient else "FAIL"
    if not report.check(bool(skins), "skeleton", "has a skin", f"{len(skins)} skin(s)"):
        return
    lists = {tuple(s["joints"]) for s in skins}
    report.check(len(lists) == 1, "skeleton", "one joint list",
                 f"{len(skins)} skin(s), {len(skins[0]['joints'])} joints" if len(lists) == 1
                 else f"{len(lists)} different joint lists: the engine would build several skeletons")
    joints = set(glb.joints())
    have = {glb.names[j]: j for j in joints}
    rig = {b["name"]: b for b in glblib.canonical_rig()["bones"]}
    missing = [b for b in rig if b not in have]
    report.check(not missing, "skeleton", "all 53 canonical bones", f"missing {names(missing)}" if missing else "", soft)
    if WEAPON_BONE in have:
        parent = glb.names[glb.parent[have[WEAPON_BONE]]]
        report.check(parent == WEAPON_PARENT, "skeleton", f"{WEAPON_BONE} on {WEAPON_PARENT}", f"parent is {parent}", soft)
    else:
        where = " (a plain node of that name exists, it must be a joint of the skin)" if WEAPON_BONE in glb.index else ""
        report.add(soft, "skeleton", f"{WEAPON_BONE} on {WEAPON_PARENT}", f"no joint named {WEAPON_BONE}{where}")
    extra = [n for n in have if n not in rig and n != WEAPON_BONE]
    similar = len(missing) < len(rig) / 2  # otherwise it is another rig, and comparing bone by bone says nothing
    if extra and similar:
        report.add("WARN", "skeleton", "extra joints", names(extra))
    parents = {n: glb.names[glb.parent[j]] if glb.parent[j] in joints else None for n, j in have.items()}
    moved = [f"{n} (under {parents[n]}, expected {b['parent']})" for n, b in rig.items()
             if n in have and parents[n] != b["parent"]]
    if similar:
        report.check(not moved, "skeleton", "canonical hierarchy", names(moved, 4), soft)

    world = glb.global_matrices()
    scale = np.linalg.norm(world[:, :3, :3], axis=1)[sorted(joints)]
    report.check(np.allclose(scale, 1, atol=1e-3), "skeleton", "unit scale",
                 f"joint scale {scale.min():.3f} to {scale.max():.3f}", soft)
    off, turned = {}, {}
    home = {b["name"]: glblib.quat_matrix(b["rotation"]) for b in rig.values()}
    for b in glblib.canonical_rig()["bones"]:
        if b["parent"]:
            home[b["name"]] = home[b["parent"]] @ home[b["name"]]
    for n, b in rig.items():
        if n in have and similar:
            m = world[have[n]]
            off[n] = 100 * float(np.linalg.norm(m[:3, 3] - b["position"]))
            turn = glblib.quat_matrix(glblib.matrix_quat(m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0))).T @ home[n]
            turned[n] = float(np.degrees(np.arccos(np.clip((np.trace(turn) - 1) / 2, -1, 1))))
    if off:
        far = sorted((n for n in off if off[n] > 1), key=lambda n: -off[n])
        report.check(not far, "skeleton", "joints within 1 cm of canonical",
                     names([f"{n} {off[n]:.1f} cm" for n in far], 5) or f"largest {max(off.values()):.2f} cm", "WARN")
        bent = sorted((n for n in turned if turned[n] > 2), key=lambda n: -turned[n])
        report.check(not bent, "skeleton", "canonical rest orientations",
                     names([f"{n} {turned[n]:.0f} deg" for n in bent], 5) + ": shared clips will not fit" if bent
                     else f"largest {max(turned.values()):.2f} deg", soft)
    worst, where = 0.0, ""
    for skin in skins:
        bind = np.linalg.inv(glb.inverse_bind(skin))
        gap = np.linalg.norm(bind[:, :3, 3] - world[skin["joints"], :3, 3], axis=1)
        if gap.max() > worst:
            worst, where = float(gap.max()), glb.names[skin["joints"][int(gap.argmax())]]
    report.check(worst < 0.005, "skeleton", "node rest pose = bind pose",
                 f"largest gap {worst * 100:.2f} cm" + (f" at {where}" if worst >= 0.005 else ""), "WARN")
    check_facing(glb, report, world, have, soft)


def check_facing(glb, report, world, have, soft):
    """The toes must point to +Z and the character's left side must be at +X."""
    def find(*words):
        for n, j in have.items():
            if any(w in n.lower() for w in words):
                side = n.lower().rstrip("0123456789._-")
                if side.endswith(("l", "left")):
                    left.append(world[j, :3, 3])
                elif side.endswith(("r", "right")):
                    right.append(world[j, :3, 3])
                every.append(world[j, :3, 3])
        return np.mean(every, 0) if every else None
    left, right, every = [], [], []
    toes = find("toe")
    every = []
    ankles = find("foot")
    if toes is None or ankles is None:
        report.add("WARN", "skeleton", "faces +Z", "no foot and toe joints found, cannot tell")
        return
    forward = toes - ankles
    report.check(forward[2] > abs(forward[0]) and forward[2] > 0.02, "skeleton", "faces +Z",
                 f"ankle to toe is ({forward[0]:+.2f}, {forward[1]:+.2f}, {forward[2]:+.2f}) m", soft)
    if left and right:
        x = np.mean(left, 0)[0] - np.mean(right, 0)[0]
        report.check(x > 0, "skeleton", "left side at +X", f"left foot is {x:+.2f} m from the right one", soft)


def check_skinning(glb, report, options):
    counts = np.zeros(len(glb.nodes), int)
    histogram = np.zeros(9, int)
    problems = {k: [] for k in ("missing", "extra", "sum", "zero", "range", "rigid")}
    worst = 0.0
    for node, skin, mesh, primitive in glb.primitives():
        name, attributes = mesh.get("name", "mesh"), primitive["attributes"]
        if skin is None:
            problems["rigid"].append(f"{glb.names[node]} (on {glb.names[glb.parent[node]] if glb.parent[node] >= 0 else 'the root'})")
            continue
        if "JOINTS_0" not in attributes or "WEIGHTS_0" not in attributes:
            problems["missing"].append(name)
            continue
        if "JOINTS_1" in attributes:
            problems["extra"].append(name)
        sets = [k for k in range(8) if f"WEIGHTS_{k}" in attributes]
        joints = np.concatenate([glb.accessor(attributes[f"JOINTS_{k}"]) for k in sets], 1).astype(int)
        weights = np.concatenate([glb.accessor(attributes[f"WEIGHTS_{k}"]) for k in sets], 1).astype(float)
        used = weights > 0
        limit = len(glb.doc["skins"][skin]["joints"])
        if joints.max(initial=0) >= limit or not np.isfinite(weights).all() or weights.min(initial=0) < 0:
            problems["range"].append(name)
            continue
        total = weights.sum(1)
        zero = total < 1e-6
        if zero.any():
            problems["zero"].append(f"{name} {zero.sum()}")
        error = np.abs(total - 1)[~zero]
        worst = max(worst, float(error.max(initial=0)))
        if (error > 1e-3).any():
            problems["sum"].append(f"{name} {(error > 1e-3).sum()}")
        histogram += np.bincount(np.minimum(used.sum(1), 8), minlength=9)
        nodes = np.array(glb.doc["skins"][skin]["joints"])[joints]
        for c in range(weights.shape[1]):
            counts += np.bincount(nodes[weights[:, c] > 0.05, c], minlength=len(counts))
    total = int(histogram.sum())
    if not total and not problems["missing"] and not problems["range"]:
        report.add("WARN" if options.lenient else "FAIL", "skinning", "skinned mesh", "the file has no skinned mesh")
        return
    report.check(not problems["missing"], "skinning", "joints and weights on every primitive", names(problems["missing"]))
    report.check(not problems["range"], "skinning", "joint indices and weights valid", names(problems["range"]))
    report.check(not problems["extra"], "skinning", "at most 4 influences",
                 f"JOINTS_1 in {names(problems['extra'])}" if problems["extra"] else "vertices with "
                 + ", ".join(f"{k}: {n * 100 / total:.0f}%" for k, n in enumerate(histogram) if n))
    report.check(not problems["sum"], "skinning", "weights sum to 1",
                 f"off by up to {worst:.3f}; vertices: {names(problems['sum'])}" if problems["sum"] else f"worst error {worst:.1e}")
    report.check(not problems["zero"], "skinning", "no vertices without weights",
                 f"{names(problems['zero'])} vertices would collapse to the origin" if problems["zero"] else "")
    if problems["rigid"]:
        report.add("WARN", "skinning", "unskinned meshes",
                   f"{names(problems['rigid'], 5)}: become BoneAttachment3D nodes in Godot")
    have = {glb.names[j]: counts[j] for j in glb.joints()}
    rig = [b["name"] for b in glblib.canonical_rig()["bones"] if b["name"] != "root"]
    if sum(b in have for b in rig) < len(rig) / 2:
        report.add("INFO", "skinning", "vertices per bone", names([f"{n} {c}" for n, c in have.items() if c], 60))
        return
    empty = [b for b in MAJOR if have.get(b, 0) == 0]
    report.check(not empty, "skinning", "every major bone moves vertices",
                 f"none on {names(empty)}" if empty else "", "WARN" if options.lenient else "FAIL")
    minor = [b for b in rig if b not in MAJOR and have.get(b, 0) == 0]
    report.check(not minor, "skinning", "every other bone moves vertices",
                 f"none on {names(minor)}" if minor else "", "WARN")
    report.add("INFO", "skinning", "vertices per bone (weight > 0.05)",
               ", ".join(f"{n.replace('DEF-', '')} {c}" for n, c in have.items() if c))


def check_geometry(glb, report, options):
    soft = "WARN" if options.lenient else "FAIL"
    world = glb.global_matrices()
    low, high = np.full(3, np.inf), np.full(3, -np.inf)
    triangles = degenerate = vertices = 0
    trouble = {k: [] for k in ("finite", "range", "normal", "unit", "uv")}
    has_skin = any(skin is not None for _, skin, _, _ in glb.primitives())
    for node, skin, mesh, primitive in glb.primitives():
        name, attributes = mesh.get("name", "mesh"), primitive["attributes"]
        if primitive.get("mode", 4) != 4:
            report.add("WARN", "geometry", "triangles only", f"{name} uses mode {primitive['mode']}")
            continue
        points = glb.vertices(node, skin, primitive, world)
        index = glb.triangles(primitive)
        vertices += len(points)
        triangles += len(index)
        if not np.isfinite(points).all():
            trouble["finite"].append(name)
            continue
        if index.max(initial=0) >= len(points):
            trouble["range"].append(name)
            continue
        if skin is not None or not has_skin:  # props parented to bones do not count for the body size
            low, high = np.minimum(low, points.min(0)), np.maximum(high, points.max(0))
        corner = points[index]
        area = np.linalg.norm(np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]), axis=1) / 2
        degenerate += int((area < 1e-10).sum())
        if "NORMAL" not in attributes:
            trouble["normal"].append(name)
        else:
            length = np.linalg.norm(glb.accessor(attributes["NORMAL"]), axis=1)
            if (np.abs(length - 1) > 0.02).any():
                trouble["unit"].append(f"{name} {(np.abs(length - 1) > 0.02).sum()}")
        material = glb.doc["materials"][primitive["material"]] if "material" in primitive else {}
        if '"index"' in json.dumps(material) and "TEXCOORD_0" not in attributes:
            trouble["uv"].append(name)
    if not vertices:
        report.add(soft, "geometry", "has a mesh", "none (a clip library?)")
        return
    report.check(not trouble["finite"], "geometry", "finite positions", names(trouble["finite"]))
    report.check(not trouble["range"], "geometry", "triangle indices valid", names(trouble["range"]))
    size = high - low
    a, b = options.height
    report.check(a <= size[1] <= b, "geometry", f"height {a:g} to {b:g} m", f"{size[1]:.3f} m", soft)
    report.check(abs(low[1]) <= 0.02, "geometry", "feet on y = 0 (+-2 cm)", f"lowest point {low[1] * 100:+.1f} cm", soft)
    report.check(abs(low[0] + high[0]) <= 0.05 * size[0], "geometry", "centred in X",
                 f"X {low[0]:+.3f} to {high[0]:+.3f}, Z {low[2]:+.3f} to {high[2]:+.3f}", "WARN")
    low_count, high_count = options.triangles
    report.check(low_count <= triangles <= high_count, "geometry", f"{low_count} to {high_count} triangles",
                 f"{triangles} triangles, {vertices} vertices", soft if triangles > high_count else "WARN")
    report.check(not trouble["normal"], "geometry", "normals present", names(trouble["normal"]))
    report.check(not trouble["unit"], "geometry", "normals have unit length",
                 f"wrong in {names(trouble['unit'])}" if trouble["unit"] else "", "WARN")
    report.check(not trouble["uv"], "geometry", "UVs where textures are used", names(trouble["uv"]))
    report.check(degenerate <= triangles * 0.002, "geometry", "degenerate triangles", degenerate, "WARN")


def check_animation(glb, report, options):
    soft = "WARN" if options.lenient else "FAIL"
    absent = [c for c in glblib.REQUIRED_CLIPS if c not in glb.clips]
    report.check(not absent, "animation", "required clips",
                 f"missing {names(absent)}; file has {names(glb.clips) or 'none'}" if absent else names(glblib.REQUIRED_CLIPS), soft)
    raw = [a.get("name") for a in glb.doc.get("animations", [])]
    twice = sorted({str(n) for n in raw if raw.count(n) > 1})
    report.check(not twice, "animation", "unique clip names", names(twice))
    known = glblib.REQUIRED_CLIPS + glblib.OPTIONAL_CLIPS
    if [c for c in glb.clips if c not in known]:
        report.add("INFO", "animation", "extra clips", names([c for c in glb.clips if c not in known], 100))
    rig = {b["name"] for b in glblib.canonical_rig()["bones"]}
    joints = set(glb.joints())
    animated = {n for clip in glb.clips.values() for n, _ in clip.tracks}
    # Without the canonical rig, "every bone" means every bone that any clip of the file rotates.
    wanted = {j for j in joints if glb.names[j] in rig and glb.names[j] != "root"}
    if len(wanted) < len(rig) / 2:
        wanted = {n for clip in glb.clips.values() for n in clip.nodes("rotation")} & joints
    stray = [glb.names[n] for n in animated - joints]
    if stray:
        report.add("WARN", "animation", "tracks on nodes that are not joints", names(stray))
    for clip in glb.clips.values():
        if options.lenient and clip.name not in known:
            continue
        check_clip(glb, clip, report, soft, wanted, joints)


def check_clip(glb, clip, report, soft, wanted, joints):
    notes, status = [], "PASS"

    def bad(level, text):
        nonlocal status
        notes.append(text)
        if level == "FAIL" or status == "PASS":
            status = level

    times, fps = clip.frame_times()
    if clip.length <= 0:
        bad("FAIL", "empty clip")
    for (node, path), (keys, _, _) in clip.tracks.items():
        values = clip.key_values(node, path)
        label = f"{glb.names[node]}.{path}"
        if not np.isfinite(values).all() or not np.isfinite(keys).all():
            bad("FAIL", f"NaN in {label}")
        elif (np.diff(keys) <= 0).any():
            bad("FAIL", f"key times of {label} do not increase")
        elif path == "rotation" and (np.abs(np.linalg.norm(values, axis=1) - 1) > 0.01).any():
            bad("FAIL", f"unnormalised quaternions in {label}")
    if status == "FAIL":
        report.add(status, "animation", clip.name, "; ".join(notes[:4]))
        return
    if clip.start > 1e-4:
        bad("WARN", f"first key at {clip.start:.3f} s, not 0")
    unrotated = wanted - clip.nodes("rotation")
    if unrotated:
        bad(soft, f"no rotation track on {len(unrotated)} bones ({names([glb.names[n] for n in unrotated], 4)}): blends fall back to rest")
    moving, still = [], []
    for node in clip.nodes("translation") & joints:
        if glb.names[node] not in TRANSLATED:
            shift = np.abs(clip.key_values(node, "translation") - glb.rest_t[node]).max()
            (moving if shift > 0.002 else still).append(glb.names[node])
    if moving:
        bad(soft, f"translation moves {names(moving, 4)}")
    if still:
        bad(soft, f"needless translation tracks on {len(still)} bones ({names(still, 2)})")
    scaled = [glb.names[n] for n in clip.nodes("scale")]
    if scaled:
        real = [glb.names[n] for n in clip.nodes("scale") if np.abs(clip.key_values(n, "scale") - glb.rest_s[n]).max() > 1e-3]
        bad(soft, f"scale tracks on {len(scaled)} bones ({f'{names(real, 3)} change size' if real else 'all constant'})")
    if "root" in glb.index:
        root = glb.index["root"]
        if (root, "translation") in clip.tracks:
            values = clip.key_values(root, "translation")
            drift = 100 * float(np.linalg.norm(values - values[0], axis=1).max())
            if drift > 0.1:
                bad(soft, f"root moves {drift:.1f} cm (clips must be in-place)")
    if clip.other_paths:
        bad("WARN", f"other channels: {names(set(clip.other_paths))}")
    flips = sum(int((np.einsum("ij,ij->i", v[1:], v[:-1]) < 0).sum())
                for v in (clip.key_values(n, "rotation") for n in clip.nodes("rotation")))
    if flips:
        notes.append(f"{flips} quaternion sign flips between keys (harmless: engines take the short way round)")
    count = {p: len(clip.nodes(p)) for p in glblib.TRACK_WIDTH}
    facts = (f"{clip.length:.3f} s, {f'{fps:.0f} fps, {len(times)} frames' if fps else 'constant pose'}, "
             f"tracks R {count['rotation']} T {count['translation']} S {count['scale']}")
    report.add(status, "animation", clip.name, "; ".join([facts] + notes))


def check_sword(sword, report, options):
    check_container(sword, report, options, 0, "sword")
    world = sword.global_matrices()
    clouds = [sword.vertices(n, s, p, world) for n, s, _, p in sword.primitives()]
    if not clouds:
        report.add("FAIL", "sword", "has a mesh", "")
        return
    points = np.concatenate(clouds)
    low, high = points.min(0), points.max(0)
    size = high - low
    triangles = sum(len(sword.triangles(p)) for _, _, _, p in sword.primitives())
    axis = "XYZ"[int(size.argmax())]
    report.check(axis == "Y" and high[1] > -low[1], "sword", "blade along +Y",
                 f"longest axis is {axis}; Y runs {low[1]:+.3f} to {high[1]:+.3f} m")
    report.check(0 < -low[1] < 0.3 and high[1] > 3 * -low[1], "sword", "origin in the grip",
                 f"{-low[1] * 100:.0f} cm below the origin, {high[1] * 100:.0f} cm above")
    centre = (low + high) / 2
    report.check(abs(centre[0]) < 0.03 and abs(centre[2]) < 0.03, "sword", "centred on the grip axis",
                 f"X {low[0]:+.3f} to {high[0]:+.3f}, Z {low[2]:+.3f} to {high[2]:+.3f} m", "WARN")
    a, b = options.sword_length
    report.check(a <= size.max() <= b, "sword", f"length {a:g} to {b:g} m", f"{size.max():.3f} m, {triangles} triangles")
    report.add("INFO", "sword", "edges face", f"{'X' if size[0] > size[2] else 'Z'} (judged by the wider of X and Z, usually the crossguard)")


def validate(options):
    report = Report()
    glb = Glb(options.glb)
    glblib.rename_clips(glb, options.map)
    sword = Glb(options.sword) if options.sword else None
    check_container(glb, report, options, sword.size if sword else 0)
    check_materials(glb, report)
    check_skeleton(glb, report, options)
    if not options.clips_only:
        check_skinning(glb, report, options)
        check_geometry(glb, report, options)
    check_animation(glb, report, options)
    if sword:
        check_sword(sword, report, options)
    return report


def pair(convert):
    return lambda text: tuple(convert(v) for v in text.split(":"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("glb")
    parser.add_argument("--sword")
    parser.add_argument("--lenient", action="store_true", help="contract differences become warnings")
    parser.add_argument("--clips-only", action="store_true", help="a clip library without a mesh: skip skinning and geometry")
    parser.add_argument("--map", type=glblib.parse_pairs, default={}, metavar="NEW=OLD,...",
                        help="treat clip OLD of the file as contract clip NEW")
    parser.add_argument("--json", help="also write the result to this file")
    parser.add_argument("--triangles", type=pair(int), default=(10000, 40000), metavar="MIN:MAX")
    parser.add_argument("--height", type=pair(float), default=(1.7, 2.0), metavar="MIN:MAX")
    parser.add_argument("--sword-length", type=pair(float), default=(0.8, 1.1), metavar="MIN:MAX")
    parser.add_argument("--max-mb", type=float, default=10.0, help="character + sword")
    parser.add_argument("--max-texture", type=int, default=2048)
    options = parser.parse_args()
    try:
        report = validate(options)
    except (GlbError, OSError) as error:
        print(f"FAIL  {options.glb}: {error}")
        return 2
    except (KeyError, IndexError, ValueError, TypeError, struct.error) as error:
        print(f"FAIL  {options.glb}: malformed glTF ({type(error).__name__}: {error})")
        return 2
    print(f"{options.glb}{' (lenient)' if options.lenient else ''}")
    print(report.table())
    print("RESULT:", "FAIL" if report.count("FAIL") else "PASS", "-", report.summary())
    if options.json:
        with open(options.json, "w") as f:
            json.dump({"file": str(options.glb), "ok": not report.count("FAIL"), "checks": report.rows}, f, indent=1)
    return 1 if report.count("FAIL") else 0


if __name__ == "__main__":
    sys.exit(main())

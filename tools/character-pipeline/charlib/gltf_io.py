"""Minimal glTF 2.0 reader/writer for skinned characters, numpy only.

Why not Blender for this step?  Blender's exporter re-samples every clip, adds
translation and scale tracks to every bone and names/length-shifts clips in
version-dependent ways.  Editing the file directly keeps clips exact, keeps the
track set minimal and gives byte-identical rebuilds.

Quaternions are (x, y, z, w) as in glTF.  All transforms here are in glTF space
(+Y up, character faces +Z).
"""

import base64
import json
import struct
from pathlib import Path

import numpy as np

_DTYPE = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_CODE = {np.dtype(v): k for k, v in _DTYPE.items()}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


# ---------------------------------------------------------------- quaternions


def qnorm(q):
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def qmul(a, b):
    ax, ay, az, aw = np.moveaxis(np.asarray(a, float), -1, 0)
    bx, by, bz, bw = np.moveaxis(np.asarray(b, float), -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw,
                     aw * bw - ax * bx - ay * by - az * bz], axis=-1)


def qinv(q):
    return np.asarray(q, float) * (-1.0, -1.0, -1.0, 1.0)


def qrot(q, v):
    q, v = np.broadcast_arrays(np.asarray(q, float)[..., :], np.concatenate(
        [np.asarray(v, float), np.zeros(np.shape(v)[:-1] + (1,))], axis=-1))
    return qmul(qmul(q, v), qinv(q))[..., :3]


def qslerp(a, b, t):
    """Shortest-arc slerp; `t` broadcasts against the leading axes."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    t = np.asarray(t, float)[..., None]
    dot = np.sum(a * b, axis=-1, keepdims=True)
    b = np.where(dot < 0, -b, b)
    dot = np.clip(np.abs(dot), 0.0, 1.0)
    angle = np.arccos(dot)
    sin = np.sin(angle)
    small = sin < 1e-6
    safe = np.where(small, 1.0, sin)
    wa = np.where(small, 1.0 - t, np.sin((1.0 - t) * angle) / safe)
    wb = np.where(small, t, np.sin(t * angle) / safe)
    return qnorm(wa * a + wb * b)


def qaxis(axis, degrees):
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    half = np.radians(degrees) / 2.0
    return np.append(axis * np.sin(half), np.cos(half))


def qangle(a, b):
    """Angle in degrees between two rotations."""
    dot = np.abs(np.sum(np.asarray(a, float) * np.asarray(b, float), axis=-1))
    return np.degrees(2.0 * np.arccos(np.clip(dot, 0.0, 1.0)))


def qfrom_matrix(m):
    from scipy.spatial.transform import Rotation

    return Rotation.from_matrix(m).as_quat()


def qto_matrix(q):
    from scipy.spatial.transform import Rotation

    q = np.asarray(q, float)
    return Rotation.from_quat(q.reshape(-1, 4)).as_matrix().reshape(q.shape[:-1] + (3, 3))


def qcontinuous(q):
    """Flip signs along axis 0 so that neighbouring keys take the short way."""
    q = np.array(q, float)
    for i in range(1, len(q)):
        flip = np.sum(q[i] * q[i - 1], axis=-1) < 0
        q[i][flip] *= -1.0
    return q


# ------------------------------------------------------------------ container


class Gltf:
    """glTF JSON plus one binary buffer."""

    def __init__(self, data, blob, path=None):
        self.data, self.blob, self.path = data, bytearray(blob), path

    @classmethod
    def load(cls, path):
        path = Path(path)
        raw = path.read_bytes()
        if raw[:4] == b"glTF":
            data, blob, at = None, b"", 12
            while at < len(raw):
                size, kind = struct.unpack_from("<II", raw, at)
                chunk = raw[at + 8:at + 8 + size]
                if kind == 0x4E4F534A:
                    data = json.loads(chunk)
                elif kind == 0x004E4942:
                    blob = chunk
                at += 8 + size
        else:
            data = json.loads(raw)
            uri = data["buffers"][0]["uri"]
            if uri.startswith("data:"):
                blob = base64.b64decode(uri.split(",", 1)[1])
            else:
                blob = (path.parent / uri).read_bytes()
        if data.get("extensionsRequired"):
            raise ValueError(f"{path}: needs extensions {data['extensionsRequired']}")
        return cls(data, blob, path)

    @classmethod
    def empty(cls, generator="3d-game-demos character-pipeline"):
        return cls({"asset": {"version": "2.0", "generator": generator}, "scene": 0,
                    "scenes": [{"name": "Scene", "nodes": []}], "nodes": []}, b"")

    # -- accessors

    def read(self, index):
        acc = self.data["accessors"][index]
        if "sparse" in acc:
            raise ValueError("sparse accessors are not supported")
        dtype, width = _DTYPE[acc["componentType"]], _WIDTH[acc["type"]]
        view = self.data["bufferViews"][acc["bufferView"]]
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        packed = np.dtype(dtype).itemsize * width
        stride = view.get("byteStride", packed)
        rows = np.frombuffer(self.blob, np.uint8, count=stride * (acc["count"] - 1) + packed, offset=start)
        rows = np.lib.stride_tricks.as_strided(rows, (acc["count"], packed), (stride, 1))
        out = np.frombuffer(rows.tobytes(), dtype).reshape(acc["count"], width)
        if acc.get("normalized"):
            out = out.astype(np.float32) / np.iinfo(dtype).max
        return out[:, 0] if width == 1 else out

    def add_view(self, raw, target=None):
        self.blob += b"\0" * (-len(self.blob) % 4)
        view = {"buffer": 0, "byteOffset": len(self.blob), "byteLength": len(raw)}
        if target:
            view["target"] = target
        self.blob += raw
        self.data.setdefault("bufferViews", []).append(view)
        return len(self.data["bufferViews"]) - 1

    def add(self, array, kind, target=None, bounds=False):
        array = np.ascontiguousarray(array)
        if array.dtype == np.float64:
            array = array.astype(np.float32)
        acc = {"bufferView": self.add_view(array.tobytes(), target), "componentType": _CODE[array.dtype],
               "count": len(array), "type": kind}
        if bounds:
            flat = array.reshape(len(array), -1)
            acc["min"], acc["max"] = [[float(v) for v in f(axis=0)] for f in (flat.min, flat.max)]
        self.data.setdefault("accessors", []).append(acc)
        return len(self.data["accessors"]) - 1

    # -- nodes

    def node(self, name):
        for i, n in enumerate(self.data["nodes"]):
            if n.get("name") == name:
                return i
        return None

    def parents(self):
        out = [-1] * len(self.data["nodes"])
        for i, n in enumerate(self.data["nodes"]):
            for child in n.get("children", []):
                out[child] = i
        return out

    def save(self, path):
        """Write a .glb, dropping animations' and meshes' unreferenced data first."""
        self._compact()
        blob = bytes(self.blob) + b"\0" * (-len(self.blob) % 4)
        self.data["buffers"] = [{"byteLength": len(blob)}]
        text = json.dumps(self.data, separators=(",", ":"), ensure_ascii=False).encode()
        text += b" " * (-len(text) % 4)
        total = 12 + 8 + len(text) + 8 + len(blob)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, total)
                         + struct.pack("<II", len(text), 0x4E4F534A) + text
                         + struct.pack("<II", len(blob), 0x004E4942) + blob)
        return total

    def _compact(self):
        """Keep only accessors/bufferViews that something still points to."""
        data = self.data
        refs = []  # (container, key)
        for mesh in data.get("meshes", []):
            for prim in mesh["primitives"]:
                refs += [(prim["attributes"], k) for k in prim["attributes"]]
                refs += [(prim, "indices")] if "indices" in prim else []
                refs += [(t, k) for t in prim.get("targets", []) for k in t]
        refs += [(s, "inverseBindMatrices") for s in data.get("skins", []) if "inverseBindMatrices" in s]
        refs += [(s, k) for a in data.get("animations", []) for s in a["samplers"] for k in ("input", "output")]
        order = {}
        for box, key in refs:
            box[key] = order.setdefault(box[key], len(order))
        old_acc, old_views, old_blob = data.get("accessors", []), data.get("bufferViews", []), bytes(self.blob)
        data["accessors"] = [old_acc[i] for i in order]
        views, blob = {}, bytearray()
        new_views = []
        for box in data["accessors"] + [i for i in data.get("images", []) if "bufferView" in i]:
            old = box["bufferView"]
            if old not in views:
                view = dict(old_views[old])
                start = view.get("byteOffset", 0)
                blob += b"\0" * (-len(blob) % 4)
                raw = old_blob[start:start + view["byteLength"]]
                view["byteOffset"] = len(blob)
                blob += raw
                views[old] = len(new_views)
                new_views.append(view)
            box["bufferView"] = views[old]
        data["bufferViews"], self.blob = new_views, blob
        for key in ("accessors", "bufferViews", "animations", "meshes", "images"):
            if not data.get(key):
                data.pop(key, None)


# ----------------------------------------------------------- skeletons & clips


class Rig:
    """Bones of one skin in parent-before-child order, with rest transforms."""

    def __init__(self, names, parents, rest_t, rest_q, base=None):
        self.names, self.parents = list(names), list(parents)
        self.rest_t, self.rest_q = np.array(rest_t, float), qnorm(np.array(rest_q, float))
        self.base = np.eye(4) if base is None else base  # transform above the root bone
        self.index = {n: i for i, n in enumerate(self.names)}

    @classmethod
    def from_gltf(cls, gltf, skin=0):
        nodes, up = gltf.data["nodes"], gltf.parents()
        joints = set(gltf.data["skins"][skin]["joints"])
        order = []

        def visit(i):
            order.append(i)
            for child in nodes[i].get("children", []):
                if child in joints:
                    visit(child)

        roots = [j for j in gltf.data["skins"][skin]["joints"] if up[j] not in joints]
        for r in roots:
            visit(r)
        at = {n: i for i, n in enumerate(order)}
        for i in order:
            if not np.allclose(nodes[i].get("scale", (1, 1, 1)), 1, atol=1e-3):
                raise ValueError(f"bone {nodes[i]['name']} has a rest scale")
        base = np.eye(4)
        i = up[roots[0]]
        while i >= 0:
            n = nodes[i]
            m = np.eye(4)
            m[:3, :3] = qto_matrix(np.array(n.get("rotation", (0, 0, 0, 1)))) * np.array(n.get("scale", (1, 1, 1)))
            m[:3, 3] = n.get("translation", (0, 0, 0))
            base, i = m @ base, up[i]
        return cls([nodes[i]["name"] for i in order], [at.get(up[i], -1) for i in order],
                   [nodes[i].get("translation", (0, 0, 0)) for i in order],
                   [nodes[i].get("rotation", (0, 0, 0, 1)) for i in order], base)

    def fk(self, q, t=None):
        """Global joint positions (F, J, 3) and rotations (F, J, 4) from local ones.

        `q` is (F, J, 4); `t` is (F, J, 3) or None for the rest offsets."""
        q = np.asarray(q, float)
        frames = len(q)
        if t is None:
            t = np.broadcast_to(self.rest_t, (frames,) + self.rest_t.shape)
        pos, rot = np.empty((frames, len(self.names), 3)), np.empty((frames, len(self.names), 4))
        base_q, base_t = qfrom_matrix(self.base[:3, :3]), self.base[:3, 3]
        for j, p in enumerate(self.parents):
            pq, pt = (base_q, base_t) if p < 0 else (rot[:, p], pos[:, p])
            rot[:, j] = qmul(np.broadcast_to(pq, (frames, 4)), q[:, j])
            pos[:, j] = pt + qrot(pq, t[:, j])
        return pos, rot

    def rest_global(self):
        pos, rot = self.fk(self.rest_q[None])
        return pos[0], rot[0]


class Clip:
    """A uniformly sampled clip: local rotations of all bones + local translations."""

    def __init__(self, name, fps, q, t, bones, loop=False):
        self.name, self.fps, self.bones, self.loop = name, float(fps), list(bones), loop
        self.q, self.t = np.array(q, float), np.array(t, float)

    def __len__(self):
        return len(self.q)

    @property
    def length(self):
        return (len(self.q) - 1) / self.fps

    def copy(self, name=None):
        return Clip(name or self.name, self.fps, self.q, self.t, self.bones, self.loop)


def clip_names(gltf):
    return [a["name"] for a in gltf.data.get("animations", [])]


def _sample(times, values, at, kind, step):
    if kind == "rotation":
        values = qcontinuous(qnorm(values.astype(float))[:, None])[:, 0]
    i = np.clip(np.searchsorted(times, at + 1e-5, side="right") - 1, 0, len(times) - 1)
    k = np.minimum(i + 1, len(times) - 1)
    if step:
        return values[i]
    span = np.where(times[k] > times[i], times[k] - times[i], 1.0)
    f = np.clip((at - times[i]) / span, 0.0, 1.0)
    if kind == "rotation":
        return qslerp(values[i], values[k], f)
    return values[i] + (values[k] - values[i]) * f[:, None]


def read_clip(gltf, name, rig, fps=None):
    """Sample one animation at `fps` (default: the file's own key rate)."""
    data = gltf.data
    anim = next((a for a in data.get("animations", []) if a["name"] == name), None)
    if anim is None:
        raise KeyError(f"{gltf.path}: no clip {name!r}; it has {clip_names(gltf)}")
    keys = [gltf.read(s["input"]).astype(float) for s in anim["samplers"]]
    end = max(k[-1] for k in keys)
    if fps is None:
        fps = round(1.0 / min(np.diff(k).min() for k in keys if len(k) > 1 and np.diff(k).min() > 0))
    count = int(round(end * fps)) + 1
    at = np.arange(count) / fps
    q = np.broadcast_to(rig.rest_q, (count,) + rig.rest_q.shape).copy()
    t = np.broadcast_to(rig.rest_t, (count,) + rig.rest_t.shape).copy()
    for channel in anim["channels"]:
        path, bone = channel["target"]["path"], data["nodes"][channel["target"]["node"]].get("name")
        if bone not in rig.index or path not in ("rotation", "translation"):
            continue
        sampler = anim["samplers"][channel["sampler"]]
        mode = sampler.get("interpolation", "LINEAR")
        if mode == "CUBICSPLINE":
            raise ValueError("cubic spline clips are not supported; export them sampled")
        # A STEP track with two equal keys is just the exporter's way to write a constant.
        out = _sample(keys[channel["sampler"]], gltf.read(sampler["output"]), at, path, mode == "STEP")
        (q if path == "rotation" else t)[:, rig.index[bone]] = out
    return Clip(name, fps, qcontinuous(q), t, rig.names)


TRANSLATED = ("root", "DEF-hips")


def write_clip(gltf, clip, skip=("weapon_r",), digits=None):
    """Append a clip: rotation for every bone, translation only for root and hips."""
    data = gltf.data
    node_of = {n.get("name"): i for i, n in enumerate(data["nodes"])}
    times = np.arange(len(clip)) / clip.fps
    full = gltf.add(times.astype(np.float32), "SCALAR", bounds=True)
    ends = gltf.add(times[[0, -1]].astype(np.float32), "SCALAR", bounds=True)
    anim = {"name": clip.name, "channels": [], "samplers": []}
    for path, source in (("rotation", clip.q), ("translation", clip.t)):
        for j, bone in enumerate(clip.bones):
            if bone in skip or bone not in node_of or (path == "translation" and bone not in TRANSLATED):
                continue
            keys = source[:, j].astype(np.float32)
            constant = np.abs(keys - keys[0]).max() < 1e-6
            if constant:
                keys = keys[[0, 0]]
            out = gltf.add(keys, "VEC4" if path == "rotation" else "VEC3")
            anim["samplers"].append({"input": ends if constant else full, "output": out, "interpolation": "LINEAR"})
            anim["channels"].append({"sampler": len(anim["samplers"]) - 1,
                                     "target": {"node": node_of[bone], "path": path}})
    data.setdefault("animations", []).append(anim)


def add_joint(gltf, name, parent, translation, rotation, skin=0):
    """Add a bone to the skin (all skins that contain the parent)."""
    nodes = gltf.data["nodes"]
    parent_index = gltf.node(parent)
    nodes.append({"name": name, "translation": [round(float(v), 6) for v in translation],
                  "rotation": [float(np.float32(v)) for v in rotation]})
    new = len(nodes) - 1
    nodes[parent_index].setdefault("children", []).append(new)
    local = np.eye(4)
    local[:3, :3], local[:3, 3] = qto_matrix(qnorm(np.array(rotation, float))), translation
    for s in gltf.data["skins"]:
        if parent_index not in s["joints"]:
            continue
        ibm = gltf.read(s["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)
        bind_parent = np.linalg.inv(ibm[s["joints"].index(parent_index)])
        full = np.concatenate([ibm, np.linalg.inv(bind_parent @ local)[None]])
        full[:, 3] = (0, 0, 0, 1)
        s["joints"].append(new)
        s["inverseBindMatrices"] = gltf.add(full.transpose(0, 2, 1).reshape(-1, 16), "MAT4")
    return new


def drop_nodes(gltf, names):
    """Remove leaf nodes by name (e.g. stray helper meshes) and fix all indices."""
    data = gltf.data
    gone = {i for i, n in enumerate(data["nodes"]) if n.get("name") in names}
    remap, k = {}, 0
    for i in range(len(data["nodes"])):
        if i not in gone:
            remap[i], k = k, k + 1
    data["nodes"] = [n for i, n in enumerate(data["nodes"]) if i not in gone]
    for box, key in [(n, "children") for n in data["nodes"]] + [(s, "nodes") for s in data["scenes"]]:
        if key in box:
            box[key] = [remap[i] for i in box[key] if i not in gone]
            if not box[key]:
                del box[key]
    for s in data.get("skins", []):
        s["joints"] = [remap[i] for i in s["joints"]]
        if "skeleton" in s:
            s["skeleton"] = remap[s["skeleton"]]
    for a in data.get("animations", []):
        a["channels"] = [c for c in a["channels"] if c["target"]["node"] not in gone]
        for c in a["channels"]:
            c["target"]["node"] = remap[c["target"]["node"]]


def strip_meshes(gltf):
    """Leave only the skeleton: no meshes, materials, images or clips."""
    data = gltf.data
    data["animations"] = []
    drop_nodes(gltf, {n["name"] for n in data["nodes"] if "mesh" in n})
    for key in ("meshes", "materials", "textures", "images", "samplers"):
        data.pop(key, None)

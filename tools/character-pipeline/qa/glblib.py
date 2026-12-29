"""Read, sample and write glTF 2.0 files with numpy only (no Blender, no engine).

Shared by validate_character.py, anim_metrics.py and run_godot_check.py.

Conventions: glTF space (+Y up, metres, the character faces +Z), quaternions are (x, y, z, w),
matrices are column-vector 4x4 (numpy arrays [..., row, column]).
"""

import base64
import json
import struct
from pathlib import Path
from urllib.parse import unquote

import numpy as np

HERE = Path(__file__).resolve().parent
COMPONENT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
TRACK_WIDTH = {"translation": 3, "rotation": 4, "scale": 3}

# What demo 02 loads (see the asset contract). Looping clips must wrap without a pop.
REQUIRED_CLIPS = ["idle", "walk", "run", "jump_start", "fall", "land", "attack_1"]
OPTIONAL_CLIPS = ["attack_2"]
LOOPING_CLIPS = ["idle", "walk", "run", "fall", "sprint", "sword_idle"]


class GlbError(Exception):
    """The file cannot be read as glTF 2.0; the message says why."""


def canonical_rig():
    """The canonical skeleton (Quaternius UAL): {"bones": [{name, parent, translation, rotation, position}]}."""
    return json.loads((HERE / "canonical_rig.json").read_text())


# --- quaternions and matrices ----------------------------------------------------------------------

def quat_matrix(q):
    """[..., 4] quaternions (x, y, z, w) -> [..., 3, 3]."""
    q = np.asarray(q, float)
    x, y, z, w = np.moveaxis(q / np.maximum(np.linalg.norm(q, axis=-1, keepdims=True), 1e-12), -1, 0)
    return np.stack([
        np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
        np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
        np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], -2)


def matrix_quat(m):
    """One 3x3 rotation matrix -> quaternion (x, y, z, w)."""
    m = np.asarray(m, float)
    k = np.array([
        [m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0],
        [m[1, 0] + m[0, 1], m[1, 1] - m[0, 0] - m[2, 2], 0, 0],
        [m[2, 0] + m[0, 2], m[2, 1] + m[1, 2], m[2, 2] - m[0, 0] - m[1, 1], 0],
        [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], m[0, 0] + m[1, 1] + m[2, 2]]]) / 3
    return np.linalg.eigh(k)[1][:, -1]


def quat_angle(a, b):
    """Angle in degrees between orientations a and b (sign of the quaternion does not matter)."""
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    # The chord form stays accurate for tiny angles, where arccos(dot) does not.
    chord = np.minimum(np.linalg.norm(a - b, axis=-1), np.linalg.norm(a + b, axis=-1))
    return np.degrees(4 * np.arcsin(np.clip(chord / 2, 0, 1)))


def slerp(a, b, t):
    """Shortest-path interpolation; a, b [n, 4], t [n]."""
    dot = np.einsum("ij,ij->i", a, b)
    b = np.where(dot[:, None] < 0, -b, b)
    angle = np.arccos(np.clip(np.abs(dot), 0, 1))
    near = angle < 1e-4
    s = np.where(near, 1, np.sin(angle))
    wa = np.where(near, 1 - t, np.sin((1 - t) * angle) / s)
    wb = np.where(near, t, np.sin(t * angle) / s)
    out = wa[:, None] * a + wb[:, None] * b
    return out / np.linalg.norm(out, axis=1, keepdims=True)


def compose(t, r, s):
    """Translation, rotation, scale arrays -> [..., 4, 4]."""
    t, r, s = (np.asarray(v, float) for v in (t, r, s))
    m = np.zeros(t.shape[:-1] + (4, 4))
    m[..., :3, :3] = quat_matrix(r) * s[..., None, :]
    m[..., :3, 3] = t
    m[..., 3, 3] = 1
    return m


# --- the file --------------------------------------------------------------------------------------

class Glb:
    """A parsed .glb or .gltf: JSON document, buffers, node tree, clips."""

    def __init__(self, path):
        self.path = Path(path)
        data = self.path.read_bytes()
        self.size = len(data)
        self.is_binary = data[:4] == b"glTF"
        chunk = None
        if self.is_binary:
            if len(data) < 20:
                raise GlbError("file ends inside the GLB header")
            version, length = struct.unpack_from("<II", data, 4)
            if version != 2:
                raise GlbError(f"GLB container version {version}, expected 2")
            if length != len(data):
                raise GlbError(f"GLB header says {length} bytes, the file has {len(data)} (truncated?)")
            offset, chunks = 12, {}
            while offset + 8 <= len(data):
                size, kind = struct.unpack_from("<I4s", data, offset)
                chunks.setdefault(kind, data[offset + 8:offset + 8 + size])
                offset += 8 + size
            if b"JSON" not in chunks:
                raise GlbError("no JSON chunk")
            text, chunk = chunks[b"JSON"], chunks.get(b"BIN\0")
        else:
            text = data
        try:
            self.doc = json.loads(text)
        except ValueError as error:
            raise GlbError(f"not a glTF file: {error}") from None
        self.external = []
        self.buffers = [self._buffer(i, b, chunk) for i, b in enumerate(self.doc.get("buffers", []))]
        self._cache = {}
        self.nodes = self.doc.get("nodes", [])
        self.names = [n.get("name", f"node_{i}") for i, n in enumerate(self.nodes)]
        self.index = {}
        for i, name in enumerate(self.names):
            self.index.setdefault(name, i)
        self.parent = [-1] * len(self.nodes)
        for i, node in enumerate(self.nodes):
            for child in node.get("children", []):
                self.parent[child] = i
        self.order = self._topological()
        rest = [self._rest(n) for n in self.nodes]
        self.rest_t, self.rest_r, self.rest_s = (
            np.array([r[k] for r in rest], float).reshape(-1, w) for k, w in enumerate((3, 4, 3)))
        self.clips = {}
        for i, animation in enumerate(self.doc.get("animations", [])):
            name = animation.get("name", f"animation_{i}")
            self.clips.setdefault(name, Clip(self, name, animation))

    def _buffer(self, i, info, chunk):
        uri = info.get("uri")
        if uri is None:
            if i or chunk is None:
                raise GlbError(f"buffer {i} has no data")
            return chunk
        if uri.startswith("data:"):
            return base64.b64decode(uri.split(",", 1)[1])
        self.external.append(uri)
        return (self.path.parent / unquote(uri)).read_bytes()

    def _topological(self):
        order, seen = [], set()
        stack = [i for i, p in enumerate(self.parent) if p < 0][::-1]
        while stack:
            i = stack.pop()
            if i in seen:
                raise GlbError(f"node {i} is reached twice: the node graph is not a tree")
            seen.add(i)
            order.append(i)
            stack.extend(self.nodes[i].get("children", [])[::-1])
        if len(order) != len(self.nodes):
            raise GlbError("the node graph has a cycle")
        return order

    @staticmethod
    def _rest(node):
        if "matrix" in node:
            m = np.array(node["matrix"], float).reshape(4, 4).T
            s = np.linalg.norm(m[:3, :3], axis=0)
            return m[:3, 3], matrix_quat(m[:3, :3] / s), s
        return node.get("translation", [0, 0, 0]), node.get("rotation", [0, 0, 0, 1]), node.get("scale", [1, 1, 1])

    def accessor(self, i):
        """Accessor data as [count, width] (scalars [count]); normalized integers become floats."""
        if i in self._cache:
            return self._cache[i]
        info = self.doc["accessors"][i]
        dtype, width = COMPONENT[info["componentType"]], WIDTH[info["type"]]
        out = np.zeros((info["count"], width), dtype)
        if "bufferView" in info:
            out = self._view(info["bufferView"], info.get("byteOffset", 0), dtype, info["count"], width)
        if "sparse" in info:
            sparse = info["sparse"]
            where = self._view(sparse["indices"]["bufferView"], sparse["indices"].get("byteOffset", 0),
                               COMPONENT[sparse["indices"]["componentType"]], sparse["count"], 1)[:, 0]
            out = out.copy()
            out[where] = self._view(sparse["values"]["bufferView"], sparse["values"].get("byteOffset", 0),
                                    dtype, sparse["count"], width)
        if info.get("normalized"):
            out = np.maximum(out / float(np.iinfo(dtype).max), -1.0)
        out = out[:, 0] if width == 1 else out
        self._cache[i] = out
        return out

    def _view(self, view_index, offset, dtype, count, width):
        view = self.doc["bufferViews"][view_index]
        size = np.dtype(dtype).itemsize * width
        stride = view.get("byteStride", size)
        start = view.get("byteOffset", 0) + offset
        raw = np.frombuffer(self.buffers[view["buffer"]], np.uint8)
        if count and start + stride * (count - 1) + size > len(raw):
            raise GlbError(f"bufferView {view_index} runs past the end of its buffer")
        rows = start + stride * np.arange(count)[:, None] + np.arange(size)[None]
        return np.ascontiguousarray(raw[rows]).view(dtype).reshape(count, width)

    def image_bytes(self, image):
        """(bytes, embedded?) of an image entry; bytes is None when an external file is missing."""
        if "bufferView" in image:
            view = self.doc["bufferViews"][image["bufferView"]]
            start = view.get("byteOffset", 0)
            return self.buffers[view["buffer"]][start:start + view["byteLength"]], True
        uri = image.get("uri", "")
        if uri.startswith("data:"):
            return base64.b64decode(uri.split(",", 1)[1]), True
        path = self.path.parent / unquote(uri)
        return (path.read_bytes() if path.is_file() else None), False

    def global_matrices(self, t=None, r=None, s=None):
        """World matrices [..., node, 4, 4] from local transforms (default: the rest pose)."""
        local = compose(self.rest_t if t is None else t, self.rest_r if r is None else r,
                        self.rest_s if s is None else s)
        out = local.copy()
        for i in self.order:
            if self.parent[i] >= 0:
                out[..., i, :, :] = out[..., self.parent[i], :, :] @ local[..., i, :, :]
        return out

    def joints(self):
        """Node indices of all joints of all skins, in skin order, without repeats."""
        out = []
        for skin in self.doc.get("skins", []):
            out += [j for j in skin["joints"] if j not in out]
        return out

    def primitives(self):
        """Yields (node index, skin index or None, mesh, primitive) for every drawn primitive."""
        for i, node in enumerate(self.nodes):
            if "mesh" in node:
                mesh = self.doc["meshes"][node["mesh"]]
                for primitive in mesh["primitives"]:
                    yield i, node.get("skin"), mesh, primitive

    def triangles(self, primitive):
        """[n, 3] vertex indices of a triangle primitive."""
        if "indices" in primitive:
            index = self.accessor(primitive["indices"]).astype(np.int64)
        else:
            index = np.arange(self.doc["accessors"][primitive["attributes"]["POSITION"]]["count"])
        return index[:len(index) // 3 * 3].reshape(-1, 3)

    def vertices(self, node, skin, primitive, world):
        """World positions of a primitive's vertices for node matrices `world` [node, 4, 4]."""
        points = self.accessor(primitive["attributes"]["POSITION"]).astype(float)
        points = np.concatenate([points, np.ones((len(points), 1))], 1)
        if skin is None or "JOINTS_0" not in primitive["attributes"]:
            return (points @ world[node].T)[:, :3]
        info = self.doc["skins"][skin]
        bind = world[info["joints"]] @ self.inverse_bind(info)
        out = np.zeros((len(points), 3))
        for k in range(2):
            if f"JOINTS_{k}" in primitive["attributes"]:
                joints = self.accessor(primitive["attributes"][f"JOINTS_{k}"])
                weights = self.accessor(primitive["attributes"][f"WEIGHTS_{k}"])
                for c in range(4):
                    used = np.nonzero(weights[:, c])[0]
                    m = bind[np.minimum(joints[used, c], len(bind) - 1)]
                    out[used] += weights[used, c, None] * np.einsum("nij,nj->ni", m[:, :3], points[used])
        return out

    def inverse_bind(self, skin):
        if "inverseBindMatrices" not in skin:
            return np.tile(np.eye(4), (len(skin["joints"]), 1, 1))
        return self.accessor(skin["inverseBindMatrices"]).astype(float).reshape(-1, 4, 4).transpose(0, 2, 1)

    def write(self, path):
        """Writes a self-contained .glb (all buffers and images packed into one chunk)."""
        doc = json.loads(json.dumps(self.doc))
        blob, offsets = bytearray(), []
        for data in self.buffers:
            blob += b"\0" * (-len(blob) % 4)
            offsets.append(len(blob))
            blob += data
        for view in doc.get("bufferViews", []):
            view["byteOffset"] = view.get("byteOffset", 0) + offsets[view["buffer"]]
            view["buffer"] = 0
        for image in doc.get("images", []):
            if "uri" in image:
                data, _ = self.image_bytes(image)
                if data is None:
                    raise GlbError(f"image file {image['uri']} is missing")
                blob += b"\0" * (-len(blob) % 4)
                doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)})
                blob += data
                image["bufferView"] = len(doc["bufferViews"]) - 1
                image["mimeType"] = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
                del image["uri"]
        blob += b"\0" * (-len(blob) % 4)
        doc["buffers"] = [{"byteLength": len(blob)}]
        text = json.dumps(doc, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        Path(path).write_bytes(
            struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(blob))
            + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))

    def add_accessor(self, array, kind):
        """Appends float32 data (used to build test files); returns the accessor index."""
        array = np.ascontiguousarray(array, np.float32)
        self.buffers.append(array.tobytes())
        self.doc["buffers"].append({"byteLength": array.nbytes})
        self.doc["bufferViews"].append({"buffer": len(self.buffers) - 1, "byteLength": array.nbytes})
        info = {"bufferView": len(self.doc["bufferViews"]) - 1, "componentType": 5126,
                "count": len(array), "type": kind}
        if kind in ("SCALAR", "VEC3"):
            flat = array.reshape(len(array), -1)
            info["min"], info["max"] = flat.min(0).tolist(), flat.max(0).tolist()
        self.doc["accessors"].append(info)
        return len(self.doc["accessors"]) - 1


class Clip:
    """One named animation. `tracks` maps (node index, path) to (key times, values, interpolation)."""

    def __init__(self, glb, name, animation):
        self.glb, self.name, self.tracks, self.other_paths = glb, name, {}, []
        for channel in animation["channels"]:
            target, sampler = channel["target"], animation["samplers"][channel["sampler"]]
            if target["path"] not in TRACK_WIDTH or "node" not in target:
                self.other_paths.append(target["path"])
                continue
            times = np.atleast_1d(glb.accessor(sampler["input"])).astype(float)
            values = glb.accessor(sampler["output"]).astype(float)
            self.tracks[target["node"], target["path"]] = (times, values, sampler.get("interpolation", "LINEAR"))
        self.start = min((t[0][0] for t in self.tracks.values()), default=0.0)
        self.end = max((t[0][-1] for t in self.tracks.values()), default=0.0)
        self.length = self.end  # engines play from t = 0

    def nodes(self, path):
        return {n for n, p in self.tracks if p == path}

    def key_values(self, node, path):
        """Values at the keys (tangents of cubic splines removed)."""
        times, values, mode = self.tracks[node, path]
        return values.reshape(len(times), 3, -1)[:, 1] if mode == "CUBICSPLINE" else values

    def frame_times(self):
        """(times, fps): the clip's own sampling grid, taken from its most densely keyed track."""
        keys = max((t[0] for t in self.tracks.values()), key=len, default=np.zeros(1))
        if len(keys) < 3:
            count = max(2, int(round(self.length * 30)) + 1)
            return np.linspace(0, self.length, count), 0.0
        step = float(np.median(np.diff(keys)))
        count = max(2, int(round(self.length / step)) + 1)
        return np.linspace(0, self.length, count), 1 / step

    def sample(self, times):
        """Local transforms at `times`: (t [f, node, 3], r [f, node, 4], s [f, node, 3])."""
        times = np.atleast_1d(np.asarray(times, float))
        out = {"translation": self.glb.rest_t, "rotation": self.glb.rest_r, "scale": self.glb.rest_s}
        out = {k: np.repeat(v[None], len(times), 0).copy() for k, v in out.items()}
        for (node, path), track in self.tracks.items():
            out[path][:, node] = self._interpolate(track, times, path == "rotation")
        return out["translation"], out["rotation"], out["scale"]

    @staticmethod
    def _interpolate(track, times, rotation):
        keys, values, mode = track
        n = len(keys)
        if n == 1:
            return np.repeat(values[1:2] if mode == "CUBICSPLINE" else values, len(times), 0)
        # A sample within a microsecond of a key takes that key, so float32 key times do not matter.
        i = np.clip(np.searchsorted(keys, times + 1e-6, "right") - 1, 0, n - 2)
        span = np.maximum(keys[i + 1] - keys[i], 1e-9)
        u = np.clip((times - keys[i]) / span, 0, 1)
        if mode == "STEP":
            return values[np.where(times + 1e-6 >= keys[i + 1], i + 1, i)]
        if mode == "CUBICSPLINE":
            v = values.reshape(n, 3, -1)
            u, dt = u[:, None], span[:, None]
            out = ((2 * u**3 - 3 * u**2 + 1) * v[i, 1] + dt * (u**3 - 2 * u**2 + u) * v[i, 2]
                   + (-2 * u**3 + 3 * u**2) * v[i + 1, 1] + dt * (u**3 - u**2) * v[i + 1, 0])
            return out / np.linalg.norm(out, axis=1, keepdims=True) if rotation else out
        if rotation:
            return slerp(values[i], values[i + 1], u)
        return values[i] * (1 - u[:, None]) + values[i + 1] * u[:, None]

    def world(self, times):
        """World matrices [frame, node, 4, 4] at `times`."""
        return self.glb.global_matrices(*self.sample(times))


# --- reporting -------------------------------------------------------------------------------------

class Report:
    """Collects PASS / WARN / FAIL / INFO lines, prints them as a table and decides the exit code."""

    def __init__(self):
        self.rows = []

    def add(self, status, area, check, detail=""):
        self.rows.append({"status": status, "area": area, "check": check, "detail": str(detail)})

    def check(self, good, area, check, detail="", bad="FAIL"):
        self.add("PASS" if good else bad, area, check, detail)
        return good

    def count(self, status):
        return sum(r["status"] == status for r in self.rows)

    def table(self):
        wide = max([len(r["check"]) for r in self.rows] + [0])
        lines, area = [], None
        for r in self.rows:
            if r["area"] != area:
                area = r["area"]
                lines.append(f"[{area}]")
            lines.append(f"  {r['status']:<4}  {r['check']:<{wide}}  {r['detail']}".rstrip())
        return "\n".join(lines)

    def summary(self):
        return f"{self.count('PASS')} passed, {self.count('WARN')} warnings, {self.count('FAIL')} failed"


def parse_pairs(text, convert=str):
    """"a=1,b=2" -> {"a": convert("1"), "b": convert("2")}."""
    out = {}
    for item in filter(None, (text or "").split(",")):
        name, _, value = item.partition("=")
        if not value:
            raise SystemExit(f"expected name=value, got {item!r}")
        out[name.strip()] = convert(value.strip())
    return out


def rename_clips(glb, mapping):
    """Lets the tools judge files with other clip names: mapping is {contract name: name in the file}."""
    for new, old in mapping.items():
        if old not in glb.clips:
            raise SystemExit(f"--map {new}={old}: no such clip; the file has {', '.join(glb.clips) or 'none'}")
        glb.clips[new] = glb.clips.pop(old)
        glb.clips[new].name = new


def names(items, limit=8):
    """Short readable list: 'a, b, c and 4 more'."""
    items = list(items)
    more = f" and {len(items) - limit} more" if len(items) > limit else ""
    return ", ".join(map(str, items[:limit])) + more

"""Makes assets/placeholder/stickman.glb and stickman.json: a jointed wooden figure, 1.8 m tall.

    /opt/venvs/asset-pipeline/bin/python tools/make_stickman.py        (needs only numpy)

It is the game's character when no warrior model is there, a proof that no code depends on the
warrior's bone names, and a test model with known numbers: its walk, run and sprint are computed
from foot targets, so a planted foot moves backward at exactly SPEEDS and the metrics in
scripts/player/visual/clip_metrics.gd can be checked against that.

The glTF file is written directly (no Blender): every bone but weapon_r rests with an identity
rotation, so a pose can be written down as plain directions. Space: metres, +Y up, the figure
faces +Z, its left is +X. Clips are sampled at 30 frames per second, which is the rate Godot
resamples to on import.
"""
import json
import struct
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "assets" / "placeholder"
FPS = 30

# Ground speed (m/s), cycle length (frames), share of the cycle a foot stays planted, hip drop (m).
GAITS = {
    "walk": dict(speed=1.2, frames=27, duty=0.58, drop=0.07, lift=0.11, lean=3, arm=24, elbow=18, bob=0.018),
    "run": dict(speed=3.0, frames=18, duty=0.35, drop=0.095, lift=0.30, lean=11, arm=42, elbow=80, bob=0.035),
    "sprint": dict(speed=5.0, frames=15, duty=0.28, drop=0.13, lift=0.42, lean=20, arm=58, elbow=95, bob=0.045),
}

# Joint: parent, position in the rest pose. Arms hang down; the ankle is 8 cm above the ground.
ANKLE = 0.08
THIGH, SHIN = 0.42, 0.42
UPPER_ARM, FOREARM = 0.29, 0.27
JOINTS = {
    "base": (None, (0, 0, 0)),
    "pelvis": ("base", (0, 0.95, 0)),
    "chest": ("pelvis", (0, 1.08, 0)),
    "skull": ("chest", (0, 1.52, 0)),
    "arm_l": ("chest", (0.21, 1.42, 0)),
    "forearm_l": ("arm_l", (0.21, 1.42 - UPPER_ARM, 0)),
    "arm_r": ("chest", (-0.21, 1.42, 0)),
    "forearm_r": ("arm_r", (-0.21, 1.42 - UPPER_ARM, 0)),
    "weapon_r": ("forearm_r", (-0.21, 1.42 - UPPER_ARM - FOREARM, 0)),
    "leg_l": ("pelvis", (0.1, ANKLE + THIGH + SHIN, 0)),
    "shin_l": ("leg_l", (0.1, ANKLE + SHIN, 0)),
    "ankle_l": ("shin_l", (0.1, ANKLE, 0)),
    "leg_r": ("pelvis", (-0.1, ANKLE + THIGH + SHIN, 0)),
    "shin_r": ("leg_r", (-0.1, ANKLE + SHIN, 0)),
    "ankle_r": ("shin_r", (-0.1, ANKLE, 0)),
}
NAMES = list(JOINTS)
REST = {name: np.array(position, float) for name, (_, position) in JOINTS.items()}


# --- small vector helpers -------------------------------------------------------------------

def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def rot(axis, degrees):
    x, y, z = unit(axis)
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + s * k + (1 - c) * k @ k


def euler(pitch=0.0, yaw=0.0, roll=0.0):
    """Degrees. Pitch > 0 bends forward, yaw > 0 turns to the figure's left, roll > 0 leans to its right."""
    return rot((0, 1, 0), yaw) @ rot((1, 0, 0), pitch) @ rot((0, 0, 1), roll)


def direction(yaw, elevation):
    """Unit vector: yaw 0 is forward, +90 the figure's left, -90 its right; elevation is up."""
    y, e = np.radians(yaw), np.radians(elevation)
    return np.array([np.sin(y) * np.cos(e), np.sin(e), np.cos(y) * np.cos(e)])


def hang(down, side):
    """Rotation of a limb whose rest direction is -Y: point it along `down`, keep its X near `side`."""
    y = -unit(down)
    x = unit(np.asarray(side, float) - np.dot(side, y) * y)
    return np.column_stack([x, y, np.cross(x, y)])


def blade(along, edge):
    """Rotation of weapon_r: +Y (the blade) along `along`, +X (the cutting edge) near `edge`."""
    y = unit(along)
    x = unit(np.asarray(edge, float) - np.dot(edge, y) * y)
    return np.column_stack([x, y, np.cross(x, y)])


def quat(m):
    """Rotation matrix to (x, y, z, w)."""
    w = np.sqrt(max(0.0, 1 + m[0, 0] + m[1, 1] + m[2, 2])) / 2
    if w > 0.1:
        return np.array([m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], 4 * w * w]) / (4 * w)
    i = int(np.argmax(np.diag(m)))
    j, k = (i + 1) % 3, (i + 2) % 3
    q = np.zeros(4)
    q[i] = np.sqrt(max(0.0, 1 + m[i, i] - m[j, j] - m[k, k])) / 2
    q[j] = (m[j, i] + m[i, j]) / (4 * q[i])
    q[k] = (m[k, i] + m[i, k]) / (4 * q[i])
    q[3] = (m[k, j] - m[j, k]) / (4 * q[i])
    return q


def keyed(t, *keys):
    """Smooth curve through (time, value) keys, at rest at both ends, no overshoot (monotone cubic)."""
    times = np.array([k[0] for k in keys], float)
    values = np.array([k[1] for k in keys], float)
    slopes = np.diff(values) / np.diff(times)
    tangents = np.zeros(len(keys))
    for i in range(1, len(keys) - 1):
        if slopes[i - 1] * slopes[i] > 0:
            tangents[i] = 2 / (1 / slopes[i - 1] + 1 / slopes[i])
    i = int(np.clip(np.searchsorted(times, t, side="right") - 1, 0, len(keys) - 2))
    h = times[i + 1] - times[i]
    u = np.clip((t - times[i]) / h, 0, 1)
    return ((1 + 2 * u) * (1 - u) ** 2 * values[i] + u * (1 - u) ** 2 * h * tangents[i]
            + u * u * (3 - 2 * u) * values[i + 1] + u * u * (u - 1) * h * tangents[i + 1])


# --- poses ----------------------------------------------------------------------------------

REST_BLADE = blade((0, 0.25, 1), (0, -1, 0))  # arm hanging, blade forward and a little up


class Pose:
    """Model-space rotations of the bones plus the pelvis offset; limbs are set by targets."""

    def __init__(self, pelvis_offset=(0, 0, 0), pelvis=np.eye(3), chest=np.eye(3), skull=np.eye(3)):
        self.offset = np.asarray(pelvis_offset, float)
        self.turn = {"base": np.eye(3), "pelvis": pelvis, "chest": chest, "skull": skull}

    def place(self, joint):
        """Model-space position of a joint whose ancestors are already set."""
        parent, position = JOINTS[joint]
        if parent is None:
            return REST[joint]
        if joint == "pelvis":
            return REST[joint] + self.offset
        return self.place(parent) + self.turn[parent] @ (REST[joint] - REST[parent])

    def leg(self, side, ankle, toe_pitch=0.0):
        """Two-bone IK: brings the ankle to a model-space point, knee forward."""
        hip = self.place("leg_" + side)
        to = np.asarray(ankle, float) - hip
        reach = np.linalg.norm(to)
        assert reach < THIGH + SHIN, f"leg {side} is {reach:.3f} m long, only {THIGH + SHIN:.3f} m exist"
        lateral = self.turn["pelvis"][:, 0]
        ahead = unit(np.cross(lateral, -unit(to)))  # in the leg plane, towards the knee
        bend = np.degrees(np.arccos((THIGH**2 + reach**2 - SHIN**2) / (2 * THIGH * reach)))
        thigh = np.cos(np.radians(bend)) * unit(to) + np.sin(np.radians(bend)) * ahead
        self.turn["leg_" + side] = hang(thigh, lateral)
        self.turn["shin_" + side] = hang(to - THIGH * thigh, lateral)
        self.turn["ankle_" + side] = rot(lateral, toe_pitch)

    def arm(self, side, upper, fore):
        lateral = self.turn["chest"][:, 0]
        self.turn["arm_" + side] = hang(upper, lateral)
        self.turn["forearm_" + side] = hang(fore, lateral)
        if side == "r":
            self.turn["weapon_r"] = self.turn["forearm_r"] @ REST_BLADE

    def swing_arm(self, side, swing, elbow, spread=9):
        """Arm swung forward by `swing` degrees with a bent elbow, relative to the chest."""
        out = spread if side == "l" else -spread
        chest = self.turn["chest"]
        self.arm(side, chest @ rot((0, 0, 1), out) @ rot((1, 0, 0), -swing) @ (0, -1, 0),
                 chest @ rot((0, 0, 1), out * 0.4) @ rot((1, 0, 0), -swing - elbow) @ (0, -1, 0))

    def locals(self):
        """Joint -> rotation relative to its parent, as quaternions; plus the pelvis translation."""
        out = {}
        for name, (parent, _) in JOINTS.items():
            out[name] = quat(self.turn[name] if parent is None else self.turn[parent].T @ self.turn[name])
        return out, REST["pelvis"] - REST["base"] + self.offset


def gait(name):
    g = GAITS[name]
    length = g["frames"] / FPS
    half = g["speed"] * g["duty"] * length / 2  # the foot is planted from z = +half to z = -half

    def foot(phase):
        """Ankle height above its rest, z and toe pitch; phase 0 is the moment the foot comes down."""
        phase %= 1.0
        if phase <= g["duty"]:
            return 0.0, half - g["speed"] * phase * length, 0.0
        u = (phase - g["duty"]) / (1 - g["duty"])
        air = (1 - g["duty"]) * length
        # Hermite curve that leaves and lands at the ground's speed, so the foot never jerks.
        z = (-half * (1 + 2 * u) * (1 - u) ** 2 + half * u * u * (3 - 2 * u)
             - g["speed"] * air * (u * (1 - u) ** 2 + u * u * (u - 1)))
        up = g["lift"] * np.sin(np.pi * u ** 0.8) ** 2
        return up, z, 55 * g["lift"] / 0.3 * np.sin(np.pi * min(1.0, u * 1.35)) ** 2

    def pose(t):
        phase = t / length
        wave = 2 * np.pi * phase
        # The hips move up and down twice per cycle. A walk is highest over the planted foot, a run
        # is lowest there and highest in flight.
        middle = 0.5 + 0.5 * np.cos(2 * (wave - np.pi * g["duty"]))  # 1 when a foot is under the body
        bob = -g["drop"] - g["bob"] * ((1 - middle) if name == "walk" else middle)
        twist = 6 * np.cos(wave)  # the left hip leads when the left foot lands
        p = Pose((0, bob, 0), euler(g["lean"] * 0.4, -twist), euler(g["lean"], twist * 1.5), euler(g["lean"] * 0.3))
        for side, offset, x in (("l", 0.0, 0.1), ("r", 0.5, -0.1)):
            up, z, toe = foot(phase + offset)
            p.leg(side, (x, ANKLE + up, z), toe)
        swing = g["arm"] * np.cos(wave)
        p.swing_arm("l", -swing, g["elbow"])
        p.swing_arm("r", swing, g["elbow"])
        return p

    return length, pose


STANCE_L, STANCE_R = (0.13, ANKLE, 0.07), (-0.13, ANKLE, -0.08)


def idle(t):
    breath = np.sin(np.pi * t / 2.0) ** 2
    p = Pose((0, -0.025 - 0.006 * breath, 0), euler(0, -6), euler(1.5 + 2 * breath, -3), euler(0, 3))
    p.leg("l", STANCE_L)
    p.leg("r", STANCE_R)
    p.swing_arm("l", 4 + 2 * breath, 14)
    p.swing_arm("r", 6 + 2 * breath, 28)
    return p


def jump_start(t):
    push = keyed(t, (0, 0), (0.1, 1), (0.3, 1))
    tuck = keyed(t, (0, 0), (0.12, 0), (0.3, 1))
    p = Pose((0, -0.13 + 0.10 * push, 0), euler(8), euler(14 - 12 * push), euler(-6 * push))
    p.leg("l", (0.11, ANKLE + 0.24 * tuck, 0.05 + 0.16 * tuck), 12 * tuck)
    p.leg("r", (-0.11, ANKLE + 0.06 * tuck + 0.02, -0.06 - 0.14 * tuck), 40 * tuck)
    p.swing_arm("l", -30 + 95 * push, 40, 12 + 12 * push)
    p.swing_arm("r", -25 + 70 * push, 50, 12 + 14 * push)
    return p


def fall(t):
    sway = np.sin(2 * np.pi * t / 1.0)
    p = Pose((0, 0, 0), euler(4), euler(6 + 2 * sway), euler(4))
    p.leg("l", (0.12, ANKLE + 0.16 + 0.01 * sway, 0.12), 18)
    p.leg("r", (-0.12, ANKLE + 0.10 - 0.01 * sway, -0.12), 28)
    p.swing_arm("l", 15 + 4 * sway, 35, 62 + 4 * sway)
    p.swing_arm("r", 15 - 4 * sway, 35, 58 - 4 * sway)
    return p


def land(t):
    down = keyed(t, (0, 0.35), (0.1, 1), (0.4, 0))
    p = Pose((0, -0.025 - 0.24 * down, -0.02 * down), euler(18 * down, -6), euler(1.5 + 30 * down, -3), euler(10 * down))
    p.leg("l", STANCE_L)
    p.leg("r", STANCE_R)
    p.swing_arm("l", 4 + 10 * down, 14 + 30 * down, 9 + 30 * down)
    p.swing_arm("r", 6 + 10 * down, 28 + 20 * down, 9 + 30 * down)
    return p


def attack(t, mirror):
    """A slanting cut through the front arc, high right to low left; attack_2 (mirror) goes from high left to low right."""
    s = -1 if mirror else 1
    # Yaw of the outstretched arm: wind-up behind the shoulder, cut, follow-through, back to rest.
    arm_yaw = keyed(t, (0, -20), (0.22, -115 * s), (0.27, -110 * s), (0.43, 66 * s), (0.52, 78 * s), (0.8, -20))
    blade_yaw = keyed(t, (0, -5), (0.22, -170 * s), (0.27, -158 * s), (0.43, 92 * s), (0.52, 112 * s), (0.8, -5))
    raise_arm = keyed(t, (0, -68), (0.22, 48), (0.27, 44), (0.43, -30), (0.52, -38), (0.8, -68))
    turn = keyed(t, (0, -3), (0.22, -42 * s), (0.27, -40 * s), (0.43, 38 * s), (0.52, 42 * s), (0.8, -3))
    lunge = keyed(t, (0, 0), (0.18, 0.1), (0.36, 1), (0.5, 1), (0.8, 0))
    step = keyed(t, (0, 0), (0.14, 0), (0.32, 1), (0.52, 1), (0.74, 0), (0.8, 0))
    p = Pose((0, -0.025 - 0.10 * lunge, 0.10 * lunge), euler(4 * lunge, turn * 0.45), euler(2 + 9 * lunge, turn),
             euler(4 * lunge, turn * 0.25))
    p.leg("l", (0.13, ANKLE + 0.28 * step * (1 - step), 0.07 + 0.24 * step))
    p.leg("r", (-0.13, ANKLE, -0.08))
    upper = direction(arm_yaw, raise_arm)
    p.arm("r", upper, direction(arm_yaw + 0.25 * (blade_yaw - arm_yaw), raise_arm + 12 * (1 - lunge) + 8))
    along = direction(blade_yaw, 0.6 * raise_arm + 16 * (1 - lunge))
    settle = keyed(t, (0, 1), (0.16, 0), (0.6, 0), (0.8, 1))  # ends of the clip: the idle grip
    held = p.turn["forearm_r"] @ REST_BLADE
    cut = blade(along, np.cross(np.cross(direction(-90 * s, 48), direction(70 * s, -32)), along))  # edge in the plane of the cut
    p.turn["weapon_r"] = slerp(cut, held, settle)
    p.swing_arm("l", -20 * lunge + 4, 14 + 50 * lunge, 9 + 28 * lunge)
    return p


def slerp(a, b, u):
    q = quat(a.T @ b)
    angle = 2 * np.degrees(np.arctan2(np.linalg.norm(q[:3]), q[3]))
    if angle > 180:
        angle -= 360
    return a if abs(angle) < 1e-6 else a @ rot(q[:3], angle * u)


CLIPS = {
    "idle": (2.0, idle),
    **{name: gait(name) for name in GAITS},
    "jump_start": (0.3, jump_start),
    "fall": (1.0, fall),
    "land": (0.4, land),
    "attack_1": (0.8, lambda t: attack(t, False)),
    "attack_2": (0.8, lambda t: attack(t, True)),
}


# --- mesh -----------------------------------------------------------------------------------

def lathe(bone, material, start, end, profile, flat=1.0, sides=10):
    """A turned part from `start` to `end`: profile is (position 0..1, radius) pairs; `flat` scales Z."""
    start, end = np.array(start, float), np.array(end, float)
    axis = end - start
    frame = hang(-axis, (1, 0, 0) if abs(unit(axis)[0]) < 0.9 else (0, 0, 1))
    length = np.linalg.norm(axis)
    rings = np.array(profile, float)
    slope = np.gradient(rings[:, 1], rings[:, 0] * length)
    points, normals, faces = [], [], []
    for (along, radius), incline in zip(rings, slope):
        for i in range(sides):
            a = 2 * np.pi * i / sides
            points.append(start + frame @ (radius * np.sin(a), along * length, radius * np.cos(a) * flat))
            normals.append(frame @ unit((np.sin(a), -incline, np.cos(a) / flat)))
    for r in range(len(rings) - 1):
        for i in range(sides):
            a, b = r * sides + i, r * sides + (i + 1) % sides
            faces += [(a, b, b + sides), (a, b + sides, a + sides)]
    return bone, material, np.array(points), np.array(normals), np.array(faces)


def limb(r0, r1):
    """Rounded at both ends, tapering from r0 to r1."""
    return [(0, 0.001), (0.02, r0 * 0.6), (0.07, r0 * 0.92), (0.16, r0), (0.6, (r0 + r1) / 2),
            (0.9, r1), (0.97, r1 * 0.72), (1, 0.001)]


def ball(bone, centre, radius):
    c = np.array(centre, float)
    steps = [(0.5 - 0.5 * np.cos(a), radius * max(np.sin(a), 0.01)) for a in np.linspace(0, np.pi, 7)]
    return lathe(bone, 1, c - (0, radius, 0), c + (0, radius, 0), steps)


def body():
    parts = [
        lathe("pelvis", 0, (0, 0.86, 0), (0, 1.07, 0), limb(0.13, 0.12), 0.72, 14),
        lathe("chest", 0, (0, 1.06, 0), (0, 1.50, 0),
              [(0, 0.001), (0.02, 0.07), (0.1, 0.12), (0.5, 0.165), (0.75, 0.19), (0.9, 0.15), (0.97, 0.07), (1, 0.001)], 0.66, 14),
        lathe("chest", 1, (0, 1.46, 0), (0, 1.58, 0), [(0, 0.05), (0.5, 0.045), (1, 0.05)]),
        lathe("skull", 0, (0, 1.54, 0.01), (0, 1.80, 0.01),
              [(0, 0.001), (0.03, 0.035), (0.15, 0.062), (0.4, 0.082), (0.65, 0.09), (0.83, 0.075), (0.95, 0.042), (1, 0.001)], 1.15, 14),
        lathe("skull", 1, (0, 1.665, 0.09), (0, 1.655, 0.145), [(0, 0.026), (0.7, 0.018), (1, 0.001)]),  # nose: which way it faces
    ]
    for side, x in (("l", 1), ("r", -1)):
        shoulder, elbow, hip = REST["arm_" + side], REST["forearm_" + side], REST["leg_" + side]
        knee, ankle = REST["shin_" + side], REST["ankle_" + side]
        parts += [
            ball("arm_" + side, shoulder, 0.062),
            lathe("arm_" + side, 0, shoulder, elbow + (0, 0.02, 0), limb(0.05, 0.04)),
            ball("forearm_" + side, elbow, 0.043),
            lathe("forearm_" + side, 0, elbow - (0, 0.015, 0), elbow - (0, FOREARM - 0.05, 0), limb(0.042, 0.032)),
            ball("forearm_" + side, elbow - (0, FOREARM, 0), 0.052),
            ball("leg_" + side, hip, 0.075),
            lathe("leg_" + side, 0, hip, knee + (0, 0.02, 0), limb(0.075, 0.052)),
            ball("shin_" + side, knee, 0.055),
            lathe("shin_" + side, 0, knee - (0, 0.02, 0), ankle + (0, 0.02, 0), limb(0.055, 0.036)),
            ball("ankle_" + side, ankle, 0.042),
            lathe("ankle_" + side, 0, (0.1 * x, 0.036, -0.075), (0.1 * x, 0.036, 0.18), limb(0.036, 0.034)),
        ]
    return parts


# --- glTF -----------------------------------------------------------------------------------

class Glb:
    def __init__(self):
        self.binary = bytearray()
        self.views, self.accessors = [], []

    def accessor(self, array, kind, component, target=None, bounds=False):
        data = np.ascontiguousarray(array, {5126: "<f4", 5123: "<u2", 5121: "u1"}[component])
        self.binary += b"\0" * (-len(self.binary) % 4)
        view = {"buffer": 0, "byteOffset": len(self.binary), "byteLength": data.nbytes}
        if target:
            view["target"] = target
        self.binary += data.tobytes()
        self.views.append(view)
        entry = {"bufferView": len(self.views) - 1, "componentType": component, "count": len(data), "type": kind}
        if bounds:
            flat = data.reshape(len(data), -1)
            entry["min"], entry["max"] = flat.min(0).tolist(), flat.max(0).tolist()
        self.accessors.append(entry)
        return len(self.accessors) - 1

    def save(self, path, document):
        document = {**document, "bufferViews": self.views, "accessors": self.accessors,
                    "buffers": [{"byteLength": len(self.binary) + -len(self.binary) % 4}]}
        text = json.dumps(document, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        binary = bytes(self.binary) + b"\0" * (-len(self.binary) % 4)
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(binary))
                         + struct.pack("<I4s", len(text), b"JSON") + text
                         + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


def build(path):
    glb = Glb()
    index = {name: i for i, name in enumerate(NAMES)}
    rest_turn = {name: REST_BLADE if name == "weapon_r" else np.eye(3) for name in NAMES}

    nodes = []
    for name, (parent, _) in JOINTS.items():
        node = {"name": name, "translation": (REST[name] - (REST[parent] if parent else 0)).tolist()}
        if name == "weapon_r":
            node["rotation"] = quat(REST_BLADE).tolist()
        children = [index[child] for child, (p, _) in JOINTS.items() if p == name]
        if children:
            node["children"] = children
        nodes.append(node)
    nodes.append({"name": "Stickman", "mesh": 0, "skin": 0})

    primitives = []
    for material in (0, 1):
        parts = [part for part in body() if part[1] == material]
        start = np.cumsum([0] + [len(part[2]) for part in parts])
        count = start[-1]
        joints, weights = np.zeros((count, 4)), np.zeros((count, 4))
        weights[:, 0] = 1
        for part, first in zip(parts, start):
            joints[first:first + len(part[2]), 0] = index[part[0]]
        primitives.append({
            "attributes": {
                "POSITION": glb.accessor(np.vstack([p[2] for p in parts]), "VEC3", 5126, 34962, True),
                "NORMAL": glb.accessor(np.vstack([p[3] for p in parts]), "VEC3", 5126, 34962),
                "JOINTS_0": glb.accessor(joints, "VEC4", 5121, 34962),
                "WEIGHTS_0": glb.accessor(weights, "VEC4", 5126, 34962),
            },
            "indices": glb.accessor(np.concatenate([(p[4] + s).ravel() for p, s in zip(parts, start)]), "SCALAR", 5123, 34963),
            "material": material,
        })
    triangles = sum(glb.accessors[p["indices"]]["count"] for p in primitives) // 3

    inverse = []
    for name in NAMES:  # column-major, as glTF wants it
        m = np.eye(4)
        m[:3, :3] = rest_turn[name].T
        m[:3, 3] = -rest_turn[name].T @ REST[name]
        inverse.append(m.T.ravel())
    skin = {"joints": list(range(len(NAMES))), "skeleton": 0,
            "inverseBindMatrices": glb.accessor(np.array(inverse), "MAT4", 5126)}

    animations = []
    for clip, (length, pose) in CLIPS.items():
        frames = round(length * FPS)
        times = glb.accessor(np.arange(frames + 1) / FPS, "SCALAR", 5126, None, True)
        poses = [pose(i / FPS).locals() for i in range(frames + 1)]
        animation = {"name": clip, "samplers": [], "channels": []}

        def channel(node, path, values, kind):
            animation["samplers"].append({"input": times, "output": glb.accessor(values, kind, 5126)})
            animation["channels"].append({"sampler": len(animation["samplers"]) - 1,
                                          "target": {"node": node, "path": path}})

        for name in NAMES[1:]:  # "base" never moves
            q = np.array([rotation[name] for rotation, _ in poses])
            for i in range(1, len(q)):  # neighbours on the same half of the sphere
                if np.dot(q[i], q[i - 1]) < 0:
                    q[i] = -q[i]
            channel(index[name], "rotation", q, "VEC4")
        channel(index["pelvis"], "translation", np.array([offset for _, offset in poses]), "VEC3")
        animations.append(animation)

    def material(name, colour, roughness):
        return {"name": name, "pbrMetallicRoughness": {"baseColorFactor": [*colour, 1], "metallicFactor": 0,
                                                       "roughnessFactor": roughness}}

    glb.save(path, {
        "asset": {"version": "2.0", "generator": "tools/make_stickman.py"},
        "scene": 0, "scenes": [{"name": "stickman", "nodes": [0, len(nodes) - 1]}], "nodes": nodes,
        "meshes": [{"name": "Stickman", "primitives": primitives}], "skins": [skin], "animations": animations,
        "materials": [material("wood", (0.40, 0.215, 0.095), 0.65), material("joints", (0.07, 0.045, 0.035), 0.5)],
    })
    return triangles


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    count = build(OUT / "stickman.glb")
    (OUT / "stickman.json").write_text(json.dumps({
        "display_name": "Wooden stand-in",
        "height_m": 1.8,
        "walk_speed_m_s": GAITS["walk"]["speed"],
        "run_speed_m_s": GAITS["run"]["speed"],
        "sprint_speed_m_s": GAITS["sprint"]["speed"],
        "attacks": [
            {"clip": "attack_1", "hit_start_s": 0.28, "hit_end_s": 0.43, "recover_s": 0.55},
            {"clip": "attack_2", "hit_start_s": 0.28, "hit_end_s": 0.43, "recover_s": 0.55},
        ],
    }, indent="\t") + "\n")
    print(f"stickman.glb: {(OUT / 'stickman.glb').stat().st_size / 1024:.0f} KB, {count} triangles, "
          f"{len(NAMES)} bones, {len(CLIPS)} clips")

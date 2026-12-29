"""The Clip type, sampling, and writing clips into Blender so that the glTF exporter picks them up."""
from dataclasses import dataclass, field
from typing import Callable

import bpy
from mathutils import Vector

import rifle_spec as S
from anim.rig import IDENTITY


@dataclass
class Clip:
    """`pose(t)` returns {node: (translation offset, rotation offset)} relative to the rest pose, in the parent's
    space. Nodes it leaves out stay at rest. `events` maps an event name to its time in seconds."""
    name: str
    duration: float
    pose: Callable
    loop: bool = False
    events: dict = field(default_factory=dict)

    @property
    def frames(self):
        return round(self.duration * S.FPS)


def sample(clip):
    """[{node: (translation offset, rotation offset)}] for every frame, all animated nodes included."""
    rows = []
    for frame in range(clip.frames + 1):
        pose = clip.pose(frame / S.FPS)
        unknown = set(pose) - set(S.ANIMATED_NODES)
        if unknown:
            raise ValueError(f"{clip.name} moves nodes outside the contract: {unknown}")
        rows.append({node: pose.get(node, (Vector(), IDENTITY.copy())) for node in S.ANIMATED_NODES})
    return rows


def write_clips(nodes, samples):
    """Key every sampled clip on its nodes: one action per clip and node, on an NLA track named after the clip.

    The exporter (NLA_TRACKS mode) merges same-named tracks of different objects into one glTF animation.
    Tracks are muted so the scene stays in the rest pose.
    """
    for clip_name, rows in samples.items():
        for node in S.ANIMATED_NODES:
            obj = nodes[node]
            rest = Vector(obj.location)
            data = obj.animation_data_create()
            data.action = bpy.data.actions.new(f"{clip_name}__{node}")
            previous = IDENTITY
            for frame, row in enumerate(rows):
                offset, rotation = row[node]
                rotation = rotation.copy()
                rotation.make_compatible(previous)      # no sign flips between keys
                previous = rotation
                obj.location, obj.rotation_quaternion = rest + offset, rotation
                obj.keyframe_insert("location", frame=frame)
                obj.keyframe_insert("rotation_quaternion", frame=frame)
            action, slot = data.action, data.action_slot
            data.action = None
            nla = data.nla_tracks.new()
            nla.name = clip_name
            strip = nla.strips.new(clip_name, 0, action)
            strip.action_slot = slot                    # without the slot the strip plays nothing
            nla.mute = True
            obj.location, obj.rotation_quaternion = rest, IDENTITY

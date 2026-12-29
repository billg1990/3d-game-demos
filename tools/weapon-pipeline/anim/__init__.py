"""Code-authored animation for rigid mechanical parts.

curves.py     time curves: easings, keyed tracks, recoil kicks, a spring that follows a target
rig.py        what the clips may know about the weapon: rest poses, axes, travels, pose helpers
clip.py       the Clip type, sampling, and writing clips into Blender NLA tracks
rifle_clips.py  the choreography: idle, fire, reload, draw, inspect
checks.py     numeric checks on the sampled clips (choreography bugs, camera visibility)
"""

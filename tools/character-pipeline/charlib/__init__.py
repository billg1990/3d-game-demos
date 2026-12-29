"""Shared library of the character pipeline (see ../README.md).

Pure numpy (no Blender needed):
    gltf_io   read/write .glb/.gltf, skeletons and animation clips as arrays
    rigdef    the canonical skeleton: weapon_r, grip point, finger names
    motion    clip editing: resample, trim, retime, blend, loop closing
    transfer  clips from one rig to another with the same bone names
    measure   loop wrap error, ground speed, foot slide, blade speed (CLI)
    draw_rig  labelled drawing of a skeleton (CLI)
Needs bpy (Blender as a Python module):
    render    turnarounds, contact sheets, MP4/GIF
"""

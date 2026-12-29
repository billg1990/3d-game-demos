"""Put clips from any library onto any mesh that is skinned to the canonical bone names."""

import numpy as np

from . import gltf_io as g


def leg_length(rig):
    pos, _ = rig.rest_global()
    chain = [pos[rig.index[f"DEF-{b}.L"]] for b in ("thigh", "shin", "foot")]
    return float(np.linalg.norm(chain[1] - chain[0]) + np.linalg.norm(chain[2] - chain[1]))


def missing_bones(have, want):
    return [n for n in want.names if n not in have.index and n != "weapon_r"]


def rest_difference(a, b):
    """Largest rest-orientation (deg, global) and joint-position (m) difference of shared bones."""
    (pa, qa), (pb, qb) = a.rest_global(), b.rest_global()
    both = [n for n in a.names if n in b.index]
    ia, ib = [a.index[n] for n in both], [b.index[n] for n in both]
    angle, dist = g.qangle(qa[ia], qb[ib]), np.linalg.norm(pa[ia] - pb[ib], axis=1)
    return (float(angle.max()), both[int(angle.argmax())]), (float(dist.max()), both[int(dist.argmax())])


def transfer_clip(clip, source, target, log=print):
    """Re-express a clip of rig `source` on rig `target` (same bone names).

    Joints that have the same rest orientation simply copy their keys.  Otherwise the global
    rotation away from the rest pose is transferred, which also handles other bone axes.
    Bones the clip library lacks keep their rest rotation.  The hips travel is scaled by the
    leg-length ratio so that feet still reach the ground."""
    frames = len(clip)
    q = np.broadcast_to(target.rest_q, (frames,) + target.rest_q.shape).copy()
    t = np.broadcast_to(target.rest_t, (frames,) + target.rest_t.shape).copy()
    (_, rest_s), (_, rest_t) = source.rest_global(), target.rest_global()
    (angle, _), _ = rest_difference(source, target)
    if angle < 0.05:
        for name in target.names:
            if name in source.index:
                q[:, target.index[name]] = clip.q[:, source.index[name]]
    else:
        _, rot_s = source.fk(clip.q, clip.t)
        base = g.qfrom_matrix(target.base[:3, :3])
        rot = np.empty_like(q)
        for j, name in enumerate(target.names):
            parent = target.parents[j]
            above = np.broadcast_to(base, (frames, 4)) if parent < 0 else rot[:, parent]
            if name in source.index:
                i = source.index[name]
                delta = g.qmul(rot_s[:, i], np.broadcast_to(g.qinv(rest_s[i]), (frames, 4)))
                rot[:, j] = g.qmul(delta, np.broadcast_to(rest_t[j], (frames, 4)))
                q[:, j] = g.qmul(g.qinv(above), rot[:, j])
            else:
                rot[:, j] = g.qmul(above, q[:, j])
    ratio = leg_length(target) / leg_length(source)
    if abs(ratio - 1) < 1e-4:
        ratio = 1.0
    for name in g.TRANSLATED:
        i, j = source.index.get(name), target.index.get(name)
        if i is None or j is None:
            continue
        # travel relative to rest, turned from the source parent's frame into the target's
        travel = clip.t[:, i] - source.rest_t[i]
        ps, pt = source.parents[i], target.parents[j]
        rs = g.qfrom_matrix(source.base[:3, :3]) if ps < 0 else rest_s[ps]
        rt = g.qfrom_matrix(target.base[:3, :3]) if pt < 0 else rest_t[pt]
        t[:, j] = target.rest_t[j] + g.qrot(g.qmul(g.qinv(rt), rs), travel) * ratio
    return g.Clip(clip.name, clip.fps, g.qcontinuous(q), t, target.names, clip.loop), ratio, angle

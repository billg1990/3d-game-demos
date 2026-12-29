"""What colour does a plant show on average? Used to match grass to the ground texture."""

import numpy as np

from .atlas import SIZE, to_linear, to_srgb


def average(arrays, sheet, low=-1.0, high=9.0, grid=12):
    """Mean of texture x vertex colour over the visible texels, weighted by area, between two heights (linear light)."""
    pos, uv, col, idx = arrays["pos"], arrays["uv"], arrays["col"], arrays["idx"]
    i, j = np.mgrid[0:grid, 0:grid]
    keep = (i + j) < grid
    w = np.stack([(i[keep] + 1 / 3) / grid, (j[keep] + 1 / 3) / grid], 1)
    w = np.c_[w, 1 - w.sum(1)]
    area = np.linalg.norm(np.cross(pos[idx[:, 1]] - pos[idx[:, 0]], pos[idx[:, 2]] - pos[idx[:, 0]]), axis=1)
    p, t, c = (np.einsum("sk,fkd->fsd", w, x[idx]) for x in (pos, uv, col))
    px = np.clip((t * SIZE).astype(int), 0, SIZE - 1)
    tex = sheet[px[..., 1], px[..., 0]]
    weight = area[:, None] * (tex[..., 3] >= 128) * (p[..., 1] >= low) * (p[..., 1] < high)
    lin = to_linear(tex[..., :3] / 255) * c
    return to_srgb((lin * weight[..., None]).sum((0, 1)) / weight.sum()) * 255


def text(c):
    return "#%02x%02x%02x" % tuple(int(round(x)) for x in c)

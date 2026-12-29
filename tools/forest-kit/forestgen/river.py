"""River centreline: spline, local width / depth / curvature, and signed distance from any point."""
from __future__ import annotations

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree

from . import design as D
from .noise import perlin, smoothstep

STEP = 0.1


def polyline_dense(points, step):
    """Cubic spline through points (chord-length parameter), resampled at equal arc length."""
    p = np.asarray(points, np.float64)
    t = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T) ** 0.75)])
    cs = CubicSpline(t, p, bc_type="natural")
    fine = cs(np.linspace(0, t[-1], 400 * len(p)))
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(fine, axis=0).T))])
    ss = np.arange(0, s[-1], step)
    return np.stack([np.interp(ss, s, fine[:, 0]), np.interp(ss, s, fine[:, 1])], 1)


class River:
    def __init__(self, seed):
        self.xy = polyline_dense(D.RIVER, STEP)
        n = len(self.xy)
        self.s = np.arange(n) * STEP
        t = np.gradient(self.xy, STEP, axis=0)
        self.t = t / np.linalg.norm(t, axis=1, keepdims=True)
        dt = np.gradient(self.t, STEP, axis=0)
        kappa = self.t[:, 0] * dt[:, 1] - self.t[:, 1] * dt[:, 0]          # > 0: turns right (looking downstream)
        self.kappa = gaussian_filter1d(kappa, 2.0 / STEP)
        self.bend = np.tanh(self.kappa * 14.0)                             # -1..1, how strongly it bends here
        x = self.xy[:, 0]
        inner = np.abs(x) < 70
        self.i_bridge = int(np.argmin(np.where(inner, np.abs(x - D.BRIDGE_X), 1e9)))
        self.i_ford = int(np.argmin(np.where(inner, np.abs(x - D.FORD_X), 1e9)))
        s = self.s
        sb, sf = s[self.i_bridge], s[self.i_ford]
        hw = 3.35 + 0.45 * perlin(s, 0 * s, 23.0, seed + 5) + 0.25 * perlin(s, 0 * s, 9.0, seed + 6) + 0.25 * np.abs(self.bend)
        near_b = 1 - smoothstep(4, 14, np.abs(s - sb))
        hw = hw * (1 - near_b) + 3.3 * near_b
        near_f = 1 - smoothstep(5, 19, np.abs(s - sf))
        hw = hw * (1 - near_f) + 6.1 * near_f
        gorge = smoothstep(78, 90, np.abs(self.xy).max(1))
        hw = hw * (1 - gorge) + 2.5 * gorge
        self.hw = gaussian_filter1d(hw, 1.5 / STEP)
        self.depth = 1.04 + 0.12 * perlin(s, 0 * s, 17.0, seed + 7)
        self.bend = self.bend * (1 - near_b) * (1 - near_f)                # symmetric section at the crossings
        self.near_ford = 1 - smoothstep(2.2, 6.0, np.abs(s - sf))
        self.near_ford_wide = near_f
        self.tree = cKDTree(self.xy)
        self.bridge = self.xy[self.i_bridge]
        self.ford = self.xy[self.i_ford]

    def locate(self, x, z):
        """-> (signed distance: + right bank looking downstream, index of the nearest centreline sample)."""
        shape = np.shape(x)
        p = np.stack([np.ravel(x), np.ravel(z)], 1)
        d, i = self.tree.query(p, workers=2)
        q = p - self.xy[i]
        side = np.sign(self.t[i, 0] * q[:, 1] - self.t[i, 1] * q[:, 0])
        return (d * np.where(side == 0, 1, side)).reshape(shape), i.reshape(shape)

    def bridge_frame(self):
        """Unit vector along the bridge (pointing south) and its yaw. The model spans along local Z."""
        t = self.t[self.i_bridge]
        a = np.array([-t[1], t[0]])                                        # right bank = south
        return a, float(np.arctan2(a[0], a[1]))

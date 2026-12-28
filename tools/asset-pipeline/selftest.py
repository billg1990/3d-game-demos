#!/usr/bin/env python
"""Sanity checks for planetgen (about 10 s). Run after touching the library."""
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from planetgen import color, craters, fields, flow, grid, noise, preview, shading  # noqa: E402

W, H = 512, 256
G = grid.sphere_grid(W, H)
failures = []


def check(name, ok, detail=""):
    print(f"{'ok  ' if ok else 'FAIL'} {name}  {detail}")
    if not ok:
        failures.append(name)


# grid conventions
check("grid: column 0 is lon -180, row 0 is north", G.lon[0, 0] < -179 and G.lat[0, 0] > 89)
la, lo = grid.to_latlon(G.xyz)
check("grid: direction <-> lat/lon", np.abs(la - G.lat).max() < 1e-2 and np.abs(lo - G.lon).max() < 1e-2)
s = grid.sample_equirect(G.xyz, G.xyz)
check("grid: sample_equirect at pixel centers is identity", np.abs(s - G.xyz).max() < 1e-3)
r = grid.to_latlon(grid.rotate_lon(grid.direction(20, 30).astype("f4"), 15.0))
check("grid: rotate_lon moves east", abs(r[1] - 45) < 1e-3 and abs(r[0] - 20) < 1e-3)
u, v = grid.local_frame(grid.direction([10, 0], [0, 10]).astype("f4"), 0, 0)
check("grid: local_frame u east, v north", abs(v[0] - 10) < 0.01 and abs(u[1] - 10) < 0.01)

# noise
a = noise.fbm(G.xyz, 8, 3.0, seed=7)
check("noise: same seed, same bits", np.array_equal(a, noise.fbm(G.xyz, 8, 3.0, seed=7)))
threads, noise.THREADS = noise.THREADS, 1
check("noise: independent of thread count", np.array_equal(a, noise.fbm(G.xyz, 8, 3.0, seed=7)))
noise.THREADS = threads
check("noise: different seed differs", np.abs(a - noise.fbm(G.xyz, 8, 3.0, seed=8)).mean() > 0.1)
for name, f, lo_, hi_ in [("perlin", noise.perlin(G.xyz, 6.0), -1.2, 1.2), ("fbm", a, -1.3, 1.3),
                          ("ridged", noise.ridged(G.xyz), 0, 1), ("billow", noise.billow(G.xyz), 0, 1)]:
    check(f"noise: {name} range", f.min() >= lo_ and f.max() <= hi_, f"[{f.min():.2f}, {f.max():.2f}] std {f.std():.2f}")
f1, f2, cid = noise.worley(G.xyz, 6.0)
c1, c2, _ = noise.sphere_cells(G.xyz, 300)
check("noise: F1 <= F2", (f1 <= f2).all() and (c1 <= c2).all(), f"{len(np.unique(cid))} worley cells")
for name, f in [("fbm", a), ("ridged", noise.ridged(G.xyz)), ("worley F1", f1),
                ("warped fbm", noise.fbm(noise.warp(G.xyz, 0.3), 5, 3.0)),
                ("curl", noise.fbm(flow.curl_advect(G.xyz, a, 10, 4), 4, 3.0)),
                ("vortex over the seam", noise.fbm(flow.vortex(G.xyz, 10, 179, 20), 4, 3.0)),
                ("zonal", noise.fbm(flow.zonal_warp(G.xyz), 4, 3.0)), ("blur", grid.blur(a, 3.0))]:
    m, p = preview.seam_metric(f), preview.pole_metric(f)
    check(f"wrap/pole continuity: {name}", m < 1.5 and max(p) < 0.12, f"seam {m:.2f} poles {p[0]:.3f} {p[1]:.3f}")

# a 60-cycle wave: sub-row detail 10 rows from the pole (must vanish), resolved at the equator (must stay);
# on row 0 a single cycle is attenuated by exp(-0.5 * (0.7 / 0.5)**2) = 0.375 by design
wave = np.cos(np.radians(G.lon) * 60)
lp, lp1 = grid.polar_lowpass(wave), grid.polar_lowpass(np.cos(np.radians(G.lon)))
check("grid: polar_lowpass removes needles, keeps the equator",
      np.abs(lp[10]).max() < 0.01 and np.abs(lp - wave)[H // 2].max() < 0.01 and abs(lp1[0].max() - 0.375) < 0.01,
      f"row 10: {np.abs(lp[10]).max():.4f}, row 0 one cycle: {lp1[0].max():.3f}")

# craters: same shape at the equator, across the seam and over a pole
prof = []
for lat, lon in [(0, 0), (0, 179.9), (90, 0), (-88, 40)]:
    h, _ = craters.stamp_craters(G, np.zeros((H, W)), craters.Craters.of([(lat, lon, 12, 0.2)]), irregularity=0)
    d = grid.angular_distance(G.xyz, lat, lon)
    prof.append([h[np.abs(d - q) < 0.8].mean() for q in (3, 8, 12, 18)])
    check(f"crater at {lat},{lon}: bowl, rim, clean surroundings",
          h[d < 4].mean() < 0 < h[np.abs(d - 12) < 0.7].mean() and np.abs(h[d > 40]).max() == 0)
prof = np.array(prof)
check("crater profile independent of position", np.abs(prof - prof[0]).max() < 0.12 * np.abs(prof[0]).max(),
      f"max dev {np.abs(prof - prof[0]).max() / np.abs(prof[0]).max():.3f}")

# normals: a bump at (0, 0) lit from the camera's left must be bright on its left (west)
bump = 0.05 * np.exp(-(grid.angular_distance(G.xyz, 0, 0) / 12) ** 2)
nm = shading.height_to_normal(bump)
check("normal map: west slope R < 128, north slope G > 128",
      nm[H // 2, W // 2 - 16, 0] < 120 and nm[H // 2 - 16, W // 2, 1] > 136)
grey = np.full((H, W, 3), 128, np.uint8)
for tag, sun, hi, lo_ in [("left", (-1, 0, 1), (128, 113), (128, 143)), ("top", (0, 1, 1), (113, 128), (143, 128))]:
    diff = (preview.render_sphere(grey, 256, 0, 0, sun, nm).astype(int) - preview.render_sphere(grey, 256, 0, 0, sun))[..., 0]
    check(f"render_sphere: bump lit from {tag}", diff[hi] > 3 and diff[lo_] < -3, f"{diff[hi]} / {diff[lo_]}")
flat = shading.height_to_normal(np.zeros((H, W)))
check("normal map: flat is (128, 128, 255)", (flat == [128, 128, 255]).all())

# renderer orientation: +lon to the right, +lat up
m = np.zeros((H, W, 3), np.uint8)
m[(G.lon > 0) & (G.lat > 0)] = 255
im = preview.render_sphere(m, 64, emissive=True)[..., 0]
check("render_sphere: east right, north up", im[16, 48] > 250 and max(im[16, 16], im[48, 48], im[48, 16]) < 5)

# color and fields
x = np.linspace(0, 1, 256)
check("color: sRGB round trip", np.abs(color.linear_to_srgb(color.srgb_to_linear(x)) - x).max() < 1e-4)
check("color: ramp hits its stops", (color.to_uint8(color.ramp(np.array([[0.0, 1.0]]), [(0, "#102030"), (1, "#f0e0d0")]))
                                     == [[[16, 32, 48], [240, 224, 208]]]).all())
sd = fields.mask_distance(grid.angular_distance(G.xyz, 0, 180) < 20, 30)
check("fields: mask_distance", abs(sd[H // 2, 0] - 19.5) < 1.5 and sd[0, 0] == -30, f"{sd[H // 2, 0]:.1f}")
el = fields.ellipse(G.xyz, 0, 0, 20, 10)
check("fields: ellipse inside/outside", el[H // 2, W // 2] > 9 and abs(el[H // 2, W // 2 + 28]) < 0.6)

print(f"\n{len(failures)} failure(s)")
sys.exit(bool(failures))

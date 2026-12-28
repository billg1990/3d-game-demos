# Asset pipeline

Builds every texture and 3D model of `demos/01-solar-system` from code: fixed seeds, no GPU, no
GUI, no hand-edited files, no image or model downloads at build time.

## What is here

| sub-pipeline | makes | entry point | docs |
|---|---|---|---|
| Procedural textures (numpy, scipy, Pillow) | planets, rings, clouds, night lights, normal maps, star field | `generate.py` | this file, from "Regenerate textures" on |
| Scripted Blender models (`bpy` as a Python module) | three asteroids, a probe, a ship as `.glb` | `blender/build_models.py` | [blender/README.md](blender/README.md) |
| Real NASA maps (optional, not shipped) | an alternative set of maps, git-ignored | `realdata/fetch_realdata.py` | [realdata/README.md](realdata/README.md) |

```
build_all.py         one command: rebuild or verify everything that ships
checksums.sha256     sha256 of every shipped asset, in sha256sum format
generate.py          runs the body modules, saves PNGs, prints metrics, renders previews
selftest.py          sanity checks of the texture library (a few seconds)
planetgen/           the texture library (grid, noise, flow, fields, craters, color, shading, imageio, preview)
planetgen/bodies/    one module per body, auto-discovered; moon.py is the reference example
data/natural_earth/  vendored public-domain coastlines, the only third-party input
blender/             model builders, validator, preview renderer
realdata/            fetch script of the optional real maps
previews/            <body>_sheet.png, contact_sheet.png, model_<name>.png, models_sheet.png
```

What each shipped file is, how it was made and its license:
[MANIFEST.md](../../demos/01-solar-system/assets/MANIFEST.md). How this pipeline compares with
the other ways to get 3D assets: [3d-asset-pipelines.md](../../docs/research/3d-asset-pipelines.md).

## Setup

The virtual environment lives outside the repo. For everything (needs Python 3.13 exactly, because
of `bpy`; its wheel is about 430 MB):

```
python3.13 -m venv /opt/venvs/asset-pipeline
/opt/venvs/asset-pipeline/bin/pip install -r tools/asset-pipeline/requirements-blender.txt
```

For the textures or the real-data script only, `requirements.txt` (numpy, scipy, Pillow) is
enough. `requirements-blender.txt` contains the same three packages plus `bpy`.

## Rebuild and verify everything

```
PY=/opt/venvs/asset-pipeline/bin/python
$PY tools/asset-pipeline/build_all.py            # rebuild, validate, render previews, print a summary
$PY tools/asset-pipeline/build_all.py --verify   # rebuild into a temp dir and compare checksums
```

Options: `--textures-only`, `--models-only`, `--jobs N` (parallel texture workers, default 2),
`--skip-previews`. It works from any directory. Everything is built and validated in a temporary
directory; only files whose content changed are then moved into the demo, so a failed step leaves
the shipped assets as they were. After an intended change, run
`build_all.py --update-checksums` and commit the new `checksums.sha256` with the assets.
To check the files on disk without building:
`cd demos/01-solar-system/assets && sha256sum -c ../../../tools/asset-pipeline/checksums.sha256`.

The two `ERROR ... Draco / MeshOptimizer is not available` lines from the Blender steps are
harmless: compression is off.

Measured on 4 shared CPU cores without a GPU:

| step | time |
|---|---|
| textures | 175 s with `--jobs 3`, 259 s with `--jobs 2` (Earth about 2 minutes, Jupiter 1.7, Neptune 1.1, Saturn and Mars under 1, the rest below 30 s each) |
| models (three asteroids are nearly all of it) and validation | 40 s |
| texture previews | 41 s |
| model previews (Cycles, CPU) | 72 s |
| whole rebuild with `--jobs 3` | 5.5 minutes |
| `--verify` with the default 2 jobs | 5 minutes |

### Reproducibility

Byte-identical rebuilds have been shown on one machine only (Linux x86-64 container) with the
pinned package versions. Another CPU, OS or numpy build may round a few pixels differently. Then
`--verify` reports DIFFERS although the assets should look the same: compare the previews, or the
pixel values, before assuming that something broke.

## Regenerate textures

```
PY=/opt/venvs/asset-pipeline/bin/python
$PY tools/asset-pipeline/generate.py                       # everything, full size, into the demo + previews
$PY tools/asset-pipeline/generate.py --only moon           # one body (comma-separated list)
$PY tools/asset-pipeline/generate.py --only moon --scale 0.25 --out /tmp/it   # fast iteration
$PY tools/asset-pipeline/generate.py --previews-only       # previews from the files on disk
```

`--jobs N` (default 2) limits CPU use: N bodies in parallel, or N noise threads when there is
one body. `--no-previews` skips previews. With `--out DIR`, previews go to `DIR/previews`
(override: `--previews-dir`), so experiments never touch the shipped files. **`--scale`
without `--out` overwrites the shipped maps with small ones** (it prints a warning).
A body that raises is reported and the others still run; the exit code is then 1.

For every 2:1 map the CLI prints:

- `seam`: difference across the wrap relative to normal column-to-column difference.
  About 1.0 is seamless. Ordinary interior columns range from about 0.6 to 1.5 with local
  roughness, so clearly above 1.5 means: look at the "lon 180" view. Noisy for sparse images (stars).
- `pole std N/S`: variation along the first and last row in 8-bit levels. A pole is a single
  point, so expect less than about 3. Not printed for normal maps (their tangent frame turns).

The numbers do not replace looking at `previews/<body>_sheet.png`. Sheets above 400 KB are
reduced to 256 colors and possibly shrunk; judge fine color gradients on the real texture.

## Conventions

- Row 0 = north pole; column 0 = longitude -180, increasing eastward; wrap seam at +-180.
- Direction of a pixel: `(cos lat cos lon, sin lat, -cos lat sin lon)`, Y up, unit sphere.
- **Every angle in the API is in degrees.** Arrays are `(H, W)` or `(H, W, 3)` float32.
- Sample all detail as a function of the 3D direction `g.xyz`, never of pixel x/y. That is
  what makes maps seamless and pole-safe. `lat` alone is safe (bands); `lon` is not.
- Colors are float32 **linear** RGB until `to_uint8()` encodes sRGB. Ramp stops are given in
  sRGB (hex), as picked by eye.
- Height is in planet radii (1 radian of arc = 1), so `height_to_normal(h, 1.0)` has true slopes.
- Normal maps: tangent space, OpenGL (+R east, +G north).

## Adding a body

Create `planetgen/bodies/<name>.py`; the file name is the name used by `--only`. Nothing to
register. Minimal complete module:

```python
import numpy as np
from ..color import mix, ramp, to_uint8
from ..fields import smoothstep
from ..grid import polar_lowpass, scaled_size, sphere_grid
from ..noise import fbm, warp
from ..shading import bake_relief, height_to_normal

NAME = "example"
SEED = 4242


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    w, h = scaled_size(2048, 1024, scale)
    g = sphere_grid(w, h)
    height = fbm(warp(g.xyz, 0.3, seed=SEED), octaves=8, freq=2.0, seed=SEED + 1)
    color = ramp(height, [(-0.6, "#3a2418"), (0.0, "#a0623c"), (0.6, "#e6c49a")])
    color = mix(color, "#f4f4f8", smoothstep(72, 80, np.abs(g.lat) + 6 * height))  # ice caps
    color = bake_relief(color, height, 0.15)
    return {
        "textures/example_albedo.png": to_uint8(polar_lowpass(color)),
        "textures/example_normal.png": height_to_normal(height * 0.01, strength=2.0),
    }
```

`generate(scale)` returns `{path relative to the assets dir: uint8 array HxWx3, HxWx4 or HxW (greyscale)}`.
Use `scaled_size` so that `scale` shrinks every output. Give each noise call its own seed.
Always pass the final color through `polar_lowpass` before `to_uint8`: 3D sampling alone still
leaves radial needles around the poles when the detail is close to the pixel size, because rows
there are far coarser than columns. The pole tiles of the sheet, or `render_sphere(...,
lat0=90, zoom=3)`, show it.

## API reference

`grid`

| function | purpose |
|---|---|
| `sphere_grid(width, height) -> Grid(lat, lon, xyz)` | degrees and unit directions of all pixels |
| `scaled_size(width, height, scale) -> (w, h)` | output size for a scale factor |
| `direction(lat, lon)`, `to_latlon(xyz)` | angles <-> unit vectors |
| `tangent_frame(lat, lon) -> (east, north, up)` | local axes |
| `angular_distance(xyz, lat, lon)` | great-circle distance to a point |
| `local_frame(xyz, lat, lon, rotation=0) -> (u, v)` | local map around a point (east, north in degrees) |
| `rotation_matrix(axis, degrees)`, `rotate(xyz, matrix)` | rigid rotation of the sample frame |
| `rotate_lon(xyz, degrees)` | rotate about the spin axis; an array gives differential rotation |
| `tilted_latlon(xyz, pole_lat, pole_lon) -> (lat', lon')` | frame of a tilted great circle (Milky Way: small `abs(lat')`) |
| `sample_equirect(img, xyz=None, lat=None, lon=None)` | bilinear lookup in an equirect map, wrap and pole aware |
| `pad_sphere(a, n)` | pad a map the way the sphere continues |
| `blur(field, sigma_deg)` | Gaussian blur of constant angular size |
| `polar_lowpass(a, sigma=.7)` | removes radial streaks around the poles; apply to the final linear color (and masks) |
| `downsample(a, factor)` | integer box average |

`noise` (all take `(..., 3)` points; `freq` is a scalar or `(fx, fy, fz)`)

| function | purpose |
|---|---|
| `perlin(points, freq=1, seed=0)` | one octave, std 0.28, about [-1, 1] |
| `fbm(points, octaves=6, freq=1, lacunarity=2, gain=0.5, seed=0)` | fractal noise, std 0.28 for any octave count |
| `ridged(points, octaves=6, freq=1, lacunarity=2, gain=0.5, seed=0, sharpness=2)` | crests, cracks, filaments, [0, 1] |
| `billow(points, octaves=6, freq=1, lacunarity=2, gain=0.5, seed=0)` | puffs with dark creases, [0, 1], in practice 0.02-0.55 |
| `warp(points, strength, freq=2, octaves=3, seed=0, axis_scale=(1,1,1), gain=0.5, normalize=True)` | domain warp; `axis_scale=(1, .1, 1)` moves along latitudes |
| `worley(points, freq=8, seed=0, jitter=1) -> (F1, F2, cell_id)` | 3D cellular noise (uneven cells once sliced by the sphere) |
| `sphere_cells(points, n, seed=0, irregularity=0.7) -> (F1, F2, cell_id)` | n evenly sized cells on the sphere |
| `cell_random(cell_id, seed=0)` | one uniform value per cell |
| `random_directions(n, seed=0)` | uniform random points on the sphere |

`flow` (points in, deformed points out; chain them, then evaluate noise or ramps)

| function | purpose |
|---|---|
| `zonal_warp(points, east=10, north=1, freq=3, octaves=3, seed=0)` | anisotropic warp, amplitudes in degrees |
| `vortex(points, lat, lon, radius, turns=1, aspect=1, rotation=0, power=2)` | spiral a storm around a point |
| `curl_advect(points, stream, amount=5, steps=8)` | eddies and shear from a stream function map |

`fields`

| function | purpose |
|---|---|
| `smoothstep(e0, e1, x)`, `remap(x, in0, in1, out0=0, out1=1)` | thresholds (e0 > e1 inverts) |
| `ellipse(xyz, lat, lon, a, b=None, rotation=0)` | signed degrees to an ellipse, positive inside |
| `smooth_union(fields, k=2)` | merge signed fields with rounded joints |
| `lat_profile(lat, [(lat, value), ...])` | smooth curve over latitude; values may be tuples |
| `rasterize_polygons(polygons, width, height, supersample=2)`, `geojson_polygons(geojson)` | vector outlines to a [0, 1] mask |
| `mask_distance(mask, max_deg=30)` | signed distance in degrees to a mask outline, positive inside |

`craters`

| function | purpose |
|---|---|
| `Craters.of([(lat, lon, radius[, age[, fill]]), ...])` | hand-placed craters; `+` concatenates, `.oldest_first()` sorts |
| `random_craters(n, seed, r_min=.25, r_max=5, power=2, age=(.15, 1), density=None)` | power-law population, optional density map |
| `stamp_craters(grid, height, craters, seed=0, depth=.16, rim=.045, depth_falloff=.45, peak_radius=1, irregularity=.04, reset=.8, reach=3, halo=1) -> (height, bright)` | stamps bowls, rims, ejecta, peaks; `bright` = fresh ejecta mask |
| `ray_system(grid, lat, lon, radius, seed=0, length=20, count=24, width=.35, gap=1.4)` | bright ray mask of a young crater |
| `long_rays(grid, lat, lon, radius, seed=0, length=60, count=30)` | ray mask made of thin strands, for rays longer than about 30 degrees (`ray_system` turns those into broad bars); see `bodies/mercury.py` |

`color` (linear RGB; a color argument may be a hex string)

| function | purpose |
|---|---|
| `ramp(t, [(pos, "#hex"), ...], smooth=True)` | color ramp interpolated in linear light |
| `mix(a, b, mask)`, `multiply(a, factor)`, `overlay(a, layer, amount=1)`, `screen(a, b)` | blending |
| `adjust(rgb, saturation=1, contrast=1, brightness=1, pivot=.18)` | grading |
| `parse_color(c)`, `srgb_to_linear(c)`, `linear_to_srgb(c)` | conversions |
| `to_uint8(rgb, alpha=None)` | final sRGB encode, RGBA with `alpha` |

`shading`

| function | purpose |
|---|---|
| `slopes(height, pole_clamp_deg=88) -> (d_east, d_north)` | gradient per radian of arc |
| `height_to_normal(height, strength=1)` | uint8 normal map (applies `polar_lowpass` itself) |
| `cavity(height, radius_deg=.6)` | signed local relief, about [-1, 1] |
| `bake_relief(albedo, height, amount=.15, radii_deg=(.4, 1.6))` | subtle cavity shading, no light direction |

`imageio`: `save_png(path, array) -> bytes`, `save_preview(path, array, max_bytes=None)`,
`load_png(path)`, `resize(array, width, height)`.

`preview`

| function | purpose |
|---|---|
| `render_sphere(albedo, size=256, lon0=0, lat0=0, sun_dir=..., normal_map=None, clouds=None, night=None, emissive=False, ambient=.06, ring=None, zoom=1, normal_strength=1)` | orthographic sphere; `sun_dir` is in camera space (x right, y up, z to the viewer); `zoom=3` inspects detail |
| `render_sky(sky, width=320, height=200, lon0=0, lat0=0, fov=75)` | camera view from inside a sky map |
| `ring_strip(ring, width=768, height=64)` | ring strip over a checkerboard |
| `body_sheet(name, assets_dir, tile=256)`, `contact_sheet(assets_dir, tile=200)`, `write_previews(names, assets_dir, out_dir, contact=True)` | sheets; `starfield` is a valid name |
| `seam_metric(img)`, `pole_metric(img) -> (north, south)` | numeric checks |

## Recipes

- **Bands (gas giants).** Color from latitude, disturbed by noise:
  `p = zonal_warp(g.xyz, east=14, north=2)`; `lat = to_latlon(p)[0]`;
  `t = lat_profile(lat + 2 * fbm(p, 6, (2, 12, 2)), [(-90, .2), (-20, .8), (0, 1), ...])`;
  `ramp(t, ...)`. `lat_profile` can return colors directly if values are linear RGB tuples.
- **Streaks along latitudes.** `fbm(p, 6, freq=(2, 14, 2))`: high frequency along the axis only.
- **Storms.** Deform points first, color later: `p = vortex(g.xyz, -22, 20, radius=9, turns=1.2,
  aspect=.55)`, then compute the bands from `p`; tint the oval with
  `mix(col, "#b5583a", smoothstep(-1, 2, ellipse(g.xyz, -22, 20, 8, 4.5)))`.
- **Turbulent swirls.** Build a stream function on a small grid, `s = sphere_grid(512, 256)`,
  `stream = fbm(s.xyz, 4, 4) + k * jets(s.lat)`, then `p = curl_advect(g.xyz, stream, 12, 8)`.
- **Continents from vector data.** `mask = rasterize_polygons(geojson_polygons(data), w, h)`;
  roughen the coast by sampling the mask at warped points, `sample_equirect(mask, warp(g.xyz,
  .01, 40))`; `mask_distance(mask)` gives shelves (outside) and inland gradients (inside).
- **Continents without data.** `ellipse` + `smooth_union` + an fbm offset, then `smoothstep`
  (see `maria_field` in `bodies/moon.py`).
- **Crater fields.** `random_craters` (lower `power` = more large ones), `stamp_craters`, then
  darken floors and brighten rims with `cavity(height)`; use `bright` for fresh ejecta and
  `density` to spare young plains. See `bodies/moon.py`.
- **Granulation, plates, cracked ice.** `f1, f2, i = sphere_cells(warp(g.xyz, .02, 20), 20000)`;
  `f2 - f1` is near 0 on borders; `cell_random(i)` varies cells.
- **Clouds.** `alpha = smoothstep(.25, .5, billow(p, 7, 4))` with `p` from `curl_advect`;
  save with `to_uint8(white, alpha)`.
- **Polar caps.** `smoothstep(70, 78, abs(g.lat) + 8 * fbm(...))`.

## Lessons

- **Look with a low sun and at 3x zoom.** The seam and pole numbers passed on every iteration,
  including visibly wrong ones. For each body, view the relief with a low sun
  (`render_sphere(..., normal_map=n, sun_dir=(-.93, .15, .33))`) and both poles and the seam
  (longitude 180) at `zoom=3`. That is what showed needles at the poles, moats around volcanoes
  and dotted filaments.
- **`ramp(smooth=True)` flattens the tone around every stop**, which gives posterized patches when
  a noise field drives it. Use `smooth=False` for main color ramps.
- **Gas giants: apply the fine eddies before the large-scale flow.** The flow then shears them into
  filaments. The other way round, smooth belt edges turn into saw teeth.
- **Filaments thinner than a pixel need 2x2 supersampling** (`supersampled` in
  `bodies/_giants_helpers.py`); one sample per pixel turns them into dotted lines. It costs 4x the time.
- **Draw stars as Gaussians of angular distance**, not as pixel dots, or they stretch near the
  poles and break at the seam. See `bodies/starfield.py`.
- **`flow.curl_advect` is slow because of `sample_equirect`.** `advect` in
  `bodies/_giants_helpers.py` has a faster bilinear lookup, equal within 1e-6. Using it in
  `curl_advect` was tried and rejected: it moved 197 pixels of `venus_albedo.png` by one 8-bit
  level, so the shipped maps would no longer be byte-identical. Prefer it in new bodies.

## Performance and file size

Measured at 2048x1024 with 2 threads: 8-octave `fbm`, `ridged` or `billow` 1.5 s; `warp`
(3 octaves) 1.6 s; `worley` 0.7 s; `sphere_cells` 0.8 s; `curl_advect` with 8 steps 3.4 s;
5000 craters 0.9 s; one `ray_system` 0.8 s; the whole Moon (11,600 craters, 13 ray systems)
21 s (4 s at `--scale 0.25`), with a peak of 0.53 GB of memory.

- Iterate at `--scale 0.25` (16 times fewer pixels). Detail near the pixel size, and craters
  smaller than about one pixel, vanish at low scale: do the final check at full size.
- Compute smooth, low-frequency fields on a small grid and `sample_equirect` them.
- Size is driven by the highest octave. Lower `gain` or `octaves` before anything else; at
  2048 px, frequencies above about 300 are below the pixel size. Never add per-pixel noise.

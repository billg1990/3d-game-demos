# Real-data planet textures

`fetch_realdata.py` downloads real NASA maps from GitHub and converts them to the texture format the
solar system demo uses. It is an alternative to the agent-made textures the demo ships, not a
replacement: the outputs are git-ignored and are never written to the paths the game loads.

```
/opt/venvs/asset-pipeline/bin/python tools/asset-pipeline/realdata/fetch_realdata.py
```

Any Python 3.10+ with `numpy` and `Pillow` works. Options:

- `--only earth mars`: fetch a subset.
- `--official-only`: skip the Moon, the one map that is not hosted in a NASA repository.
- `--out DIR`: write somewhere else. The default is `demos/01-solar-system/assets/alt-realdata/`.

A full run downloads 23 MB, writes 24 MB and takes under a minute. Every source is pinned to a commit
and a sha256; a file whose hash differs is discarded before it is decoded.

## Coverage

| Body | Real map? | Source size | How good it is |
|---|---|---|---|
| Earth | yes | 2048x1024 | Excellent. No clouds; ocean floor relief is painted in |
| Earth at night | yes | 2048x1024 | Excellent |
| Moon | yes, via a re-host | 2048x1024 | Excellent up to about 70 degrees latitude, then flat |
| Mars | yes | 1440x720 | Good |
| Venus | yes | 1440x720 | Good, but it is a radar map in false orange. To the eye Venus is a pale, almost blank cloud deck |
| Jupiter | yes | 720x360 | Soft up close, oversaturated, streaks at the poles |
| Saturn | yes | 720x360 | Soft, too yellow |
| Neptune | yes | 720x360 | Soft; the cloud filaments look stylised rather than photographic |
| Star map | yes | 2880x1440 | Good: real star positions |
| Mercury, Uranus, Sun, Saturn's rings | no | | No public-domain source found on GitHub |

## Provenance

| Output | File at pinned commit | Credit | Licence basis | Changes made |
|---|---|---|---|---|
| `venus`, `mars`, `jupiter`, `saturn`, `neptune` `_albedo.png` | `nasa/NASA-3D-Resources` @ `11ebb4ee`, `Images and Textures/<Body>/<Body>.tif` | Courtesy NASA/JPL-Caltech (JPL Solar System Simulator is a listed contributor) | A | Darkened border pixels replaced, brightness step at the 180 degree wrap faded out over 8 degrees, resized |
| `earth_albedo.png` | `NASAWorldWind/WebWorldWind` @ `5ffe2dfc`, `images/BMNG_world.topo.bathy.200405.3.2048x1024.jpg` | NASA Earth Observatory, Blue Marble Next Generation (May 2004) | B | None, format only |
| `earth_night.png` | same repository, `images/dnb_land_ocean_ice_2012.png` | NASA Earth Observatory / NOAA, 2012 night lights | B | Blue land tint removed so that only the lights are left on black |
| `moon_albedo.png` | `tysonfarrington-cmyk/lunar-estates-assets` @ `1eed1f48`, `moon-color-2k.webp` | NASA/GSFC Scientific Visualization Studio, CGI Moon Kit; LROC team (Arizona State University) | C | None, format only |
| `skybox/starfield.png` | `nasa/NASA-3D-Resources` @ `11ebb4ee`, `Images and Textures/Tycho Star Map/Tycho Star Map.tif` | Courtesy NASA/JPL-Caltech | A | Mirrored for viewing from inside, resized |

Full commit ids and hashes are in the `SOURCES` table of the script.

Licence basis:

- **A.** `README.md` line 4 of `nasa/NASA-3D-Resources`: "These assets are free and without copyright."
  The per-file credits are inferred from the contributor list and the look of the maps, because the
  repository does not credit individual files. Its `meta.json` line 14 names a different licence,
  "NASA Open Source Agreement Version 1.3". That is a software licence, so we rely on the README.
- **B.** NASA imagery, which is generally not subject to copyright in the United States. The repository
  itself is Apache-2.0 (README line 65), and its third-party notices PDF does not list these two images.
- **C.** The re-host's README says: "NASA imagery is in the **public domain**", source "CGI Moon Kit".
  It is a personal repository, so we compared the map with a second, independent copy that still has
  NASA's original file name (`lroc_color_poles_8k.tif`). At 1024x512 the two correlate at 0.998.

NASA's media guidelines, summarised from general knowledge because nasa.gov is not reachable from the
build container: credit NASA as the source, do not imply that NASA endorses the product, and do not use
the NASA logos. Third-party material on NASA sites keeps its own copyright. Check the current text at
https://www.nasa.gov/nasa-brand-center/images-and-media before you publish anything commercial.

## Using the real maps in the demo

From the repository root, after running the script:

```
cd demos/01-solar-system/assets
cp alt-realdata/textures/*.png textures/
cp alt-realdata/skybox/starfield.png skybox/
```

Then open the project in Godot once so it re-imports the files. Bodies without a real map keep their
agent-made texture. The agent-made normal, cloud and city-light maps will not line up exactly with the
real surfaces, so remove `textures/<body>_normal.png` for any body that looks wrong.

To go back, run `git checkout -- textures skybox` in the same folder. Do not commit the swapped files.

The star map is laid out for Godot's `PanoramaSkyMaterial`. Texture it onto the inside of a sphere mesh
only after checking that Orion is not mirrored.

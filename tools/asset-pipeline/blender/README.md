# Scripted Blender models

Builds the `.glb` props of the demos from Python alone, with Blender as a module (`bpy`):
no GUI, no `blender` executable, no GPU, no hand-edited files. Part of the
[asset pipeline](../README.md); `../build_all.py --models-only` runs all three steps below.

```
build_models.py      CLI: builds and exports every model
bl_common.py         scene reset, glTF export, materials, and Kit (box, tube, lathe, loft, truss)
asteroids.py         three rocks: sculpt high-poly, decimate, bake textures
space_probe.py       deep-space probe from parametric primitives
small_ship.py        small low-poly spacecraft
render_previews.py   Cycles CPU render of each exported .glb into ../previews/model_<name>.png,
                     and all of them combined into ../previews/models_sheet.png
validate_glb.py      structural checks on the .glb, then a re-import into Blender
```

## Run

```
python3.13 -m venv /opt/venvs/asset-pipeline
/opt/venvs/asset-pipeline/bin/pip install -r tools/asset-pipeline/requirements-blender.txt

PY=/opt/venvs/asset-pipeline/bin/python
$PY tools/asset-pipeline/blender/build_models.py                      # all models, into the demo
$PY tools/asset-pipeline/blender/build_models.py --only space_probe --out /tmp/it
$PY tools/asset-pipeline/blender/validate_glb.py                      # exit code 1 on any problem
$PY tools/asset-pipeline/blender/render_previews.py [--only a,b] [--view front|back|side]
```

A full build takes about a minute with 2 threads, nearly all of it the asteroid sculpt and bake.
Builds are byte-identical on the same machine and package versions.

## Conventions

- Model in Blender axes: +Z up, metres, **forward = +Y**. The exporter turns (x, y, z) into
  (x, z, -y), so forward becomes glTF -Z, which is Godot's forward (`look_at` works directly).
- One object and one mesh per file, transforms identity, one surface per material.
- Every part is a closed solid. The validator welds vertices and fails on open pieces and on
  pieces with negative volume, which catches flipped normals that a Cycles render hides.
- Materials use only what glTF stores: base color, metallic, roughness, normal map, emission.
  Procedural shader nodes do not export; bake them (see `asteroids.bake`).
- Back faces are culled (`doubleSided` is false).

## Adding a model

Write `<name>.py` with `build(name, work_dir) -> object`, add it to `BUILDERS` in
`build_models.py`, and add a triangle budget in `validate_glb.py`. Then build, validate, render
at least the front and back views, and look at them.

## Lessons

- `mathutils.noise` defaults to the `PERLIN_ORIGINAL` basis, whose slope jumps left straight
  creases on the rocks. Use `noise_basis="PERLIN_NEW"`.
- `bmesh.ops.bevel` produced a different element order on every run. `Kit.box` builds its
  chamfer explicitly instead. Never iterate a `set` of bmesh elements either.
- After `bpy.data.objects.remove()`, `view_layer.objects` can yield `None` until
  `view_layer.update()`.
- The exporter prints an error about a missing meshopt library. It is harmless here, because
  compression is off.

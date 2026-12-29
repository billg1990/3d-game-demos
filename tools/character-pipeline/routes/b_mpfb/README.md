# Route B: a MakeHuman body (MPFB2) dressed in scripted armour

Question: how far does a free parametric human generator take an agent team? Everything here runs headless, without a GUI
and without an artist. Output: `warrior_b.glb`, one skinned mesh on the shared 53-bone Quaternius UAL skeleton (T-pose).

## Rebuild

```bash
PY=/opt/venvs/asset-pipeline/bin/python          # Python 3.13, bpy 5.3.1, numpy, scipy, Pillow
export MPFB_DIR=/some/dir/outside/the/repo       # ~430 MB download, ~500 MB on disk
$PY setup_mpfb.py --dir $MPFB_DIR                # MPFB2 at a pinned commit + the CC0 pack, sha256 checked, idempotent
$PY build_warrior_b.py --ual <AnimationLibrary_Godot_Standard.gltf> --out <out dir>
```

`--ual` is the CC0 glTF from `github.com/J-Ponzo/gltf-universal-animation-library` (commit e24c23cf); only its skeleton is
used. The build needs no network. Useful while iterating: `--atlas 1024 --ao-samples 8`. The two "Draco/MeshOptimizer is not
available" lines are harmless.

Outputs in `<out dir>`: `warrior_b.glb`, `warrior_b.blend`, `textures/`, `build_report.json` (sliders, triangles per part,
sha256).

## Files

| file | what it does |
|---|---|
| `setup_mpfb.py` | installs MPFB2 into a private Blender HOME outside the repo, downloads and checks the asset pack |
| `body.py` | MakeHuman sliders and face targets; moves the A-pose body onto the canonical T-pose joints; skin weights |
| `geo.py` | "loft" grid geometry with UVs in metres, ray casts against the body, weight lookup, mirroring |
| `outfit.py` | all armour and clothes, computed around the body |
| `face.py` | trims the MakeHuman head and hands, fits the eyes, makes beard and eyebrows |
| `paint.py` | procedural steel, mail, leather, cloth, plume, beard textures and the atlas packer |
| `build_warrior_b.py` | assembles, bakes ambient occlusion (Cycles), writes textures, exports the GLB |
| `render_previews.py` | the preview images in `../../previews/route_b/` |
| `viking_experiment.py` | side experiment: the same body in an off-the-shelf MakeHuman outfit (render only) |

## What comes from where

- From MakeHuman/MPFB (CC0): the head and hand meshes (decimated), the skin weights of the soft parts (looked up from the
  body), the low-poly eyes, the face part of the skin texture, the brown eye texture.
- Written by the scripts: every other vertex (armour, clothes, boots, helmet, crest, beard, brows) and every other pixel.
- The MakeHuman body itself is only a tailor's dummy: its surface is measured and then thrown away.
- MPFB2's code is GPLv3. It is a build tool and is not shipped; its licence says its output is unrestricted.

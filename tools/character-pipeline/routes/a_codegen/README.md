# Route A: a knight built 100% by code

Question: can an agent write a script that produces an appealing, game-ready humanoid with **no third-party mesh**?
Everything visible here (shape, UVs, skin weights, textures) is arithmetic in these files. The only input is a rig table from
`tools/character-pipeline/rigs/`: joint names, positions and bone axes.

```bash
PY=/opt/venvs/asset-pipeline/bin/python           # Python 3.13 with bpy 5.3.1, numpy, scipy, Pillow
cd tools/character-pipeline/routes/a_codegen
# the default hero: crimson, on the skeleton of the CC0 clip library, 2048 px (about 20 s)
$PY build_knight_a.py --out OUT
# the agent-made alternate: azure, on our own skeleton, 1024 px (about 8 s)
$PY build_knight_a.py --out OUT --rig ../../rigs/agent_rig.json --palette azure --size 1024 --name knight_agent
$PY verify_glb.py OUT/knight_a.glb ../../rigs/canonical_ual.json      # and knight_agent.glb with agent_rig.json
$PY ../../assemble_character.py --mesh OUT/knight_a.glb --clips CLIPS.glb --out warrior.glb
$PY part_clearance.py warrior.glb                 # gaps between fists, tassets, skirt, helm, pauldrons in every clip
```

| option | meaning |
|---|---|
| `--rig TABLE` | any table with the schema of `rigs/*.json`, mirror-symmetric, T-pose. Default `canonical_ual.json` |
| `--palette NAME` | livery: `crimson` (bright steel, brass, crimson, red plume) or `azure` (blackened steel, silver, azure, white plume) |
| `--size PX` | atlas edge. 2048 gives about 860 texels per metre, 1024 about 410 |
| `--name NAME` | file name and prefix of object, material and textures |

| file | role |
|---|---|
| `gridparts.py` | geometry core: grid parts, rolled rims, arc-length UVs, weight functions, arm-down un-posing, **fitting to a rig** |
| `knight_design.py` | the knight itself: profile tables and formulas, one block per armour piece |
| `paint.py` | palettes, atlas packing, analytic painting (steel, brass, leather, mail, cloth, plume), normal map from height |
| `build_knight_a.py` | vertex ambient occlusion, mesh, skin, material, GLB export |
| `part_clearance.py` | poses the parts with every frame of every clip and measures the gaps between them |
| `verify_glb.py` | re-import checks against the rig table |
| `godot_view.gd`, `preview.py` | look at any pose from any side in Godot 4.8 or in Cycles |

How it works, in short:

- **Every part is a grid of points.** From the grid come exact UVs, distance to the plate edge (which drives brass trims, engraved
  lines and edge wear), and a rolled rim with thickness. Left parts are mirrored and share texture space with the right.
- **Drawn once, fitted to any skeleton.** The tables are written around `rigs/agent_rig.json`. For another rig each bone carries a
  displacement field (joint to joint, linear in between) and a part moves by the skin-weighted mix of its bones' fields. Plate
  thickness and round joints keep their shape; limbs get longer or shorter. Meant for differences of a few centimetres.
- **Weights are assigned, never guessed.** Plates are rigid on one bone. The mail under elbows and knees is two capsules that meet as
  a ball joint, so a 170 degree forearm twist (it happens in the library `Sword_Attack`) cannot pinch.
- **One weight function for everything around the hips** (`hang` in `knight_design.py`): skirt, its lining and the tassets all follow
  their own thigh fully below the hip joint. Layers with equal weights cannot pass through each other.
- **The skirt has two front and two back halves** that tuck behind each other in the middle at rest and part in a stride, plus a dark
  lining, so a lifted panel never glows from the inside.
- **Two shells per knee**: the cop rides on the thigh, a second cap around the same centre rides on the shin and slides out below it.
- **Pauldrons are modelled with the arm hanging 58 degrees down** and then un-posed into the T-pose by inverting the blend
  matrix per vertex: they look right in play, and slightly stretched in the T-pose that nobody sees.
- **Textures are painted by numpy**: base colour, occlusion/roughness/metallic, normal. No image files, no Cycles bake.

Provenance: with `--rig agent_rig.json` no third-party file is read. In fairness, the first version of the shape tables was tuned
around the joints of the CC0 Quaternius skeleton, with the body thickness of its mannequin as a guide; the tables were later
re-keyed to our own skeleton. No mesh data was ever copied.

To change the look, edit `knight_design.py` (shapes) or `PALETTES` in `paint.py`. Pictures:
`tools/character-pipeline/previews/route_a/`.

# Route A: a knight built 100% by code

Question: can an agent write a script that produces an appealing, game-ready humanoid with **no third-party mesh**?
Everything visible here (shape, UVs, skin weights, textures) is arithmetic in these files. The only outside input is
`rig_canonical.json`: joint names and rest transforms of the CC0 Quaternius Universal Animation Library skeleton, so that any
clip made for that skeleton drives this mesh.

```bash
PY=/opt/venvs/asset-pipeline/bin/python           # Python 3.13 with bpy 5.3.1, numpy, scipy, Pillow
$PY build_knight_a.py --out /tmp/knight_a         # knight_a.glb + textures + knight_a.json (stats); add --blend for a .blend
$PY verify_glb.py /tmp/knight_a/knight_a.glb <AnimationLibrary_Godot_Standard.gltf>
$PY preview.py /tmp/knight_a/knight_a.glb out.jpg --clips <AnimationLibrary_Godot_Standard.gltf> Idle_Loop:0:25 Sword_Attack:12:0:2:DEF-hips
```

| file | role |
|---|---|
| `rig_canonical.json`, `extract_rig.py` | skeleton snapshot and the one-off script that made it |
| `gridparts.py` | geometry core: grid parts, rolled rims, arc-length UVs, weight functions, "design with the arm down" un-posing |
| `knight_design.py` | the knight itself: profile tables and formulas, one block per armour piece |
| `paint.py` | atlas packing and analytic painting (steel, brass, leather, mail, cloth, plume), normal map from height |
| `build_knight_a.py` | vertex ambient occlusion, mesh, skin, material, GLB export |
| `preview.py`, `godot_view.gd` | look at the result in Cycles and in Godot 4.8 |
| `verify_glb.py` | re-import checks against the canonical rig |

How it works, in short:

- **Every part is a grid of points.** From the grid come exact UVs, distance to the plate edge (which drives brass trims, engraved
  lines and edge wear), and a rolled rim with thickness. Left parts are mirrored and share texture space with the right.
- **Weights are assigned, never guessed.** Plates are rigid on one bone. The mail under elbows and knees is two capsules that meet as
  a ball joint, so a 170 degree forearm twist (it happens in `Sword_Attack`) cannot pinch. Cloth and torso use smooth steps.
- **Pauldrons are modelled with the arm hanging 58 degrees down** and then un-posed into the T-pose by inverting the blend
  matrix per vertex: they look right in play, and slightly stretched in the T-pose that nobody sees.
- **Textures are painted by numpy**, 2048 px: base colour, occlusion/roughness/metallic, normal. No image files, no Cycles bake.

To change the look, edit `knight_design.py` (shapes) or the palette at the top of `paint.py`. Previews:
`tools/character-pipeline/previews/route_a/`.

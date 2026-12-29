# Alternatives to making the forest ourselves: free libraries and tree generators

Survey for the forest kit, 29 December 2026. Nothing listed here ships in `shared/forest-kit/`; the downloads stay in a scratch
folder and only our scripts, these notes and rendered pictures are in the repository.

**How to read the evidence** (same labels as [`docs/research/3d-asset-pipelines.md`](../../../docs/research/3d-asset-pipelines.md)):
**T** = tested in our container by an agent; **R** = we read the licence file, README or source; **S** = search result excerpt only.

**Terms.** *CC0*: the author gives up all rights, so the files may be used, changed and re-published, also commercially, without credit.
*GLB/glTF, FBX*: 3D file formats; Godot and Three.js both read GLB. *Triangles*: the pieces a model is made of; our budget is 6,000 for a
near tree. *Alpha cut-out*: a leaf picture on a flat card whose empty parts are not drawn. *LOD*: a simpler version of the same model for
distance. *Metallic*: a material value that must be 0 for wood, leaves and stone, otherwise they come out dark.

## Short answer

- **The best free nature set is reachable, and it is good: Quaternius "Stylized Nature MegaKit"** (free part, 68 models, CC0 on the
  author's own site). It fits our art direction. Trees, rocks, bushes, ferns, grass and flowers share one hand-painted look.
- **The best generator we ran is EZ-Tree** (MIT). It makes a tree in under two seconds without a browser, inside our triangle budget.
  It gives trees only, with photographic bark.
- Neither replaces the map, ground textures, river, bridge or sky.

## Part A: CC0 nature sets

All rows are pinned to a commit. `fetch.py` downloads the four sets we inspected, plus the author's site pages used as licence evidence.

| Set | Reachable copy and commit | Licence, and where it is stated | Contents | Evidence |
|---|---|---|---|---|
| **Quaternius Stylized Nature MegaKit**, free part | [`petroulacl/fps-buildings-env-kit`](https://github.com/petroulacl/fps-buildings-env-kit) `1dd8e932`, folder `environment/vegetation/` | **CC0, stated by the author**: `packs/stylizednaturemegakit.html` in [`Quaternius/quaternius.github.io`](https://github.com/Quaternius/quaternius.github.io) `554658aa`. The mirror's README also says CC0 (weaker: it speaks about someone else's work) | 68 GLB: 5 broadleaf trees, 5 pines, 5 twisted red trees, 5 dead trees, 3 rocks, bushes, fern, grass, flowers, mushrooms, pebbles, path stones | **T** |
| **Quaternius Ultimate Stylized Nature** (May 2022) | [`walterpalladino/godot-quaternius-ultimate-stylized-nature`](https://github.com/walterpalladino/godot-quaternius-ultimate-stylized-nature) `d36a0646` | **CC0, stated by the author**: `packs/ultimatestylizednature.html`, same site commit. The mirror's own `LICENSE` says MIT, which can only cover the mirror author's Godot files | 63 models as FBX, 4096-pixel textures: birch, maple, broadleaf, pine, palm, dead trees, rocks, bushes, grass, flowers | **T** |
| **Kenney Nature Kit 2.1** | [`GeorgeQLe/assets-3d-nature`](https://github.com/GeorgeQLe/assets-3d-nature) `8f3134f5` | **CC0, the author's own licence file**, copied into the mirror as `LICENSES/kenney-nature-kit-license.txt` | 329 GLB: 60-odd trees, rocks, cliffs, paths, river tiles, wooden and stone bridges, logs, stumps, fences, tents | **T** |
| **KayKit Medieval Hexagon Pack** | [`KayKit-Game-Assets/KayKit-Medieval-Hexagon-Pack-1.0`](https://github.com/KayKit-Game-Assets/KayKit-Medieval-Hexagon-Pack-1.0) `84fa4e91` | **CC0, author's own repository and `LICENSE.txt`** (the cleanest case) | 2 single trees, groups of trees, 5 rocks, hills. Board-game miniatures | T: read and imported, not rendered |
| Nature & Countryside Low Poly | [`kayquer/nature-countryside-low-poly-3d-models`](https://github.com/kayquer/nature-countryside-low-poly-3d-models) `b0a362a2` | CC0, author's own repository | 65 GLB: 11 trees, rocks, reeds, wooden and stone bridges. Retro-console look | R |
| 272 mixed low-poly models | [`mintdotgg/free-low-poly-models`](https://github.com/mintdotgg/free-low-poly-models) `430c2e2b` | CC0 claimed for Kenney and Quaternius models by a third party | About a dozen trees | R |
| CC0 texture mirror | [`Papyszoo/CC0-Public-Domain-Textures`](https://github.com/Papyszoo/CC0-Public-Domain-Textures) `fcc4ff97` | CC0 claimed by the mirror for Poly Haven, ambientCG and others | 5,757 material sets including `forest_floor`, `mud_forest`, `dry_river_pebbles`, about 40 barks. **Only 512 pixels, KTX2 format**; one file downloaded, none used | R |
| Two ambientCG ground sets | in the MegaKit mirror, `environment/ground-textures/` | CC0 claimed by the mirror | `Grass004` and `Ground037`, 2048 pixels, photographic | R (downloaded, not used) |

**Not found on GitHub under any name we tried:** KayKit "Forest Nature Pack" (CC0 on its itch.io page, **S**). The itch.io site is blocked here.

**Licence warnings**

- *Quaternius is no longer always CC0.* Since August 2026 some new packs use his own licence, which forbids passing the files on. The label
  on each pack's page decides. Both nature packs above say CC0.
- *The copies are other people's.* We could not download from the author's own shop (blocked here), so nobody has checked that the mirrored files
  are identical to his. Before shipping a pack, the owner should download it once from quaternius.com and use that copy.
- *Prefer the free part.* [`tilakpatell/tilakverse-assets`](https://github.com/tilakpatell/tilakverse-assets) holds the paid "Source" edition of the
  MegaKit (110+ models). Its licence file also says CC0, so copying is allowed, but the author sells it. We did not download it. If the
  larger set is wanted, buying it is the fair route.

### What we measured

| | MegaKit | Ultimate Stylized | Kenney | KayKit |
|---|---|---|---|---|
| Triangles, near tree | 1,646 to 6,265 (twisted red ones about 10,000) | 1,256 to 12,248 | 50 to 456 | 432 to 1,540 for a *group* |
| Surface | Painted bark with normal map, leaf cards, 1024 px | Painted bark with normal map, leaf cards, 4096 px originals | Flat colours, no textures | One shared colour palette |
| Simplified distance versions (LOD) | None | None | None | None |
| Wind data | None | None | None | None |
| Compression that Godot refuses | None | None (FBX) | None | None |
| Height as stored | 7 to 19 "metres"; the fern is 9 m wide | 2.3 to 7.5 | 0.9 to 2.0 | about 1 |
| Pivot | At the base, mesh continues 0.24 below | At the base, but **most files lie on their back** | At the base, 0.05 below | At the base |
| Godot 4.8 import | 68 of 68 loaded, no error lines | 5 of 5 tried loaded; the maple file logs 2 errors (it links to a picture on its author's disk) | 329 of 329 | 42 of 42 |
| Three.js r188 | 68 of 68 parsed | not applicable (FBX) | 329 of 329 parsed | not tested |

**Faults that must be repaired before use** (all measured; none shows up as an import error)

1. *MegaKit:* foliage is exported as "blend" instead of cut-out, single-sided, with metallic 0.4. Godot then uses its slow transparency mode
   and shows no leaf backs. Changing three values in the file header fixes it. We tested that on three files: afterwards both engines report cut-out,
   double-sided, metallic 0.
2. *MegaKit:* every file carries its own copy of the textures. The 68 files are 89.2 MB, but hold only 15 different pictures (11.4 MB)
   and 7.8 MB of everything else. Sharing the pictures is necessary to stay within our 15 MB limit.
3. *Ultimate Stylized:* birch, broadleaf and pine trees arrive lying down in Godot and Blender. The FBX files do not carry usable textures, so
   they must be paired by name.
4. *Kenney:* metallic is 1, which looks near-black without an environment map. Colours are stored in the wrong colour space, which washes them out to
   mint and peach. Our pictures correct both. One model, `log.glb`, still rendered with a black top; we did not find the cause
   and used `log_large.glb` in the sheet.

### Pictures

Same light, camera and tree positions as the agent-made grove, `previews/tree_grove_eye.jpg`. The trees were scaled to 9 to 14 m.

| Set | Contact sheet | Grove from 1.7 m | Close-up |
|---|---|---|---|
| MegaKit | `alt_cc0_quaternius_megakit_sheet.jpg` | `alt_cc0_quaternius_megakit_grove_eye.jpg` | `alt_cc0_quaternius_megakit_ground_eye.jpg` |
| Ultimate Stylized | `alt_cc0_quaternius_ultimate_sheet.jpg` | `alt_cc0_quaternius_ultimate_grove_eye.jpg` | |
| Kenney | `alt_cc0_kenney_nature_sheet.jpg` | `alt_cc0_kenney_nature_grove_eye.jpg` | |

All in [`tools/forest-kit/previews/`](../previews/). They are Cycles renders, not game screenshots. Cycles draws both sides of a leaf card, so
an engine shows thinner crowns until fault 1 is repaired.

### Verdict on the libraries (our judgement, from the pictures)

We did not compare with the agent-made kit; that is left to whoever puts the grove pictures side by side.

| Question | MegaKit | Ultimate Stylized | Kenney |
|---|---|---|---|
| Next to a warrior or rifle with realistic materials | **Fits best.** Painted bark and stone have light, wear and relief | Fits; colours are louder | **Clashes.** Large flat faces, no surface detail at all |
| From 1.7 m, close to a trunk | Good: bark grooves and mossy rock edges hold up. Crowns are a few separate balls and go dark in shade. Pine branches are broad flat sheets when they hang near the camera | Good, with fuller crowns. The pictures were not checked closer than the grove view | A trunk is a plain orange post |
| Variety for a green summer forest | 5 broadleaf, 5 pine, 5 dead, 3 rocks. The 5 twisted trees and one bush are **red** | Green broadleaf, pine, bushes. Birch is yellow and maple red (autumn) | 60-odd trees, but all toy-like, teal rather than leaf green |
| Missing for our map | Birch, logs, stumps, bridge, river, ground textures, cliffs | Logs, stumps, bridge, river, ground textures | Ground textures; it does have river tiles, bridges, logs, stumps, cliffs |
| Licence | Clean (author's page), but the files come from someone else's copy | Same | Clean (author's licence file in the copy) |

*Work to use one of them in our map (estimate, not done):* rename the models to the ids in `map.json`, scale each one, move nothing (pivots are
usable), repair the materials, share the textures, and make what no pack has: distance versions, collision shapes and wind weights.
All of it can be scripted. The distance versions are the hard part, because leaf cards cannot simply be thinned out.

*Mixing sets:* MegaKit and Ultimate Stylized come from the same author, and the styles are close enough to combine after matching the greens
(judged from separate pictures, no mixed scene was rendered). Kenney next to either would look like two different games. If one Kenney shape is
needed, such as a bridge, it should get our own wood texture.

**Which one:** MegaKit. Add Ultimate Stylized birches, recoloured green, only if birches are required; they are 6,500 to 11,000 triangles and need reducing.
Use Kenney only for a game that is low-poly throughout.

## Part B: tree generators

| Tool | Source and commit | Code licence; what about the trees it makes? | Did it run here? | Evidence |
|---|---|---|---|---|
| **EZ-Tree** | [`dgreenheck/ez-tree`](https://github.com/dgreenheck/ez-tree) `dcf309bd` | MIT. No claim on output. Bark pictures are ambientCG CC0 (`src/app/public/textures/LICENSE.md`); leaf pictures are under the project's MIT licence, so ship the MIT notice with them | **Yes**, in Node without a browser | **T** |
| Sapling for Blender 5.2 | [`irawanramadhan/add_curve_sapling`](https://github.com/irawanramadhan/add_curve_sapling) `878d950b` | GPL-3.0 code. No claim on output found | **Not run** (see below) | R |
| Sapling, original | [`blender/blender-addons`](https://github.com/blender/blender-addons), branch `blender-v2.93-release` `f2d0c03f`, folder `add_curve_sapling` | GPL | Not run. The fork above says the original does not work correctly on Blender 5 | R |
| Improved Sapling | [`abpy/improved-sapling-tree-generator`](https://github.com/abpy/improved-sapling-tree-generator) `f7ae16ff` | GPL-2.0 | Not run. Last change January 2023 | R |
| tree-gen | [`friggog/tree-gen`](https://github.com/friggog/tree-gen) `01e87218` | GPL-3.0. **README limits the output**: free "in any context apart from direct sale as assets", so its trees should not be offered as CC0 | Not run | R |
| Ghibli tree skill | [`fanhhh1103/ghibli-3d-tree-skill`](https://github.com/fanhhh1103/ghibli-3d-tree-skill) `bd22ab89` | MIT | Not run. One 585-line script for Blender 5.1+, three trees, written for coding agents. Up to 30,000 triangles per tree, five times our budget. Trunk and crown positions are fixed in the script, so a new seed varies details, not the shape | R |
| Modular Tree (Mtree) | [`MaximeHerpin/modular_tree`](https://github.com/MaximeHerpin/modular_tree) `36d55611` | GPL-3.0 | Not run. Needs a compiled C++ core; no pure-Python path in the source | R |
| proctree.js | [`supereggbert/proctree.js`](https://github.com/supereggbert/proctree.js) `c1ea9dc2` | BSD-style text at the top of the source file (not MIT) | Not run. One small file from 2012, geometry only | R |
| SeedThree | [`SkyeShark/SeedThree`](https://github.com/SkyeShark/SeedThree) `da12dcc8` | MIT code. Textures mix CC0 photographs with AI-generated pictures | Not run. Built for WebGPU, which this container lacks. 40 species, LODs and GLB export according to its README. **Worth a trial on a real Mac** | R |
| Infinigen | [infinigen.org](https://infinigen.org) | not checked | Not installed, on purpose. It makes photorealistic scenes for training vision models; the paper reports about 3.5 hours and 16 million polygons per image pair (**S**). Everything would have to be reduced and baked for a game | S |

**Why the Blender-based generators were not run.** The session's permission check refused the command that would have run Sapling for 5.2,
tree-gen and the Ghibli script inside our Blender module. We did not work around the refusal. Whether they work under `bpy` 5.3.1 is
therefore open. Sapling for 5.2 and the Ghibli script are the two worth trying if the owner allows it. PyPI has no package named
`space-colonization`; we did not search PyPI further.

### EZ-Tree in detail

Driver: [`try_ez_tree.mjs`](try_ez_tree.mjs) (commands at the top of the file).

- **Trap 1:** the npm package `@dgreenheck/ez-tree` 1.1.0 stops in Node with `document is not defined`, because it loads its textures on import.
  The library in the git repository carries the same version number but newer code without that problem. Bundling it took one `esbuild` command.
- **Trap 2:** the textures in the repository are Git LFS pointers. `fetch.py` gets the real files and checks their hashes.
- **Speed:** 0.4 to 1.2 seconds per tree on the crowded machine.
- **Repeatable:** the same settings gave a byte-identical file twice.
- **What an agent controls:** a seed and about 60 numbers in a JSON object: levels, number, angle, length, thickness, bending and twist of branches, roughness
  of the mesh, number, size and angle of leaves. There are 15 tree and bush presets (oak, ash, aspen, pine, bush).
- **What it gives:** bark and leaf-card meshes with texture coordinates, and simpler distance versions from the same skeleton.
- **What our driver had to add:** metres, a GLB file without a browser, cut-out settings, rounded leaf normals and wind weights.

| Tree | Near, triangles (wood + leaves) | Far, triangles | Against our budget (6,000 / 700) |
|---|---|---|---|
| Oak Medium, preset | 3,166 + 10,640 | 1,246 + 888 | over / over |
| Oak, tuned (fewer, larger leaf cards) | 3,166 + 2,800 = **5,966** | 1,246 + 234 | just inside / over |
| Aspen Medium, preset | 5,088 + 2,112 | 828 + 176 | over / over |
| Pine Medium, preset | 10,032 + 9,840 | 1,500 + 820 | over / over |
| Pine, tuned | 2,052 + 2,480 = **4,532** | 768 + 208 | inside / over |

The tuned trees, to repeat them: oak `--preset "Oak Medium" --height 11 --set leaves.count=4 --set leaves.size=4.6`; pine `--preset "Pine Medium" --height 14
--set leaves.count=10 --set leaves.size=3.4 --set branch.sections.1=5 --set branch.segments.1=3 --set branch.children.0=62`.

The far versions stay above 700 triangles because the mesher keeps at least three sides on every twig. They would need twig removal.
The trunk also stops at the ground: there is no part below it for slopes. Godot 4.8 and Three.js r188 load the files with cut-out,
double-sided foliage (9 of 9, no error lines). One tree is a 2.8 to 5.6 MB file, nearly all of it 1024-pixel bark photographs; trees of one species should share them.

Pictures: `alt_gen_eztree_sheet.jpg` (whole trees, and the trunk from 1.7 m) and `alt_gen_eztree_grove_eye.jpg`.

### Verdict on the generators (our judgement)

- **EZ-Tree is worth keeping as a tool.** Its trees are believable, with real branching and good bark at 1.7 m. No tree in the free
  sets offers that much variation: every seed is a new tree of the same species.
- **It does not match a hand-painted forest as it stands.** Bark and leaves look like photographs. Crown interiors are very dark. Repainting its bark
  and leaf pictures would bring it closer; we did not try.
- **Its far versions are not good enough as we made them.** They have few, very large leaves, some seen edge-on as black spikes, and the oak grows from
  11.0 to 12.5 m (pine 14.0 to 14.3 m), so a visible jump is likely when the game switches. A flat picture of the near tree is the better far version.
- **It could feed our own generator.** The branch skeleton is available separately from the mesh, so an agent could use its branching with our own bark, leaf cards and
  distance versions.
- **It makes trees and a few bushes only**: no rocks, plants or ground.

## Running it again

```
python3 fetch.py --dest DL                          # about 0.9 GB with git data, outside the repository
$PY -I inspect_assets.py DL/quaternius-megakit      # triangles, sizes, materials
$PY -I render_sheet.py --dl DL grove megakit out.jpg
```

`$PY` is `/opt/venvs/asset-pipeline/bin/python`. EZ-Tree's trees must be written to `DL/gen` for `grove ez-tree`.

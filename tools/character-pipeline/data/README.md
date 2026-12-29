# Vendored animation data (third party, CC0)

Everything here is by **Quaternius** (https://quaternius.com), from the free "standard" editions of the
*Universal Animation Library* 1 and 2, licence **CC0 1.0** (public domain dedication; the licence file is
`LICENSE` in the first repository and `LICENSE.md` in the second). No attribution is required; we give it anyway.

| file | content | source |
|---|---|---|
| `ual_subset.glb` (0.76 MB) | 53-bone rig, mannequin mesh, 10 clips at 24 fps | github.com/J-Ponzo/gltf-universal-animation-library, commit `e24c23cf2a1323488a3faa226ea7ea21f644b73e` |
| `ual30_subset.glb` (0.51 MB) | same rig, no mesh; the same 10 clips at their native 30 fps, plus `Sword_Regular_A/B` and their `_Rec` recoveries from library 2 | github.com/Dallolz/moorfall-assets, commit `1e83864f55ff8646e929ac9b73faa75df29161de` (a third-party mirror) |

sha256 of the original files (also checked by `fetch_sources.py`):

```
0ff075c7ad6855c5c2c37a171592ee8f0d6ab2f58259e2be77a9b63dd8027765  AnimationLibrary_Godot_Standard.gltf
6e65377d81558333c4093dbb144a48fd19019343d82b1a3a7992a98ec0e0543c  AnimationLibrary_Godot_Standard.bin
69591853d817488edaa8fd9bf8fc1d821eaeaf789f8627b3cd23b41c4ed67997  UAL1.glb
0815dd05531cae9bc313fc9c0ba81330bc72f8e19ec45f73738e74ddc5796a43  UAL2.glb
```

Changes made to the originals: unused clips, a stray icosphere, unused texture coordinates and all
translation/scale tracks except those of `root` and `DEF-hips` removed (they only repeat the rest pose); in the
second file the Unreal-style bone names (`upperarm_r`) were mapped to the first file's (`DEF-upper_arm.R`).
Key values are untouched.

`python fetch_sources.py --check` downloads the originals and proves that both files follow from them.
Normal builds never use the network.

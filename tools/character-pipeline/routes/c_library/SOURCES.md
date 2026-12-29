# Sources and licences (route C)

Checked 2026-12-29 by reading the files named below. Nothing from these packs is committed in this folder; `fetch_sources.py`
downloads the files pinned to a commit and checks each sha256 (`sources.json` has the full list of 32 files).
Everything used is **CC0 1.0**. Credit is not required; we give it anyway.

| what we use | author, where first published | taken from (commit) | main file, sha256 | licence statement and where it is written | rating |
|---|---|---|---|---|---|
| Knight, sword, 76 clips | Kay Lousberg, KayKit Adventurers 1.0, kaylousberg.com, 2023 | the author's own repo `KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0` (`672074b7`) | `Knight.glb` `60428e3a...5168` | "License: (Creative Commons Zero, CC0) ... free to use in personal, educational and commercial projects" in the pack's `LICENSE.txt` (sha256 `ae322141...3629`) | **strong**: first-party repo |
| Ranger outfit, hands, textures | Quaternius, Modular Character Outfits - Fantasy, standard edition, Nov 2025 | `Mesh2Motion/mesh2motion-assets` (`5f5b2342`), which holds the unpacked download with its original folder names | `Male_Ranger.gltf` `e1033a21...0196f`, `.bin` `5bbb0d42...0eff6` | "This is the standard FREE version ... License: CC0 1.0 Universal" in the pack's `License_Standard.txt` (sha256 `9eddea33...b22f`, the same hash in a second, unrelated repo, `Sayyedhash888/Ravencast`) | **good**: pack's own licence file, mirror |
| Head, eyes, brows, beard, hair | Quaternius, Universal Base Characters, standard edition, Aug 2025 | `BoQsc/gpu-marching-cubes` (`54368c08`), unpacked download with original folder names | `Superhero_Male_FullBody.bin` `459003f9...cd92f`, `Hair_Beard.bin` `bf2f46ef...3be7` | same wording in the pack's `License_Standard.txt` (sha256 `e08f717c...ff94`) | **good** |
| Clips of UAL 1 and 2 | Quaternius, Universal Animation Library (Mar 2025) and 2 (Jan 2026), standard editions | `IBimsHedebe/The-last-World` (`40ff2658`), unpacked downloads | `UAL1_Standard.glb` `69591853...7997`, `UAL2_Standard.glb` `8cee20ab...88a8` | "CC0 1.0 Universal" in each pack's `License.txt` (sha256 `d77329b0...c0de`) | **good** |
| Canonical rig | Quaternius, Universal Animation Library, standard edition | `J-Ponzo/gltf-universal-animation-library` (`e24c23cf`) | `.gltf` `0ff075c7...`, `.bin` `6e65377d...` | CC0 text in the repo's `LICENSE` | **good** |

## The first-party statement for Quaternius
`github.com/Quaternius/quaternius.github.io` is the source of quaternius.com (commit `554658aa`, 2026-11-22). The pages
`packs/universalbasecharacters.html`, `packs/modularcharacteroutfitsfantasy.html`, `packs/universalanimationlibrary.html` and
`packs/universalanimationlibrary2.html` each show the row "License: CC0", link to creativecommons.org/publicdomain/zero/1.0, and
say "Free to use in personal, educational and commercial projects. (CC0 License)" and "A portion of the kit is completely free".
`faq.html` says the licence of a kit is the one on its page and in the `.txt` file of the download.
So the chain is: author's own site says CC0 for the kit, the pack's own licence file says CC0 for the free edition, and the mirror
carries that file next to the models. What we could not do: download from quaternius.com or itch.io ourselves (blocked here), so
"these bytes are what he published" rests on independent mirrors agreeing, not on a download from him.

**Not every Quaternius pack is CC0 any more.** The same site has a `license.html`: "Quaternius Asset License (QAL) v1.0, last updated
8/28/2026". It allows use in games but forbids redistributing the assets themselves, modified or not. At that commit two packs are QAL
(`bestiarydungeonmonsterskit`, `charactersfantasyraces`); all others say CC0. A CC0 dedication cannot be taken back for files already
released, but read the pack page before using anything newer.

## Free edition or paid edition?
Quaternius also sells "Pro/Source" editions. Public repos contain those too, so a file name proves nothing. Evidence that ours is the free one:
- The licence files of the outfit and base-character packs begin "This is the standard FREE version of ...". The paid pack's file begins
  "Thanks for buying the Source version".
- The folders are named `...[Standard]` and hold only the free subset (Peasant and Ranger outfits only, one of three body types, 43 of the 120+ clips).
- The UAL files are named `UAL1_Standard.glb`, `UAL2_Standard.glb`. (For UAL the licence text itself does not say which edition.)

## Cross-checks of the mirror the domain already had (`Dallolz/moorfall-assets`, `1e83864f`)
- `UAL1.glb` is byte-identical to `UAL1_Standard.glb` above.
- `Male_Ranger.glb`, `Male_Peasant.glb`, `Superhero_Male.glb`: every vertex, normal, UV, joint, weight and index array is identical to the
  pack files. The textures are not: that mirror cut them to 1024 px and **dropped the normal and roughness/metal maps**. We use the pack files.
- `UAL2.glb` is another revision (43 clips each, but clip names differ, e.g. `Sword_Dash_RM` against `Sword_Heavy_Combo`). Not used.
- Its own statement (LICENSE.md: "Tous les modeles 3D de ce depot sont sous licence CC0 1.0") is a third party's word; on its own that is weak.

## Other CC0 humanoid warriors on GitHub
Found with GitHub search, judged from README and file lists, not downloaded.

| repo | licence evidence | style, rig, clips | why not used |
|---|---|---|---|
| `KayKit-Game-Assets/KayKit-Character-Pack-Skeletons-1.0` | author's own repo, README "CC0 Licensed" | 4 chibi skeletons (one is a warrior), KayKit rig, 90+ clips | enemies, not a hero; good for later demos |
| `GeorgeQLe/assets-kaykit-3d-characters` | third-party collection, says CC0, original licence texts in `LICENSES/` | Adventurers 2.0, more characters and clips | includes the "Mystery Monthly" series, whose free status we did not check |
| `Vuena/free-low-poly-characters-cc0` | author's own repo, CC0-1.0 | 8 blocky characters incl. a knight, 22 bones with Mixamo names, 10 clips | no sword attack clip; blocky Minecraft-like look |
| `kayquer/low-poly-characters-rigged-animated` | author's own repo, CC0-1.0 | 55 civilians, 19 bones, 10 clips | no warrior |
| `founden-bot/free-rigged-game-characters` | author's own repo, CC0-1.0 | orc cook and war boar, PBR, attack clip | not a hero; origin of the meshes not stated in the part we read |
| Quaternius Knight Pack (2018), RPG Characters (2020), Ultimate Modular Men (2022) | first-party pages say CC0 | low-poly, own rigs, about 10-24 clips | no GitHub copy with its licence file found; older, simpler look |
| Kenney Animated Characters | only `qrowdx/AnimatedCharacterKit` found, no licence field | blocky, UE5 rig | licence not evidenced there; kenney.nl is blocked here |

"No realistic or semi-realistic CC0 **knight** with rig and clips turned up" is a result of these searches, not a proof that none exists.

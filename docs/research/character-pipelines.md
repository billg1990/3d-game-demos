# How an AI agent team can make a game character

Status: demo 02, 29 December 2026. All routes are finished and compared, and five characters are in the game's folder.

Demo 02 needs a warrior: a body, a skeleton, clothes and armour that bend with it, materials, and movement. This document answers one question: **can a team of AI agents make such a character without an artist?** It covers the routes we tried, what was made by agents and what was reused, how good the results look, and what you would have to authorize to do better.

It replaces the parts about characters in [How an AI agent team can obtain 3D game assets](3d-asset-pipelines.md) (section 4.3 and the rows "Characters" and "Animation" in section 5). Its sibling for the rifle is [How an AI agent team can make a first-person weapon](weapon-pipelines.md).

**In a hurry?** Read section 1 and look at the pictures in sections 4 and 5.

**How to read the evidence.** Claims carry one of these labels. Where a table or paragraph has one label, it covers everything in it.

| Label | Meaning |
|---|---|
| **T** | Tested in this repository's Linux container, by an agent, for demo 02 |
| **R** | Not tested. The project's own license or README file was read on GitHub |
| **S** | Not tested. From web search excerpts of the vendor's own pages; the pages themselves could not be opened from here |
| **S3** | Not tested. From web search excerpts of third-party pages; treat as approximate |
| **K** | General knowledge or our own judgement, not a test result |

**Terms used below**

- *Mesh*: the surface of a model, made of triangles.
- *Rig* or *skeleton*: the bones inside a character. *Skinning* or *skin weights*: which bones move each point of the surface, and how strongly.
- *Rest pose*, here a *T-pose*: the neutral pose, arms out, in which a character is stored.
- *Clip*: one named movement, such as `walk`. A *loop* is a clip that repeats. *Keys* are the stored poses of a clip.
- *Retargeting*: applying a movement made for one skeleton to another.
- *Motion capture* (*mocap*): movement recorded from a real person.
- *Foot slide*: a foot that should stand still drifts over the ground. *Ground speed* of a clip: the speed at which its feet do not slide.
- *PBR materials*: surfaces described by colour, small bumps (*normal map*), roughness and metalness. *Ambient occlusion* (AO): soft darkening in gaps.
- *GLB*: the 3D file format all our demos use. *CC0*: public-domain-like, no conditions. *CC BY*: free, but the author must be credited.

---

## 1. Summary and recommendation

![The four candidates of round 1](../../tools/character-pipeline/previews/route_d/doc_candidates.jpg)

*The four candidates after round 1. A and B are drawn by the game engine, the two library characters by Blender, so light and scale differ.*

**Yes, for an armoured warrior (T).** Agents wrote a complete knight as code: shape, skin weights and textures, with no third-party model or image in it. It is the default hero of demo 02. In our judgement it looks like a coherent, stylised game character, clearly below the work of a good character artist when seen up close.

1. **Armour made this possible.** Plates are hard shapes, which agents build well, and a closed helmet avoids the face. The result says nothing about bare skin, hair, an open face or loose cloth.
2. **"Made by agents" has limits.** The default hero reuses a free skeleton, and some of its movements come from a free library (CC0). A second version, made by agents throughout, ships as an alternate (section 2).
3. **Movement can be written as code too (T).** All nine clips of the agent-made knight, and four of the default knight's ten, were computed from formulas. They have cleaner loops and foot contact than the library clips, but less energy and personality.
4. **Real motion capture is within reach (T).** One script gave the knight a natural jog about ten minutes after the first download. A captured sword cut was not usable as it came.
5. **A free ready-made character is the fastest good result (T).** Converting one took 10 to 25 minutes, plus about ten minutes of licence checks. You trade away originality.
6. **Agents looked at still pictures and measurements only. Nobody has seen these clips move in real time.** Your eyes on the running game are the most important missing test.

| Agents did well | Agents did badly |
|---|---|
| Plate armour, helmets, trims, painted metal and leather | Cloth: skirts and tabards behave like stiff sheets |
| Skin weights, when the same code also built the shape | Judging motion: a sword that is invisible from behind passed every number |
| Exact, repeatable files: the same script gives the same bytes | Natural irregularity: code-made movement is too regular |
| Fitting parts from different sources onto one skeleton | Faces: only shown mostly covered |

**What a human artist or an AI service would add (K).** An artist would add what agents did worst here: faces and hair, cloth that moves, movement with weight and personality, and a judgement of motion at real speed. Our closest substitutes were a closed helmet, stiff panels, library clips and still pictures. An AI model service might give faces and organic shapes quickly; we could not test one, so that is a guess (section 8). The cheapest human input is yours: ten minutes of play on the Mac.

**Recommended recipe for the next character**

1. Choose one skeleton and one set of clip names before anything else (section 3).
2. **Hero in armour or other hard clothing:** build it by code (route A).
3. **Hero with a visible face:** start from the MakeHuman body and add coded clothes (route B). Plan extra work for hair and face.
4. **Side characters:** use free library characters (route C).
5. **Movement:** library or motion capture for walking, running and idling; code for attacks and anything that must fit your camera and timing.
6. Check every version with the measuring tools, then look at pictures from the game camera.

**What to authorize next:** first play demo 02 on your Mac and tell us what feels wrong. After that, a small trial of an AI character service (about $30, section 8) and a yes or no on motion capture data that is free but not CC0. The full list is in section 10.

---

## 2. What shipped in demo 02

![The five characters, front and back](../../tools/character-pipeline/previews/final/lineup.jpg)

*Drawn by Godot at the same scale, all in the first pose of `idle`. The post is 1.8 m high.*

All files are in `demos/02-action-rpg/assets/character/`, 16.3 MB together (T). Key C in the game switches between them. The full record, with every source and known defect, is the [manifest](../../demos/02-action-rpg/assets/character/MANIFEST.md).

| File | Body and armour | Skeleton | Movement | Third-party material in it |
|---|---|---|---|---|
| `warrior.glb` (default) | Knight, 100% code (route A), crimson | Quaternius, CC0 | Mix of library and code, see below | Skeleton and library clips |
| `alternates/warrior_agentmade.glb` | The same knight in dark steel and azure | Our own table of joint positions; bone names follow the common convention | 100% code | **None**, see the note below |
| `alternates/warrior_manatarms.glb` | Coded armour around a MakeHuman body (route B) | Quaternius, CC0 | Same as the default | Head, hands, eyes, face texture and part of the skin weights (MakeHuman, CC0); skeleton; library clips |
| `alternates/warrior_ranger.glb` | Ready-made ranger (route C) | Quaternius, CC0 | 100% library | Everything except our conversion, recolouring and small clip edits |
| `alternates/warrior_kaykit.glb` | Ready-made toy-like knight (route C), with his own sword | Its own, CC0 | Its own clips | Everything except our conversion |
| `sword.glb` | Code | - | - | None |

**What "none" means.** The build of the agent-made knight opens no file but our own scripts and our joint table; the build script checks this each time, and a system-level trace confirmed it (T). It does not mean that the agents worked without examples. The shapes were first tuned around the library's joints and mannequin, and the body proportions were written from memory and not checked against a source.

| Measured (T) | Default knight | Agent-made knight | Man-at-arms | Ranger | KayKit knight |
|---|---|---|---|---|---|
| File size, clips included | 4.91 MB | 2.76 MB | 5.00 MB | 2.95 MB | 0.39 MB |
| Triangles | 29,688 | 29,688 | 39,428 | 32,488 | 4,712 |
| Height with helmet or hood | 1.95 m | 1.97 m | 1.92 m | 1.87 m | 1.50 m |
| `walk` | 1.40 m/s | 1.45 m/s | 1.40 m/s | 1.03 m/s | 0.34 m/s |
| `run` | 3.49 m/s | 3.56 m/s | 3.48 m/s | 5.97 m/s | 2.08 m/s |
| `sprint` | 5.80 m/s | 5.71 m/s | 5.79 m/s | 9.16 m/s | None |

Speeds are those at which the feet do not slide, measured on each file.

**Where each movement comes from.** "Library" is the Quaternius Universal Animation Library with our trimming, timing and sword position. The KayKit knight uses KayKit's own clips.

| Clip | Default set (knight, man-at-arms) | Library set (ranger) | Code set (agent-made knight) |
|---|---|---|---|
| `idle` | Library | Library | Code |
| `walk` | Code | Library | Code |
| `run` (normal pace) | Code, a jog | Library, a fast run | Code, a jog |
| `sprint` | Library, the same fast run | Library, knee fault repaired | Code |
| `jump_start`, `fall`, `land` | Library | Library | Code |
| `attack_1` | Code | Library | Code |
| `attack_2` | Code | None: the feet slid 26 to 37 cm on the spot | Code |

Reasons for the mix are in section 5.4.

![The default from the game camera](../../tools/character-pipeline/previews/final/game_warrior.jpg)

*The default knight from the game camera, 4 m behind and 2.5 m above the ground.*

---

## 3. One skeleton for everything

The most useful decision came before any modelling: every human-sized character uses the same 53-bone skeleton, taken from the free Quaternius library. Each mesh can then use each clip set. (The one exception is the agent-made knight: the same bone names, but our own joint positions and bone axes, so his clips are computed for his skeleton.) Mesh and clip workers could work in parallel, and we could compare meshes with the same movement, and movements on the same mesh. ([Drawing of the skeleton](../../tools/character-pipeline/previews/rig/canonical_rig.png).)

One bone was added: **`weapon_r`**, inside the right fist. A sword attached to it fits every character without adjustment.

What we learned about skeletons (T):

- **The same bone names do not mean the same skeleton.** The ready-made Quaternius outfits use the same names, but their joints sit up to 7.7 cm elsewhere and their axes are turned by up to 13 degrees. Copying clips by name bent the chest and thumbs. A script that compares rest poses first solved it.
- **Check which copy of a free file you have.** The library exists on GitHub in two copies. One was exported at 24 poses per second although the animation was made at 30. It lost the end of the run cycle and showed a 2 to 3 cm hitch at each repeat. The 30 per second copy does not.
- **The game engine changes clips.** Godot converts every clip to 30 poses per second and drops some keys. Clips made at 24 were up to 6.9 cm off at the fastest moment of the sword attack. We now make everything at 30.
- **There are no twist bones.** A real forearm twists along its length. This skeleton has a single forearm bone, and the library sword attack turns it by up to 170 degrees. Ordinary soft skinning wrings the sleeve like a sweet wrapper. Two workers ended up with the same cure: build elbows as ball joints, two rigid tubes that meet in a hidden sphere.

---

## 4. Mesh routes compared

"Agent time" is wall-clock time for one agent, including waiting for pictures on an overloaded machine (often 30 to 50 waiting jobs on 4 processors). Token cost was not recorded. A *look-and-adjust round* means: draw it, look at it, fix it.

![Route A left, route B right, in the game engine](../../tools/character-pipeline/previews/bakeoff/bake_front.jpg)

*Round 1 versions of route A (left) and route B (right), drawn by Godot with the same light, camera and clips.*

### 4.1 Route A: a knight written as code

| Field | Finding (T) |
|---|---|
| What | A knight in full plate: closed helmet, crimson plume, split skirt, armoured fingers |
| How | 78 parts, each a grid of points computed from tables and formulas. The same grid gives the texture layout, the skin weights and the paint. Textures are painted by Python, without image files |
| Result | 29,758 triangles, one 2048-pixel texture set, 5.0 MB (round 1). Builds in about 20 s on a quiet machine, without downloads, byte-identical each time |
| Quality as seen | Reads as a knight at once, also from behind. Strong shoulders, plume and trims. Close up the metal is clean but plain, and some rims show straight segments |
| Cost | About 1 h 30 min of agent time, about nine look-and-adjust rounds, 1,866 lines of Python of which 693 describe the knight |
| Reused | Only the names and positions of the joints (Quaternius, CC0). The library mannequin's proportions were measured as a guide |
| Weak | The skirt lifts as a stiff sheet in lunges; hip plates bend instead of hinging; boots look like slippers. The face was avoided, not solved |
| Verdict | **Default hero** |

The first complete version [already read as a knight](../../tools/character-pipeline/previews/route_a/README.md). Most later rounds went into which plate lies outside which, and into the plume.

**Round 2 (T).** The numbers above describe round 1; the knight that ships has 29,688 triangles and is 4.91 MB with its ten clips. A second pass of about one hour and six look-and-adjust rounds fixed most of the listed faults ([before and after](../../tools/character-pipeline/previews/route_a/before_after_poses.jpg)):

- The skirt is split into panels that part in a stride, and the hip plates are rigid and hang on the thigh.
- The boots have stepped plates, a heel and a pointed toe.
- **One design now fits two skeletons.** The shapes are drawn for our own joint table and shifted, bone by bone, onto any other. Colours are a small table, so the azure version cost seconds.

Still visible: high knees lift the skirt as stiff flaps, the plume does not move, and the shoulder plates show a dark hollow next to the neck. In the sprint the helmet cuts up to 2.9 cm into a shoulder plate. Better cloth needs extra bones in the skirt.
### 4.2 Route B: a MakeHuman body in coded armour

| Field | Finding (T) |
|---|---|
| What | A bearded man-at-arms with an open helmet, plate, mail and a crimson tabard |
| How | MPFB2, the free MakeHuman tool for Blender, makes a human body from sliders, without a window. Our scripts moved it onto the shared skeleton and used it as a tailor's dummy: they measured it, built armour around it, then threw most of the body away |
| Result | 39,428 triangles, 4.69 MB. About 85% of the triangles are ours; head, hands and eyes are MakeHuman's. Builds in about 63 s, byte-identical |
| Quality as seen | A believable face, which gives him more personality than A from the front. Helmet, nose guard and beard hide most of it. The back view is simpler than A's |
| Cost | About 2 h 5 min of agent time and about a dozen look-and-adjust rounds. About 1,700 lines of Python. Downloads of about 430 MB for the build |
| Weak | The tabard folds sharply between the legs. No moving face, no open mouth. Triangle count close to our limit |
| Verdict | **Ships as an alternate.** The best starting point when a character must show a face |

Matching MakeHuman's body to our skeleton took only about 80 lines, because the limb joints correspond one to one. In a side test the tool dressed the same body in a complete ready-made outfit [in 5.5 seconds](../../tools/character-pipeline/previews/route_b/viking_library_outfit.jpg). That is the quickest way to villagers, once its licence is settled.

**Licences (R).** The tool's code is GPLv3, its models are CC0, and its licence file says "there is no limitation on what you can do with this combined output". We use the tool to build and do not ship it. Anyone who redistributes our route B scripts together with the tool should know that the tool is GPL.

**A trap:** the outfit pack from the side test says CC0 in three places, but its model files begin with `# license AGPL3`. This is probably an old default setting. We ship nothing from it.

### 4.3 Route C: ready-made free characters

| Field | KayKit knight (T) | Quaternius ranger (T) |
|---|---|---|
| What | Toy-like knight with a large head | Hooded adventurer with realistic proportions |
| How | Script renames, trims and cleans; own 22-bone skeleton kept | Script joins outfit, head and beard, dyes it crimson, moves the clips across |
| Result | 4,712 triangles, 0.39 MB, 1.50 m tall | 32,488 triangles, 3.07 MB, 1.87 m tall |
| Quality as seen | Charming and consistent. Looks like a toy beside a realistic forest | The best face, textures and joints of all candidates. Not a knight |
| Cost | About 10 min, about 2 rounds | About 25 min, about 4 rounds |
| Weak | Knees snap by up to 67 degrees between two frames (present in the original); very small steps | The library walk slides slightly; the sword hangs level in idle and walk |
| Licence | CC0, from the author's own repository | CC0 according to the author's site and the pack's own licence file; our copies come from mirrors |
| Verdict | **Ships as an alternate**; right for a toy-like game | **Ships as an alternate**; the best fallback |

The real work is not modelling but fitting: rest poses, weapon position, trimming, and proof of licence.

**Licence checks take time and go out of date (R).** Quaternius used to mean CC0 for everything. Since 28 August 2026 his site also has a "Quaternius Asset License", which forbids passing the files on. In the version of the site we read, two packs use it; the ones we use do not. His paid packs also circulate in public repositories. We could not download from his own site (blocked here), so our files rest on independent copies that agree with each other. Details: [SOURCES.md](../../tools/character-pipeline/routes/c_library/SOURCES.md).

### 4.4 Side by side

| | A: code | B: MakeHuman + code | C: Quaternius | C: KayKit |
|---|---|---|---|---|
| Made by agents | Everything but the skeleton | Armour, clothes, beard, most textures | Conversion only | Conversion only |
| Original look | Yes | Yes | No | No |
| Triangles (round 1) | 29,758 | 39,428 | 32,488 | 4,712 |
| File size, without sword | 5.0 MB | 4.69 MB | 3.07 MB | 0.39 MB |
| Agent time to a good result | About 1.5 h | About 2 h | About 25 min | About 10 min |
| Face | Hidden | Good, mostly covered | Good | Cartoon |
| Rebuild | About 20 s, no download | 1 min after a 430 MB download | 16 s of computing after an 80 MB download | Same script |

These are round 1 figures. File sizes for A and B are without clips; C includes them. The sizes of the shipped files are in section 2.

### 4.5 The decision

The domain manager, also an agent, compared A and B in the same Godot scene from the game camera. **A won** for three reasons:

- every point, colour and skin weight is made by agents, which is what you asked us to research;
- its back view is richer, and the back is what the player sees;
- it rebuilds in seconds without a download.

B was a close second. The verdict was not unanimous: each of the three route workers recommended its own candidate. All ship as alternates in the game, so you can judge for yourself.

![The game camera view](../../tools/character-pipeline/previews/bakeoff/bake_loco.jpg)

*Route A from behind in idle, walk, run and fall: library clips on the left, coded clips on the right (round 1). The sword can hardly be seen in the first three rows. This was the main finding of the comparison, and round 2 changed the clips because of it (section 5.2).*

---

## 5. Animation routes compared

### 5.1 Library clips

The free Quaternius Universal Animation Library supplies 46 ready clips. **Quality (K):** full of energy, with real poses. **Problems we found (T):**

- **The pace is wrong for us.** The clip called "jog" is a fast run of 5.9 m/s. The next one down is a walk of about 1.0-1.1 m/s. Nothing fits the 3 to 3.5 m/s at which a player normally moves, so the game showed a run in slow motion.
- **The walk slides** by 3.5 to 7 cm per step, depending on the copy.
- **The sprint has a fault:** the shin turns by 59 to 71 degrees in one frame.
- **Most clips were not made for a sword.** The blade passed 6 cm from the thigh and the face until the arm was adjusted.

Trimming, retiming and joining the clips took part of about 45 agent-minutes, which also covered the skeleton tools and the sword.

### 5.2 Clips written as code

An agent described each movement as about 60 curves: where the pelvis is, how the foot rolls, where the sword points. A solver turns these into bone rotations. It took about 85 minutes and roughly 1,400 lines, including the preview and measuring tools. The first version of all clips was done after ten minutes; the rest was looking and fixing.

**Strengths (T):** loops close exactly, feet hardly slide on the mannequin the clips were made for, attacks start and end where the game needs them, and a change takes seconds. In our judgement the attacks, walk and jump hold up next to the library in still pictures.

**Weaknesses (T):** movement looks regular. Left and right are perfect mirror images, the sword arm swings like a pendulum, and the idle is a quiet sine wave. Weight and character appear only if someone thinks of writing them down.

**Round 2 (T).** The numbers above describe round 1. What changed:

- **The sword now shows.** It is held low, out to the right and back. From the game camera at least 99% of the blade, on average, is outside the body's outline in idle, walk, run and sprint.
- **A coded jog at 3.5 m/s** fills the gap between walk and fast run. The old coded run was replaced by a sprint.
- **Two new attacks** sweep about 180 degrees, first right to left, then back, and can be chained.
- **Less mirror-like:** left and right now differ a little, and the sword arm no longer swings like a pendulum.
- **The library's knee fault is real.** It is in the original keys, not an export error. Limiting the knee to 24 degrees per frame removed the jump and moved a foot by at most 7 cm.
- **On the armoured knight the coded clips' feet now slide by 0.1 cm or less** per step.

A small optimiser set the wrist and arm of the attacks after a first draft by hand. For about two frames in mid-swing the blade points away from the camera and nearly disappears; a trail in the game helps.
### 5.3 Real motion capture: a small test

![One gait from three sources](../../tools/character-pipeline/previews/route_d/run_mocap_library_code.jpg)

*Blender pictures. Top: a real person's jog, moved onto our knight by script. Middle: the library run. Bottom: the coded run of round 1. The first two pictures of each row are the last and first moment of the loop and must match.*

We took two recordings from the public motion capture database of Carnegie Mellon University (CMU) and moved them onto our skeleton with about 290 lines of Python (T). The first pictures existed about ten minutes after the first download. The scripts are in [`routes/d_mocap/`](../../tools/character-pipeline/routes/d_mocap/README.md).

| Measured on the knight (T) | Real jog | Library run | Coded run (round 1) |
|---|---|---|---|
| Ground speed | 3.5 m/s | 5.9 m/s | 4.6 m/s |
| Steps per second | 2.9 | 2.1 | 2.7 |
| Up-and-down movement of the hips | 8 cm | 25 cm | 8 cm |
| Swing of the shoulders, total | 22 degrees | 80 degrees | 34 degrees |
| Largest left/right difference in ankle height | 4 cm | 4 cm | 0 cm |
| Foot slide per step | 0.2 cm | 0.6 cm | 3.5 cm |

**The jog worked at the first attempt.** It has the pace the library lacks, and it looks like a person: upright, relaxed, slightly uneven. For a game hero it may be too tame.

What was wrong or missing:

- **The two ends of the cycle did not match.** The worst joint was 10.8 cm off. Spreading the error over the last 40% of the loop hid it.
- **The sword.** Nobody in the recording carried one, so the blade goes about 8 cm into the head, by our measuring script. The arm needs the same kind of correction as the library clips.
- **Fingers are not recorded.** We borrowed a closed fist from the library for the right hand; the left hand stays spread.
- **An attempt to improve the feet made them worse.** At the actor's own speed of 3.4 m/s the feet slid by 2 to 3 cm per step; an automatic correction raised this to 5 cm, so it was removed.
- **Matching the limb directions** of the two T-poses is optional: without it the feet were slightly cleaner, with it the pose is closer to the actor's.

**The sword cut was not usable as it came** ([picture](../../tools/character-pipeline/previews/route_d/sword_mocap_library_code.jpg)). The body weight is convincing, but it is a slow practice swing: the hand reaches 3.7 m/s, against 16 in the coded attack and 23 to 29 in two library attacks. The actor also crosses his arms where our knight has thick armour. It would need faster timing, a new wrist and arm, and a start and end pose that fit the game.

**To ship the jog** we would need the sword arm, a left hand, a transition to the walk, a check on your screen, and your yes on the licence. We estimate one to two agent-hours (K).

**Which recordings may be used?**

| Data | May we ship a clip made from it? | Evidence |
|---|---|---|
| **CMU database** | Probably yes, but it is not CC0. The conversion's readme says: "CMU places no restrictions on the use of the original dataset", and quotes CMU: "free for use in research and commercial projects worldwide". CMU asks for a credit line. A third-party page adds that the data itself may not be resold, even converted | R; the resale limit S3 |
| **100STYLE** (walking and running in 100 styles) | Yes, with credit (CC BY 4.0). The download hosts are blocked here | R for a converted version, S |
| **LAFAN1** (Ubisoft) | **No**: non-commercial, and changed versions may not be shared (CC BY-NC-ND 4.0) | R |
| **Bandai Namco motion dataset** | **No** for anything sold (CC BY-NC 4.0) | R |
| **AMASS** | **No**: non-commercial research only, no redistribution | S |
| **Mixamo** (Adobe) | In a finished game yes; the raw files may not be passed on, which rules out a public repository. Needs a person in a browser | S3, K |

A free pack of 40 motions, [free-3d-game-animations](https://github.com/johnisking/free-3d-game-animations), is CC0 but states that its motions are generated by code, not captured (R). We did not test it.

### 5.4 Mixing sources

The default set takes each clip from the source that did it best:

- **From the library: idle, the fast run, and the jump clips.** Their poses are richer, and they fit together after trimming.
- **From code: walk, jog and both attacks.** The library walk slides, the library has no jog, and the attacks must suit our camera and timing.

A mixed set works because all clips share the skeleton, and because the game reads each clip's ground speed instead of assuming it. It also mixes neighbouring gaits step by step: at 2.7 and 4.3 m/s the feet typically slid by 0.07 m/s (T).

### 5.5 What numbers caught and what eyes caught

**Agents judged all motion from still pictures and measurements. No agent and no person has watched these clips at real speed.** Videos exist for you: the final default set in [`previews/clip_sets/`](../../tools/character-pipeline/previews/clip_sets/README.md) (`locomotion_default.mp4`, `attacks_default.mp4`), and round 1 coded clips next to library clips in [`previews/anim_codegen/`](../../tools/character-pipeline/previews/anim_codegen/README.md).

| Defect (T) | Found by |
|---|---|
| Clips changed by the engine (up to 6.9 cm) | Measurement |
| Knees that snap within one frame | Measurement |
| Uneven sliding in the walk; hitch in the run | Measurement |
| Sword cutting into thigh or belly, impossible wrist angles | Measurement; the pictures only hinted at it |
| Sword invisible from behind; attack that does not look like a slash | Pictures from the game camera |
| Stiff skirt, slipper-like boots, shredded plume | Pictures |
| Back view too dark | Pictures from the engine |
| Blade in the head in the captured jog | Measurement by one tool; another tool passed the clip |

---

## 6. Materials and shading

- **Everything we needed survived the trip to Godot (T):** colour, metalness, roughness, small bumps and ambient occlusion. Files must not be compressed: Godot 4.8 refuses the common compression formats and still reports success.
- **Painting by formula suits armour (T).** The code knows where a plate ends, so it can place brass trims, engraved lines and worn edges exactly there. No image files are involved.
- **Ambient occlusion matters most (K).** It separates the plates. Route A computes it with rays per point in the build; route B bakes it in Blender.
- **Metal shows its surroundings (T).** The knight's steel turned strongly blue under a saturated sky and dark where it faced the ground. In a neutral scene it is grey. The cure belongs in the game's sky and lights, not in the texture. A weak light from behind also helped the back view.
- **Route B's beard and eyebrows are solid shapes (T),** not transparent cards. This avoids drawing-order faults and looks slightly carved.
- **Godot has two renderers.** All judgements use the desktop one (Forward+). In the mobile one our characters lost their direct sunlight and looked dull (T). We did not find the cause; it may be this machine's software graphics driver.

**Not verified:** nothing here has run on a real Mac or a real graphics card. Colours may differ slightly, and we have no frame rates. There are no simplified versions of the characters for the distance.

---

## 7. How we check a character

Three tools judge every candidate the same way (T). They live in [`tools/character-pipeline/qa/`](../../tools/character-pipeline/qa/README.md).

| Tool | Question | Time |
|---|---|---|
| `validate_character.py` | Does the file follow our rules: skeleton, sizes, clip names, no compression? | Under 1 s |
| `anim_metrics.py` | Do loops close, feet stand still, joints move without jumps? | Under 1 s |
| `run_godot_check.py` | Does the real engine load, play, blend and draw it? | 6-20 s; 1-4 min with pictures |

The third tool draws the character from the game camera, 4 m behind and 2.5 m above the ground. These pictures changed our decisions most. The tools were tested on 19 deliberately broken files, and every fault was reported (T).

| Limit | Warning | Failure |
|---|---|---|
| Foot slide per step | 3 cm | 8 cm |
| Loop jump, compared with an ordinary step | 0.5 times and 0.5 cm | 1.5 times and 2 cm |
| Turn of a joint in one frame, if it stands out | 20 degrees | 60 degrees |
| Foot below the ground | 2 cm | 5 cm |

These limits are our judgement, not an industry standard.

**Blind spots.** The tools do not see ugly poses, pinched skin or a sword inside the body; a separate script in `charlib` measures the sword against simple body shapes. Foot results also depend on the shoe: the coded run of round 1 slid 0.2 cm on the mannequin and 3.5 cm on the armoured knight. Measure on the character that ships.

**Final results (T).** Passed / warnings / failed, on the shipped files, at the speeds in section 2.

| Character | File rules | Movement | In Godot | Remarks |
|---|---|---|---|---|
| Default knight | 57 / 1 / 0 | 31 / 1 / 0 | 19 / 0 / 0 | Slide at most 0.4 cm. In the first frames of `land` a hanging foot is 4 cm too low |
| Agent-made knight | 53 / 3 / 0, lenient | 29 / 0 / 0 | 18 / 0 / 0 | Fails the strict file check on bone axes, by design: it has its own skeleton |
| Man-at-arms | 58 / 0 / 0 | 31 / 1 / 0 | 19 / 0 / 0 | Same landing remark, 3 cm |
| Ranger | 56 / 1 / 0 | 27 / 2 / 0 | 18 / 0 / 0 | The library walk slides up to 4.7 cm |
| KayKit knight | 39 / 12 / 0, lenient | 20 / 3 / **2** | 17 / 0 / 0 | Knees snap by up to 67 degrees; the original has the same fault |

"Lenient" turns differences from our shared skeleton into warnings. We also ran the game's own tests on a copy of the game with these files. The character tests pass for all five.

---

## 8. AI services for characters: not tested

Services such as Meshy and Tripo turn a sentence or picture into a 3D model, add a skeleton and offer movements. **We could not try them.** There are no keys, and their hosts are blocked here. Nothing below says whether they would beat route A or B. The general comparison is in [the assets document](3d-asset-pipelines.md), sections 4.1 and 4.3.

**What changed or became clearer since that document** (searched on 29 December 2026)

| Item | Finding | Evidence |
|---|---|---|
| Meshy, price | Pro plan $20 per month with 1,000 credits and API access. Rigging 5 credits, ready-made movement 3 each | S |
| Meshy, text to movement | Exists: 10 credits per request, or 3 in a faster mode | S |
| Meshy, rights | Paid plans: you own the output. Free plan: CC BY 4.0 | S |
| Tripo, rights | Paid plans allow commercial use. For the separate API a company blog says so, but we did not find the terms themselves | S |
| Hunyuan Motion through fal.ai | Text to movement, $0.08 each, returns FBX | S |
| Armour, hands and fingers | No independent test found. Tripo itself calls automatic rigging a first pass that needs inspection | S |

**A small trial we propose**

| Step | What | Success means |
|---|---|---|
| 1 | Make one picture of an original warrior in our style. Without an image service, use a picture of our own knight | No recognisable franchise design |
| 2 | Generate up to ten models, keep the best | Whole back and hands, under 40,000 triangles after reduction |
| 3 | Rig it with the service | Our Godot check loads and plays it; shoulders, elbows and hips hold in the attack pose |
| 4 | Move our clips onto it with our retargeting tools; also order two or three movements from the service | Feet slide under 3 cm per step, no jumps above 20 degrees |
| 5 | Same Godot scene, camera and sword as A and B. Show you the three pictures without names | You prefer it, or you do not |

**Stop rule:** if no model of ten survives step 3, use the service for faces and background characters only.

**What you would have to authorize**

- **Account:** Meshy, Pro plan. It covers model, rig and movements in one place. Tripo or fal.ai are alternatives.
- **Key:** stored as an environment secret, never in chat or in the repository.
- **Hosts to allow:** `api.meshy.ai` and the host its files are downloaded from (names K; confirm during setup).
- **Budget:** about **$30**. One month of Pro is $20 (S). Ten textured models (30 credits each), three rigs and ten movements are about 415 credits by our sum, well within its 1,000. The rest is reserve and a few concept pictures.
- **Agent time:** we expect 2 to 4 hours (K), mostly fitting and checking.

**What we expect to go wrong (K):** plates fused with the body, so that they bend like rubber; messy fingers; invented back sides; light painted into the colours; no separate metal and cloth; a skeleton with other names and axes. The last one we can already handle.

**Free alternatives with open code** (UniRig, Kimodo, HY-Motion) need a graphics card with 8 to 26 GB of memory (R). We have none here.

---

## 9. Lessons for the next demo

1. **Agree on the interface first.** Skeleton, clip names, sizes and facing direction were fixed before work began. Six workers could then work side by side, and their parts fitted.
2. **Assign skin weights, do not guess them.** Code that builds a plate knows which bone carries it. Skirt, hip plates and trousers must share one rule: a 4% difference pushed the leg through the skirt.
3. **Design in the pose that will be seen.** Shoulder plates were modelled with the arm down, then converted to the T-pose by script. They look stretched in the T-pose and right in the game.
4. **Keep one description for shape, texture, weights and paint.** This is why the knight's trims follow its edges and why changes stay cheap.
5. **Look from the player's camera, early.** The hidden sword shows only in pictures from behind.
6. **Check the source before repairing the symptom.** A better copy of the free library halved the foot slide of the walk, from 7.1 to 3.5 cm per step, without any repair.
7. **Prefer files written directly.** Editing clips as plain numbers in the file gave exact lengths. Blender's exporter added frames and tracks.
8. **Pin every source** to a version and a fingerprint, and keep its licence text. Read the headers inside the files as well as the readme.
9. **Agents share a machine; treat it that way.** One worker stopped its own job by name and also stopped the jobs of two others. Another nearly deleted pictures in folders that belonged to others; the permission check blocked it. Now: stop jobs by number, delete by exact name, use distinct script names.

**What it cost**

| Work package, round 1 | Agent time | Look-and-adjust rounds |
|---|---|---|
| Skeleton tools, library clips, sword, placeholder | 45 min | About 2 for clips, 3 for the sword |
| Route A: coded knight | About 1 h 30 min | 9 |
| Route B: MakeHuman and coded armour | About 2 h 5 min | About 12 |
| Eight coded clips | About 1 h 25 min | 2 to 5 per clip |
| Route C: two library characters | About 1 h 20 min, of which conversion 35 min | About 2 and 4 |
| Checking tools | 45 min | 4 for pictures, 4 for walking |
| **Sum, round 1** | **About 7 h 50 min, in parallel** | |
| **Round 2** | | |
| Motion capture test | About 10 min | 1 |
| Clip sets: visible sword, jog, sprint, two new attacks | About 1 h | Several for the sword arm; 2 optimiser rounds for the attacks |
| Knight polish, colour tables, our own skeleton table | About 1 h | About 6 |
| This document, first version | About 5 min | - |
| Integration: five final files, manifest, final checks and pictures | About 1 h 30 min | 2 |
| **Sum, round 2** | **About 3 h 45 min, in parallel** | |

Together about 11 to 12 agent-hours for five characters, a sword, three clip sets and the checking tools. A large part was waiting: about half of the time for route A. The domain manager's planning, download tests and reviews are not included, and token cost was not recorded. The times come from the workers' own reports, or for the clip sets from file times, and are approximate.

---

## 10. Open questions and requests for the owner

In order of value. None of them blocks demo 02. Questions about art style, free asset hosts and CC BY are also in [the assets document](3d-asset-pipelines.md), section 6.

| # | Decision | What it unlocks | What to authorize |
|---|---|---|---|
| 1 | **Play demo 02 on your Mac.** Cycle through the characters; watch walk, run, jump and attack. What feels wrong? | The only real judgement of movement, and the first check of colours and speed on real hardware | About ten minutes of your time |
| 2 | **Which character do you prefer as the hero?** | The direction for the next character: more code, or a visible face | An answer |
| 3 | **May we ship movement made from the CMU recordings?** Free to use, credit requested, but not CC0 | A natural jog and walk now, and a large choice of everyday movements | Yes or no, and a credits page |
| 4 | **Is CC BY material acceptable?** | The 100STYLE walking and running data, and many more models | Yes or no; hosts `zenodo.org` and `theorangeduck.com` |
| 5 | **Trial of an AI character service** (section 8) | A tested answer on generated heroes, faces and side characters | Meshy Pro account, key as an environment secret, `api.meshy.ai` and its download host; about $30 |
| 6 | **Allow the free authors' own sites** | Files straight from the author, which closes the gap in our licence proof | No credential. `quaternius.com`, `itch.io`, `kaylousberg.com`, `kenney.nl` |
| 7 | **Do we need faces, hair or moving cloth?** | A clear goal for the next research step | An answer. Cloth: extra skirt bones moved by the game, no cost. Faces: route B with extra work, a generated head, or a paid artist for the head alone |
| Later | **A computer with a graphics card** | Open rigging and text-to-movement tools without fees per use | A cloud GPU account and `huggingface.co` |

---

## 11. Appendix

### 11.1 Which numbers are current

- **Library run: 5.9 m/s.** Measurements range from 5.82 to 5.99 depending on tool, copy and shoe. Early planning notes that call it a jog of 3 to 3.5 m/s are wrong.
- **Library walk: 1.10 m/s** from the 24 per second copy (used in the placeholder), **1.00 m/s** from the 30 per second copy, 1.03 on the ranger. An early report says that the walk fails the slide check; that was an older version. The current result is a warning.
- **Coded run: 4.6 m/s in round 1.** Round 2 replaced it with a jog (3.5 m/s) and a sprint (5.7 m/s on the agent-made knight).
- **Sprint:** an early report left it out for sliding. The corrected tool found no slide; the remaining fault is the knee.

### 11.2 Sources and licences

Full fingerprints, quotes and caveats: [route C sources](../../tools/character-pipeline/routes/c_library/SOURCES.md), [clip data](../../tools/character-pipeline/data/README.md), [motion capture](../../tools/character-pipeline/routes/d_mocap/README.md). All licence files below were read (R).

| Material | Taken from | Version, fingerprint (start) | Licence | Used in |
|---|---|---|---|---|
| Quaternius Universal Animation Library, 24 per second | github.com/J-Ponzo/gltf-universal-animation-library | `e24c23cf`; `0ff075c7` | CC0 | Skeleton, placeholder |
| The same at 30 per second, and library 2 | github.com/Dallolz/moorfall-assets | `1e83864f`; `69591853`, `0815dd05` | CC0 (mirror) | Library clips |
| Quaternius ranger outfit | github.com/Mesh2Motion/mesh2motion-assets | `5f5b2342`; `e1033a21` | CC0 (pack's own licence file, mirror) | Ranger |
| Quaternius base character | github.com/BoQsc/gpu-marching-cubes | `54368c08`; `459003f9` | CC0 (same) | Ranger |
| Quaternius library 1 and 2, original downloads | github.com/IBimsHedebe/The-last-World | `40ff2658`; `69591853`, `8cee20ab` | CC0 (same) | Ranger |
| KayKit Adventurers 1.0 | github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0 | `672074b7`; `60428e3a` | CC0 (author's repository) | KayKit knight |
| MPFB2, version 2.0.18 | github.com/makehumancommunity/mpfb2 | `30c159e4` | Code GPLv3, assets CC0, output unrestricted | Build tool for the man-at-arms |
| MakeHuman system assets | github.com/Makehuman-2/MH2_Asset_Repository_CCO | release `CC0`; `344e7cae` | CC0 | Man-at-arms: skin, eyes |
| MakeHuman Viking pack | same | `3360490b` | **Contradictory** (CC0 and AGPL3) | Not used |
| CMU motion capture, BVH version by B. Hahne | github.com/una-dinosauria/cmu-mocap | `09a07f54`; `4080728a`, `6b0e2dfc` | Free to use, credit requested; not CC0 | Test only, not shipped |

### 11.3 Reproduction

```bash
PY=/opt/venvs/asset-pipeline/bin/python
cd tools/character-pipeline
$PY build_all.py --verify                                   # what ships, compared byte by byte
$PY routes/a_codegen/build_knight_a.py --out <dir>          # route A
$PY routes/b_mpfb/setup_mpfb.py --dir <dir>                 # route B: downloads about 430 MB
routes/c_library/build_all.sh <dir>                         # route C: downloads about 80 MB
$PY routes/d_mocap/fetch_cmu.py <dir>                       # motion capture test: 1.3 MB
$PY routes/d_mocap/retarget_bvh.py --bvh-dir <dir> --out <dir>/clips_mocap.glb
```

Setup, options and the remaining steps are in the [pipeline README](../../tools/character-pipeline/README.md) and in the README of each route: [A](../../tools/character-pipeline/routes/a_codegen/README.md), [B](../../tools/character-pipeline/routes/b_mpfb/README.md), [C](../../tools/character-pipeline/routes/c_library/README.md), [D](../../tools/character-pipeline/routes/d_mocap/README.md), [coded clips](../../tools/character-pipeline/anim_codegen/README.md).

### 11.4 Web sources

Read on GitHub: [CMU mocap conversion](https://github.com/una-dinosauria/cmu-mocap), [LAFAN1](https://github.com/ubisoft/ubisoft-laforge-animation-dataset), [Bandai Namco dataset](https://github.com/BandaiNamcoResearchInc/Bandai-Namco-Research-Motiondataset), [100STYLE retarget](https://github.com/orangeduck/100style-retarget), [free-3d-game-animations](https://github.com/johnisking/free-3d-game-animations).

Search excerpts only: [CMU on Papers with Code](https://paperswithcode.com/dataset/cmu-motion-capture), [100STYLE](https://ianxmason.github.io/100style), [AMASS license](https://amass.is.tue.mpg.de/license.html), [Mixamo FAQ thread](https://community.adobe.com/t5/mixamo-discussions/mixamo-faq-licensing-royalties-ownership-eula-and-tos/td-p/13234775), [Meshy plans](https://meshy.ai/pricing), [Meshy API pricing](https://docs.meshy.ai/api/pricing), [Meshy commercial use](https://help.meshy.ai/en/articles/9992001-can-i-use-my-generated-assets-for-commercial-projects), [Tripo commercial use](https://www.tripo3d.ai/help/privacy-policy/how-to-use-tripo-models-commercially), [Tripo on API rights](https://www.tripo3d.ai/blog/ai-3d-commercial-use-license), [Tripo rigging limits](https://www.tripo3d.ai/blog/auto-rigging-vrchat-avatars), [Hunyuan Motion on fal.ai](https://fal.ai/models/fal-ai/hunyuan-motion/llms.txt).

# How an AI agent team can make a first-person weapon

Status: **draft**, December 2026. The survey (sections 5 to 8) is finished. Sections 1, 3, 4 and 9 wait for the results of our own rifle; every gap is marked `TODO(round 2)`.

Demo 03 needs a detailed rifle that fills the corner of the screen for the whole game, with a believable reload. This document answers two questions: how can agents make that without an artist, and what else could we have done, at what cost to the owner? It is a companion to [How an AI agent team can obtain 3D game assets](3d-asset-pipelines.md), which covers the general picture and the AI services in more detail.

**How to read the evidence.** Every claim that matters carries one of these labels.

| Label | Meaning |
|---|---|
| **T** | Tested in this repository's Linux container, by an agent, for demo 03 |
| **R** | Not tested. The project's own license, README or report was read on GitHub |
| **S** | Not tested. From web search excerpts of the vendor's or author's own pages; the pages themselves could not be opened from here |
| **S3** | Not tested. From web search excerpts of third-party pages; treat as approximate |
| **K** | Not tested. General knowledge, not checked for this document |

Prices are from December 2026 and change monthly. Re-check any of them before paying.

**Terms used below**

- *View model*: the weapon (and hands) drawn in front of a first-person camera. It is a separate object with its own camera settings, not the gun other players would see.
- *Hard-surface*: manufactured shapes with flat faces and crisp edges, such as machines and weapons, as opposed to bodies, plants or cloth.
- *Bevel*: a narrow rounded strip along an edge. Real edges are never perfectly sharp, and the strip catches the light. Without it a model looks like cut paper.
- *PBR textures*: the set of images that describe a surface: base colour, normal (small bumps), roughness and metalness.
- *Baking*: calculating detail once, slowly, and storing it in an image. *Normal map baking* stores small bumps and rounded edges; *ambient occlusion* stores the soft darkening in corners and gaps.
- *Topology*: how the triangles of a model are laid out.
- *Node animation*: moving whole rigid parts, such as a magazine sliding out. *Skeletal animation*: bending one continuous skin with bones, as in a hand.
- *Clip*: one named animation stored in the model file, such as `reload`.
- *Rig*: the bones inside a model. *Inverse kinematics (IK)*: working out elbow and shoulder angles from where the hand should be.
- *glTF/GLB*: the open 3D file format all our demos use.
- *CC0*: public-domain-like, no conditions. *CC BY*: free, also commercially, but the author must be credited.

---

## 1. Summary and recommendation

> TODO(round 2): rewrite this section last, once our own rifle is finished and compared with the baselines below. The bullets are what the survey already supports.

- **Free weapon models are better than expected, but the best ones come with strings (T).** A complete free set exists with a detailed rifle, gloved arms and three reload animations. It copies a real rifle and requires credit. Nothing we found is at once detailed, original in design, animated and free of conditions.
- **The quickest usable fallback is a rigged low-poly rifle** whose magazine, trigger, bolt and charging handle already move separately (T). It has no animations, looks flat up close, and its license statements disagree (section 5).
- **An AI-generated rifle looked richer than any CC0 model we rendered, but it is one fused lump (T).** Its magazine cannot come out without rebuilding the parts around it. Services now offer part splitting; we could not test them.
- **Writing weapon models as Blender scripts is an established approach (R).** Section 5.2 lists four public projects. One reports about $55 to $360 of model usage per photorealistic weapon.
- **Hands are cheaper than we assumed (T).** One script of about 70 lines put three different rigged arms into a rough grip on our rifle. Closing the fingers properly and animating a reload is the real work, and was not tested.
- **License labels were wrong or contradictory for three of the sources we checked (R, S).** Always trace a model to its author's own page.
- TODO(round 2): our own result, how it compares, what it cost, and the recommendation.

---

## 2. What a first-person rifle needs

**What the camera sees.** The rifle sits 20 to 40 cm from the camera in the lower right. In the resting pose the player sees the top, the rear and the left side of the receiver (the central body), the sight and the front half. The magazine and grip are below the picture and the stock is behind the camera. During the reload the rifle rolls and tilts so that the left side, the magazine and the opening it goes into come into view. Detail belongs on the top and left; the right side and stock matter far less.

**What must move.** A reload only reads as a reload if separate parts move:

| Part (exact name in the file) | Motion |
|---|---|
| `body` | The whole weapon: recoil, tilt during the reload, slight sway |
| `magazine` | Slides out, falls away; a new one arrives and clicks in |
| `charging_handle` and `bolt` | Pulled back and released to load the first round. The handle is on the left, where the camera sees it |
| `trigger`, `selector` | Small movements |

This has a consequence for every alternative below: a model is only useful if these parts are separate, or can be separated **with a finished surface behind them**. When the magazine leaves, the player looks into the hole.

**The contract with the game.** The game team and the weapon team worked at the same time. That was possible because the names, axes and clips were fixed first and a grey-box rifle with the final structure was delivered before the detailed work began.

| Item | Value | Where it is defined |
|---|---|---|
| Dimensions, pivots, travel distances, names | One Python file that both the model and the animation code import | [`rifle_spec.py`](../../tools/weapon-pipeline/rifle_spec.py) |
| Clip lengths, moments for sounds and ammunition count, position in view | One JSON file that the game reads at start | [`rifle.meta.json`](../../demos/03-forest-fps/public/assets/weapons/rifle.meta.json) |
| Same, for people | Conventions, node tree, clips | [`MANIFEST.md`](../../demos/03-forest-fps/public/assets/weapons/MANIFEST.md) |
| Axes | Barrel along -Z, +Y up, metres, origin at the top of the grip | All three |
| Clips | `idle`, `fire`, `reload`; optional `draw`, `inspect` | All three |
| Budget | At most 5 MB, about 15,000 to 40,000 triangles, no mesh compression | Domain decision |

**Design rule.** The rifle ("FR-27 Kestrel") is an original fictional design. It uses generic features of modern rifles, but no real product's exact look, name or markings. Most free models below break that rule: their licenses cover the 3D file, not the trademarks or design of the real product (K, not legal advice).

---

## 3. Our pipeline: a scripted Blender model with baked textures

> TODO(round 2): describe the finished model: triangles, textures, file size, build time, number of look-and-adjust rounds, agent time, final previews, known weaknesses.

The approach is code only: Blender runs as a Python module, without a window or a GPU. The following was measured before the real work started (T).

| Question | Finding (T) |
|---|---|
| Does scripted hard-surface modelling give the same result every time? | Yes, for the method we use: cuts with the Boolean modifier (exact solver), rounded edges with the Bevel modifier, then Weighted Normal and automatic unwrapping. Two separate runs gave identical results. In demo 01 a different bevel function (`bmesh.ops.bevel`) had reordered its output between runs, so we avoid it |
| Can textures be baked without a GPU? | Yes. At 2048x2048, two CPU threads and a 4,000-triangle part: normal map 24 s, ambient occlusion 109 s, colour 13 s, roughness 13 s. About a quarter of that at 1024x1024 |
| Do small rounded edges cost triangles? | Not necessarily. Blender's Bevel shader node can be baked into the normal map, which makes cut-outs look rounded without extra geometry |
| How fast is a preview? | A 1280x720 first-person render of the grey-box took 15 s on two threads |

**A failure that reports success.** Joining parts that have no material leaves an empty material slot. The bake then prints one information line (`No active image found in material slot (0)`), returns "finished" and leaves the image untouched: a flat normal map and black occlusion. The fix is to clear the material list first and to check that no baked image is a single constant colour.

> TODO(round 2): which parts were modelled, in what order, what looked wrong and how it was found.

---

## 4. Our pipeline: animation written as code

> TODO(round 2): describe the finished clips: durations, event times, preview sheets, look-and-adjust rounds, what made the motion look mechanical, what still looks wrong.

- **No skeleton.** A rifle is made of rigid parts, so each part is moved directly (node animation).
- **Several parts, one clip (T).** In Blender each part gets its own action per clip, placed on a track with the clip's name (an "NLA track"). The exporter merges tracks with the same name into one glTF animation. Clip lengths came out exact when the keys started at frame 0 at 60 frames per second.
- **A part that does not move in a clip has no track in it (T).** The exporter drops constant channels. The game must not expect every part in every clip.
- **Three.js finds the parts by name (T),** for example `magazine.position`. Names must not contain dots or spaces.
- **Two materials on one part break the naming (T).** Three.js then splits the part into `name_1` and `name_2`. We use one material per part.
- **Checked in the game's own engine (T).** A headless browser with software WebGL loads the file in Three.js, plays a clip to a chosen time and saves a picture, in about 2 s when the machine is not busy. The Khronos glTF validator also runs. A Blender render is not a substitute: the player sees the Three.js result.

> TODO(round 2): the checks the final build runs, and what they caught.

---

## 5. Alternatives: free model libraries

**How this was tested.** We searched GitHub, the only model source reachable from here, and downloaded single files from the most relevant projects. We inspected them in Blender, turned and scaled them into our axes, and rendered them with **our** first-person camera. No downloaded file is in this repository; only the preview pictures are. Kenney, Quaternius, Poly Haven, Sketchfab, itch.io, OpenGameArt, Poly Pizza and Fab are blocked from here (T), so a wider search needs their hosts.

![Our placeholder and five candidates in the same first-person view](../../tools/weapon-pipeline/previews/baseline_compare_fp.png)

> TODO(round 2): add our finished rifle to this picture. "Our grey-box placeholder" is the first blockout.

### 5.1 Candidates

| Candidate | Triangles, textures | Separate moving parts | Animations | Hands | License | Evidence |
|---|---|---|---|---|---|---|
| **Kenney blaster-repeater** ([Starter Kit FPS](https://github.com/KenneyNL/Starter-Kit-FPS)) | 700; one shared colour image | One small extra part, no trigger. Some other blasters in Kenney's kit have a separate `magazine` | None | No | CC0, stated in the README | **T** |
| **Quaternius AssaultRifle2_2** ([mirror](https://github.com/Touhid-HZ/shooter-asset-library)) | 1,792; plain colours | None: split by colour, not by part. The magazine would have to be selected by hand | None | No | CC0 according to the mirror | **T** |
| **Flat Guns West, assault rifle** by Pichuliru ([mirror](https://github.com/petroulacl/fps-asset-kit)) | 4,353; plain colours | **Yes, 13 parts on bones**: magazine with a visible cartridge, trigger, selector, charging handle, bolt, dust cover, sights, stock | None | No | **Unclear**: CC0 on OpenGameArt, CC BY 4.0 on itch.io (S) | **T** |
| **AR-7 "Vanguard"** ([AAA Weapon Pack](https://github.com/jaineil32624/AAA-Weapon-Pack)) | 25,240 plus collision shapes; 4096 px PBR | Magazine and glass only. Bolt, trigger and handle are part of the body | None | No | CC BY 4.0 for models, MIT for code | **T** |
| **"FPS AK-74m animations"** by Cransh ([mirror](https://github.com/Ayush-Mohanty/FPS-Arms-3D)) | 40,023; 4096 px PBR | Yes: rifle, two magazines, trigger, safety | **Eight: idle, draw, walk, run, shot and three reloads** (2.6 to 3.5 s) | **Yes, gloved arms** | CC BY 4.0 in the file. The mirror wrongly says MIT | **T** |
| **fc-weapons**, 27 weapons ([repository](https://github.com/zees-games/fc-weapons)) | The rifle inspected: 40,192; 1024 px PBR | In that rifle: body, bolt, furniture, magazine, stock | None in that file | No | Mixed: mostly CC BY 4.0, some CC0, listed one by one in `CREDITS.md`, although the README speaks of "CC0 packs" | **T** for that rifle, R for the rest |

**Kenney and Quaternius.** Usable in seconds and safe to ship. From our camera they look like toys: large flat faces, no surface detail. They suit a stylized game, not the rifle demo 03 is about.

**Flat Guns West.** The best technical fit among the simple models. We moved its magazine bone from a script and the magazine came out cleanly, with a cartridge on top ([picture](../../tools/weapon-pipeline/previews/baseline_flatguns_side.png)). Our own animation code could drive it after renaming parts. Up close it is flat black shapes, and it closely resembles a real rifle family. Do not ship it before the author confirms one license.

**AR-7 "Vanguard".** The closest relative of our own pipeline: it was also built by Python scripts in Blender and baked to PBR textures. It holds up well from our camera ([first person](../../tools/weapon-pipeline/previews/baseline_ar7_fp.png), [magazine out](../../tools/weapon-pipeline/previews/baseline_ar7_side.png)). A reload would need the charging handle, bolt and trigger rebuilt as separate parts, and the credit line. This is the quality bar our rifle should be compared with.

**"FPS AK-74m animations".** It already contains what demo 03 is trying to make, including hands:

![Six moments of the free animated reload](../../tools/weapon-pipeline/previews/baseline_animated_reload_fp.png)

*Shown at the author's camera position with a 65 degree field of view, textures reduced to 1024 px. "FPS AK-74m animations" by Cransh, CC BY 4.0.*

We would not ship it: it copies a real rifle, needs credit, and tells us nothing about making our own. We could not find this title through web search, and another of the author's models credits other people for its hands, so the origin of the parts would need checking first. It is an excellent reference for timing and staging. Two practical notes: its textures total about 94 MB before reduction, and passing the file through Blender damaged the arms, while Three.js showed the original correctly (T).

### 5.2 Other projects that write weapons as code

These matter more for our question than the free models do, because they use the same method.

| Project | What it shows | Evidence |
|---|---|---|
| [parametric-gunsmith](https://github.com/archangel110124/parametric-gunsmith) | Parallel AI agents built a carbine, one Python program per part, against a shared file of dimensions. 169,259 triangles, 21 parts (counted by us). Its lessons match ours: write the dimension contract first, fix left and right early, and check after every cut that the part still exists. No license file, so read it but do not copy from it | R, T for the counts |
| [Six weapons by Claude Opus 5.5](https://github.com/Cryptopiy/Claude-Opus-5.5-Guns-3D-Models) | Six render-quality weapons with 100,000 to 850,000 faces. Self-reported: 44.6 active hours and about $1,003 of model usage in total, **$55 to $359 per weapon**. Not game-ready: too heavy, and delivered as Blender files | R |
| [AAA Weapon Pack](https://github.com/jaineil32624/AAA-Weapon-Pack) | Twelve weapons from one reusable script toolkit, with a build, bake and export pipeline. The README does not say whether AI wrote the code | R, T for one model |
| [zee-gs-weapons](https://github.com/zees-games/zee-gs-weapons) | Scripts combine CC0 parts into new guns. Its [notes on the view model](https://github.com/zees-games/zee-gs-weapons/blob/main/docs/view-model.md) are the most useful text we found on reload staging. A play test reported "no proper reload animations" until the gun was lifted and rolled so that the magazine was on screen | R |

### 5.3 Conclusion

- **For a stylized game,** take a CC0 blaster. It costs minutes.
- **For a quick realistic prototype with credits,** free CC BY models with separate parts, and even with finished reloads, exist. This is better than we expected.
- **For a detailed, original, animated rifle without conditions,** we found nothing. That is the case for making our own.
- **Do not trust the license label of a repository.** One mirror says MIT over a CC BY model. One pack carries two licenses on two sites. One README says "CC0 packs" while its own credits list is mostly CC BY. Mirrors often pass on files from Sketchfab or OpenGameArt; the author's page decides.

---

## 6. Alternatives: AI 3D generation

The [sibling document](3d-asset-pipelines.md#41-text-to-3d-and-image-to-3d) lists the services, prices and failure modes. This section covers what is specific to a weapon. No service could be called from here: the APIs are blocked (T) and there are no keys. We could, however, examine a finished example.

### 6.1 A real sample: rifles made with Tripo

The [Sint 3D](https://github.com/inhabitants/sint-3d) collection (CC BY 4.0) states that its weapons started as text or drawings, were turned into 3D by Tripo, and were then reduced to about 50,000 triangles by a script (R). We inspected two of its rifles (T).

![A generated rifle, and what happens when the magazine is cut out](../../tools/weapon-pipeline/previews/baseline_tripo_side.png)

*"Compact Rifle", 3D model by Sint.fyi, CC BY 4.0. Left: as delivered. Right: after our cut.*

| Question | Finding (T, two files) |
|---|---|
| Are the parts separate? | **No.** Each file is one object. In one rifle all 24,932 points form a single connected surface; in the other, all but 183 do |
| Can the magazine be cut out by script? | Not cleanly. Our quick attempt left torn edges, a strip hanging from the body, and no opening for the magazine, because nothing was ever modelled inside. A careful cut would look better but would still need a new magazine top and a new opening |
| How does it look from our camera? | Richest of all candidates at first glance, with rails, screws and worn metal ([picture](../../tools/weapon-pipeline/previews/baseline_tripo_fp.png)). Closer up, flat faces ripple, edges look melted, and small parts have no clear function |
| Textures | 2048 px colour, normal and roughness/metalness images. Usable, but highlights and shading are painted into the colour image, so they do not follow the game's light |
| Topology | About 50,000 triangles in one piece. We did not study the layout further |

Two files from one service, already reduced by a third party, are a small sample. Newer versions may do better.

### 6.2 Is the "fused parts" problem being solved?

Yes, partly. Part splitting is now a normal product feature. We found no independent test on weapons, and nothing that promises correct **inner** surfaces such as a magazine opening.

| Offering | What it does | Indicative cost | Evidence |
|---|---|---|---|
| **Tripo** segmentation and part completion | Splits a finished model, then fills in the hidden sides of a part | 40 credits to split, 50 to complete; another page says 5 per part | S |
| **Tripo** `generate_parts` option | Generates the model in parts from the start, but **without textures** | About $0.30 per model through a reseller | S, price S3 |
| **Meshy** Auto Split | Splits a model, optionally into 2 to 10 parts named in a prompt. Offered under 3D printing. One language version of the page says prompts are temporarily unavailable | 10 credits. The API needs a Pro plan, about $20 a month with 1,000 credits | S |
| **Hyper3D Rodin** "Bang" | Divides a model into closed components, repeatedly if wanted; strength 1 to 12 | Not found | S3 |
| **Hunyuan3D** part generation, through fal.ai or Tencent | Splits and completes parts | About $0.45 per call; another fal.ai page lists $0.04, not resolved | S |
| **Hunyuan3D-Part** (open weights: P3-SAM and X-Part) | Same idea on your own GPU; the public version is a reduced one (S) | Free, own GPU. License excludes the EU, UK and South Korea | R |
| **PartCrafter** | One image to several separate parts | Free, NVIDIA GPU with at least 8 GB. MIT | R |
| **PartPacker** (NVIDIA) | One image to parts | About 10 GB of GPU memory. **Non-commercial only** | R |
| **OmniPart, HoloPart** | Parts guided by a mask; completing hidden sides of parts | Free, GPU. MIT code | R |

Maturity, in our judgement (K): good enough to separate a visible magazine from a body, not proven for clean mechanical fits. A part generator does not know that a bolt slides 85 mm inside a receiver.

### 6.3 A realistic hybrid workflow

1. An image model draws the rifle from the side, from a written design brief.
2. An image-to-3D service turns the drawing into a model.
3. An agent measures it, scales it, and rebuilds the moving parts and the openings behind them as clean scripted Blender parts. The generated model serves as the body, or only as a visual guide.
4. Our animation code moves the parts, unchanged, because the part names are the same.
5. Validation and the same first-person pictures as for every other candidate.

| Expected to win (K) | Expected to lose (K) |
|---|---|
| First impression, varied small detail, wear | Flat faces and crisp edges at 20 to 40 cm |
| Curved or organic shapes: stock, grip, fantasy weapons | Parts that must fit and slide |
| Many weapons quickly, seen from a distance | Small changes later: a script changes one number, a generated model starts again |

For one hero rifle we expect scripted modelling to win. For a rack of background weapons we expect generation to win. Both are guesses until the trial below.

### 6.4 What a small trial would need

| Item | Request |
|---|---|
| Account and key | One **fal.ai** key. It covers several 3D models plus part splitting. Alternative: a Tripo key |
| Network hosts | `fal.run`, `queue.fal.run` and the download hosts under `fal.media` (host names K; confirm during setup). For Tripo: `openapi.tripo3d.ai` plus its download host |
| Input pictures | Any image service from section 6 of the sibling document. Without one, agents can use renders of our own grey-box rifle |
| Budget | About **$11** for ten attempts, from the search-excerpt prices (S, S3): 10 pictures at about $0.05, 10 textured models at about $0.60, 10 part splits at about $0.45. Authorize **$20** to allow for retries |
| What we would measure | Is the magazine a closed, separate part? Is there an opening behind it? Flatness of flat faces. Hours to a working reload. The same first-person picture next to our rifle, judged blind |
| Stop rule | If none of ten attempts gives a clean magazine and opening, use generation for the body or the background only |

Unknown: commercial rights for output bought through a reseller, and whether the listed prices still hold.

---

## 7. Hands and arms

The first version of the rifle reloads by itself, without hands. That is acceptable but looks odd at the moment the new magazine arrives. This section collects the facts for deciding whether to add hands.

**How games handle it (K).** Modern realistic shooters show full sleeves and gloves, animated by specialists. Many small and older games show only gloves or simple hands. Quake (1996) showed no hands at all. Players accept this when the style is consistent.

### 7.1 What we tried (T)

![Three rigged arms posed on our placeholder by the same script](../../tools/weapon-pipeline/previews/baseline_arms_fp.png)

*The rifle is the grey-box placeholder. Glove and sleeve colours are flat test colours.*

One script of about 70 lines computes the elbow from the hand position, turns the palm towards the rifle and curls the fingers. The same method worked on all three sources; each needed its own bone names and scale, plus small fixes (mirroring one arm, cutting one from a body). After two rounds the hands sit in the right places. **It is a rough pose, not a finished grip:** the left thumb points straight up and the fingers do not close around the rifle.

| Source | Facts | License | Verdict |
|---|---|---|---|
| **MPFB2** (MakeHuman for Blender), forearm and hand cut from a full human | 3,660 triangles per arm; three bones in every finger, weights included. We painted a "glove" by selecting the hand's faces, which left a jagged cuff | CC0 assets, and the makers claim no rights in the output (R) | **Best origin**: we generate it ourselves and can adjust the build. Needs a clean cut and a modelled cuff |
| **"fps arms (rigged only)"** by para, as reworked in [zee-gs-weapons](https://github.com/zees-games/zee-gs-weapons) | 4,076 triangles, one right arm to mirror, separate glove and sleeve surfaces, 22 bones, no animations | CC0 according to the rework's license note (R) and OpenGameArt (S) | **Fastest**: cleanest shape of the three in our view, needs textures |
| **[WRAD ARMS](https://github.com/wwwriks/wrad-arms)** | 1,196 triangles for both arms, one 512 px skin texture, finger bones. Controls for IK exist, but the IK setup itself is not in the GLB. No poses or animations | CC0 (license file read) | Deliberately retro, bare skin. Clashes with a detailed rifle |

A fourth find, the GDQuest first-person arms, is non-commercial (CC BY-NC-SA 4.0, R) and was not considered.

**Not tested:** any movement. Known risks are the wrist twisting like a candy wrapper, fingers passing through the magazine, and the left hand lagging behind the part it holds. Bare arms also need a hidden cut-off end; the camera must never see the elbow stump.

### 7.2 Options

Effort is our estimate in agent-hours, not a measurement.

| Option | Work | Effort | Risk |
|---|---|---|---|
| A. No hands | None. The reload must be staged so that the empty air is not noticed | 0 | None. Looks unfinished to some players |
| B. Rigid gauntlets from simple shapes, moved like rifle parts | Two or three fixed hand shapes swapped during the reload | 2-3 h | Low technically, medium visually: can look like mittens |
| C. Left forearm and glove only, skinned, posed by code | Clean cut, glove material, four poses (hold, grab, carry, pull handle), follow the magazine and handle positions already in the reload clip | 4-7 h | Medium: twisting wrists, fingers through parts. Can fall back to A |
| D. Both arms, all clips | As C, plus the right hand and `idle`, `fire`, `draw`, `inspect` | 8-12 h | Medium to high |

**Recommendation from the survey:** C, from MPFB2 because its license is verified and we control the body shape, with the "para" arm as the faster fallback. The right hand and grip are below the picture most of the time, so the left arm gives most of the effect. Deliver it as a separate file with its own `reload` clip of the same length, generated from the same timing values, so that the game works with or without it. Allow about two hours for the moving left hand; if it does not look right by then, ship A.

> TODO(round 2): the decision, and the result if hands were built.

---

## 8. What the owner would need to authorize

Nothing here blocks demo 03. Rows are in order of value for weapons. Host names marked * come from general knowledge.

| # | Decision | What it unlocks | What to authorize |
|---|---|---|---|
| 1 | **Is material that requires credit (CC BY) acceptable?** This is question 5 of the sibling document. For weapons it matters more: almost every detailed free model is CC BY | Detailed models with separate parts, and at least one set with finished reloads | Yes or no, plus a visible credits page in the demos |
| 2 | **May demos show recognizable real weapons?** Most free models copy real products. We assumed no | A far larger choice of models | Yes or no. We suggest staying with fictional designs, above all for anything published or sold |
| 3 | **Small AI 3D trial** (section 6.4) | A tested answer on whether generated weapons can compete, and whether part splitting works | A fal.ai key stored as an environment secret, `fal.run`, `queue.fal.run`, `fal.media`*; $20 |
| 4 | **Allow the free model sites** | Reading licenses at the source, which settles cases like Flat Guns; a wider choice | No credential for `opengameart.org`, `kenney.nl`, `quaternius.com`, `polyhaven.com`, `api.polyhaven.com`, `dl.polyhaven.org`. Sketchfab downloads need `sketchfab.com`, `api.sketchfab.com`* and an account token |
| 5 | **A budget for model usage per hero asset** | A clear stopping point for look-and-adjust rounds | A figure. One public project reports $55 to $359 per weapon at render quality (R) |
| Later | **A GPU for open part-generation models** | PartCrafter, OmniPart or HoloPart without fees per model | A cloud GPU with 12 GB or more, `huggingface.co` and its download hosts* |

---

## 9. Lessons and open questions

> TODO(round 2): the lessons from building our own rifle. From the survey so far:

- **Ask for separable parts first.** For anything mechanical this rules a model in or out faster than its looks do.
- **Judge every candidate through the game's own camera.** The first-person view hides most of a rifle and enlarges the rest. Side views were misleading in both directions.
- **Check for finished work before building.** The reload set with hands turned up only in a search for arms, not in the searches for guns.
- **Round trips through Blender are not neutral.** One animated file loaded correctly in Three.js but had damaged arms after Blender import and export.

Open questions:

- Would a player rate our rifle above the AR-7 and the generated rifle in the same view?
- Does current part splitting give usable magazines and openings?
- Does the left hand improve the reload enough to justify its cost?

> TODO(round 2): answer or update these questions.

---

## 10. Sources

**Read directly on GitHub (R), December 2026.** Models inspected or used for previews, with the version we used: [Starter-Kit-FPS](https://github.com/KenneyNL/Starter-Kit-FPS) (185fd232), [shooter-asset-library](https://github.com/Touhid-HZ/shooter-asset-library) (1009454e), [fps-asset-kit](https://github.com/petroulacl/fps-asset-kit) (a19b7458), [AAA-Weapon-Pack](https://github.com/jaineil32624/AAA-Weapon-Pack) (fa6a4e76; the file came from an identical copy in [complete-3d-combat-pack](https://github.com/00dust81-hub/complete-3d-combat-pack)), [sint-3d](https://github.com/inhabitants/sint-3d) (944fc8c2), [FPS-Arms-3D](https://github.com/Ayush-Mohanty/FPS-Arms-3D) (c80a452e), [fc-weapons](https://github.com/zees-games/fc-weapons) (18be4538), [parametric-gunsmith](https://github.com/archangel110124/parametric-gunsmith) (6ba52f39), [zee-gs-weapons](https://github.com/zees-games/zee-gs-weapons) (700ad26a), [wrad-arms](https://github.com/wwwriks/wrad-arms) (f3987244), [MPFB2](https://github.com/makehumancommunity/mpfb2) (30c159e4).

Read only: [Claude Opus 5.5 weapon models](https://github.com/Cryptopiy/Claude-Opus-5.5-Guns-3D-Models) (f8c5854c; the cost table is in its `REPORT.md`, in Russian), [GDQuest FPS arms](https://github.com/gdquest-demos/godot-4-FPS-arms), [PartCrafter](https://github.com/wgsxm/PartCrafter), [PartPacker](https://github.com/NVlabs/PartPacker), [OmniPart](https://github.com/HKU-MMLab/OmniPart), [HoloPart](https://github.com/VAST-AI-Research/HoloPart), [Hunyuan3D-Part](https://github.com/Tencent-Hunyuan/Hunyuan3D-Part).

**Search excerpts of the vendor's or author's own pages (S):** [Flat Guns West on OpenGameArt](https://opengameart.org/content/cc0-flat-guns-west) and [on itch.io](https://pichuliru.itch.io/cc0-flat-guns-west), [fps arms (rigged only)](https://opengameart.org/content/fps-arms-rigged-only), [Tripo credits](https://www.tripo3d.ai/help/credit/how-do-credits-work), [Tripo on splitting models](https://www.tripo3d.ai/blog/auto-split-model-into-parts), [Tripo text-to-model](https://developers.tripo3d.com/en/docs/generation-text-to-model/standard), [Meshy Auto Split](https://docs.meshy.ai/en/api/auto-split), [Meshy API pricing](https://docs.meshy.ai/en/api/pricing), [Meshy plans](https://meshy.ai/pricing), [Hunyuan 3D on fal.ai](https://fal.ai/hunyuan-3d), [Tencent 3D pricing](https://www.tencentcloud.com/document/product/1284/75281), [Hunyuan3D-Part model page](https://huggingface.co/tencent/Hunyuan3D-Part).

**Search excerpts of third-party pages (S3):** [Runware price list for Tripo](https://runware.ai/collections/family-tripo), [Rodin Bang on Scenario](https://help.scenario.com/articles/7603337491-rodin-hyper3d-bang-the-essentials), [Rodin Bang on Layer](https://www.layer.ai/docs/models/hyper3d-bang.md), [3Dnatives on Rodin Gen-2.5](https://www.3dnatives.com/en/hyper3d-rodin-gen-2-5-ai-3d-print-preparation-10092026/).

**Credits for the preview pictures.** "AR-7 Vanguard" by Jaineil Rana / Jaking Company, CC BY 4.0. 3D models by Sint.fyi, CC BY 4.0, https://github.com/inhabitants/sint-3d. "FPS AK-74m animations" by [Cransh](https://sketchfab.com/ccransh), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [original page](https://sketchfab.com/3d-models/fps-ak-74m-animations-94be8385c402474cacd39bc096c6ca14). "Flat Guns West" by Pichuliru. Kenney, Quaternius, para and wriks: CC0. All were rescaled and re-rendered, and the cut in the Sint 3D picture is ours.

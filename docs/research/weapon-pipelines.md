# How an AI agent team can make a first-person weapon

Status: demo 03, December 2026. The survey and the assessment of our own rifle are finished. Numbers and pictures of the rifle show the version of 29 December; lines marked `PENDING(manager)` wait for the last build.

Demo 03 needs a detailed rifle that fills the corner of the screen for the whole game, with a believable reload. This document answers two questions: how can agents make that without an artist, and what else could we have done, at what cost? Its companion, [How an AI agent team can obtain 3D game assets](3d-asset-pipelines.md), covers the general picture and the AI services.

**How to read the evidence.** Every claim that matters carries one of these labels.

| Label | Meaning |
|---|---|
| **T** | Tested in this repository's Linux container, by an agent, for demo 03 |
| **R** | Not tested. The project's own license, README or report was read on GitHub |
| **S** | Not tested. From web search excerpts of the vendor's or author's own pages; the pages themselves could not be opened from here |
| **S3** | Not tested. From web search excerpts of third-party pages; treat as approximate |
| **K** | Not tested. General knowledge or our own judgement, not checked for this document |

Prices are from December 2026 and change monthly. Re-check any of them before paying.

**Terms used below**

- *View model*: the weapon (and hands) drawn in front of a first-person camera.
- *Hard-surface*: manufactured shapes with flat faces and crisp edges, such as machines.
- *Receiver*: the central body of a rifle. *Magazine well*: the opening the magazine slides into. *Bolt*: the sliding part inside that loads each round. *Charging handle*: the knob that pulls the bolt back.
- *Bevel*: a narrow rounded strip along an edge. It catches the light; without it a model looks like cut paper.
- *Normals*: the direction each point of a surface is taken to face. Wrong normals make a flat plate look dented.
- *PBR textures*: the set of images that describe a surface: base colour, normal (small bumps), roughness and metalness. A *texture atlas* is one image holding the surfaces of all parts.
- *Baking*: calculating detail once, slowly, and storing it in an image, for example rounded edges or the soft darkening in gaps (*ambient occlusion*).
- *Node animation*: moving whole rigid parts, such as a magazine sliding out. *Skeletal animation*: bending one continuous skin with bones, as in a hand. A *rig* is that set of bones.
- *Clip*: one named animation stored in the model file, such as `reload`. An *event* is a named moment in it, such as `mag_in`, which the game uses for sounds and the ammunition count.
- *glTF/GLB*: the open 3D file format all our demos use.
- *CC0*: public-domain-like, no conditions. *CC BY*: free, also commercially, but the author must be credited.

---

## 1. Summary and recommendation

![The rifle in demo 03: resting pose, and the reload as the new magazine arrives](../../tools/weapon-pipeline/previews/doc_in_game.jpg)

*Still pictures from a build of demo 03 (29 December), drawn in software on a machine without a GPU. The game adds the red dot when the player aims.*

- **Yes, agents can make a detailed, original, animated rifle with code alone (T).** No artist, graphical tool, GPU, paid service or third-party material was used. The first complete version took about three agent-hours, much of it waiting on an overloaded machine.
- **It looks like a coherent, slightly stylised game rifle, not like the work of a good weapon artist.** In our judgement it beats the five free or AI-made models we rendered in the same view (section 5). Its main shortfalls are plain plates, uniform wear and soft small text (section 3.4).
- **The reload works as a mechanism (T).** The old magazine drops, a new one is pushed home, the handle is pulled and the bolt snaps shut. The weak moment is the arrival of the new magazine, which nobody is seen carrying.
- **Mechanical animation suits agents well.** It is mostly physics: springs, impacts and gravity, written as formulas.
- **Looking mattered more than measuring.** Nearly every visible fault passed the numeric checks and was found by an agent looking at a picture, above all a picture from the player's camera.
- **Free weapon models are better than expected, but the best come with strings (T).** One free set, with gloved arms and three reloads, is a more complete package than ours, but it copies a real rifle and requires credit. We found nothing that is at once detailed, original, animated and free of conditions.
- **The AI-generated rifles we inspected were one fused lump (T, two files).** Their magazines cannot come out without rebuilding the parts around them.
- **Hands were tried and not built.** The trial arms were far below the rifle's level (section 7).
- **Not verified:** a real graphics card, a Mac, and how the clips feel in motion. Agents judged still frames; nobody has watched the clips in real time in the running game.

**Recommended next steps**

1. **Play the demo on the target Mac** and watch the reload at full speed. This is the largest open check and costs minutes.
2. **Keep this method for hero weapons and machines** that are seen up close, have moving parts and must be original.
3. **If the reload looks odd without hands,** authorize the left hand as a separate step: 4 to 7 agent-hours, medium risk (section 7.3).
4. **If later demos need many weapons,** run the small AI trial first (about $20, section 6.4).

**Questions for the owner** (details in section 8): Is material that requires credit (CC BY) acceptable? Fictional weapons only, or may real ones appear? Is a $20 AI trial approved? Hands: yes or no?

**What it cost.** Wall-clock time per agent, taken from their reports. The machine was heavily overloaded by other teams (load 20 to 50 on 4 processor cores), so these are not benchmarks. Token cost was not recorded.

| Work package | Agent time | Look-and-adjust rounds |
|---|---|---|
| Decisions, feasibility probes, shared contract, grey-box rifle | About 20 min | Not counted |
| Detailed model, first complete version | About 2 h 10 min, much of it waiting for bakes and renders | 6 |
| Clips, one-command build, automatic checks | About 25 min | 7 |
| Survey of alternatives, including the hands trial | About 30 min | 1 to 2 per experiment |
| Final version of this document and its figures | About 10 min | 1 |

> PENDING(manager): add the second-round rows (model polish, clip polish, extras) from reports 04, 05 and 06.

---

## 2. What a first-person rifle needs

**What the camera sees.** The rifle sits 20 to 40 cm from the camera in the lower right. In the resting pose the player sees the top, the rear and the left side of the receiver, the sight and the front half. The magazine and grip are below the picture and the stock is behind the camera. During the reload the rifle turns, and its left side fills about a third of the screen. Detail belongs on the top and the left first; only the `inspect` clip shows the right side large.

**What must move.** A reload only reads as a reload if separate parts move:

| Part (exact name in the file) | Motion |
|---|---|
| `body` | The whole weapon: recoil, tilt during the reload, slight sway |
| `magazine` | Slides out and falls away; a new one arrives and clicks in |
| `charging_handle` and `bolt` | Pulled back and released to load the first round. The handle is on the left, where the camera sees it |
| `trigger`, `selector` | Small movements |

So a model is only useful if these parts are separate, or can be separated **with a finished surface behind them**.

**The contract with the game.** The game and weapon teams could work at the same time because names, axes and clips were fixed first, and a grey-box rifle with the final structure came before the detailed work.

| Item | Value | Where it is defined |
|---|---|---|
| Dimensions, pivots, travel distances, names | One Python file that both the model and the animation code import | [`rifle_spec.py`](../../tools/weapon-pipeline/rifle_spec.py) |
| Clip lengths, event times, position in view | One JSON file that the game reads at start | [`rifle.meta.json`](../../demos/03-forest-fps/public/assets/weapons/rifle.meta.json) |
| The same, for people | Conventions, part tree, clips | [`MANIFEST.md`](../../demos/03-forest-fps/public/assets/weapons/MANIFEST.md) |
| Budget | At most 5 MB, about 15,000 to 40,000 triangles, no mesh compression | Our decision |

**Design rule.** The rifle ("FR-27 Kestrel") is an original fictional design. It uses generic features of modern rifles, but no real product's exact look, name or markings. Most free models below break that rule: their licenses cover the 3D file, not the trademarks or design of the real product (K, not legal advice).

---

## 3. Our pipeline: a scripted Blender model with baked textures

Everything in this section was run here (T) unless marked otherwise. Blender runs as a Python module, without a window or a GPU. Commands are in the [pipeline README](../../tools/weapon-pipeline/README.md).

### 3.1 How it was built

![Four stages: grey box, geometry only, painted texture sheet, textured model](../../tools/weapon-pipeline/previews/doc_stages.jpg)

*The route in pictures, all from the player's camera except the texture sheet. Version of 29 December.*

1. **Grey box.** Plain boxes with the final part names and pivots.
2. **Shapes from outlines.** Each part starts as a 2D outline written as coordinates and is given thickness. Slots and openings are cut by subtracting one solid from another exactly. There are about 100 parts.
3. **Edges.** Every part gets narrow bevels and corrected normals, so that edges catch the light and flat faces stay flat.
4. **One mesh, one texture sheet.** The parts are joined, faces buried inside other parts are deleted, and the surface is unfolded onto one atlas. Parts near the eye get more pixels.
5. **Bake facts, not looks.** Blender calculates only facts about the geometry: rounded edges, dark gaps, exposed edges, 3D position, which part and which material.
6. **Paint with code.** A NumPy script turns those facts into colour, roughness, metalness and fine bumps, and adds wear, dust and engraved lettering. Changing the look takes about a minute instead of a new bake.
7. **Split and export.** The mesh is divided into the named moving parts again and written as one GLB file.

### 3.2 Final numbers

<!-- FINAL-NUMBERS-MODEL -->

| Item | Value (version of 29 December) |
|---|---|
| Triangles | 36,722: body 27,312; magazine 5,413; charging handle 1,490; bolt 1,421; selector 696; trigger 364; lens 26 |
| File size with all clips | 4,173,144 bytes (about 4.2 MB) |
| Textures | One 2048x2048 atlas: colour, normal and a combined occlusion/roughness/metalness image, stored as JPEG |
| Materials | 2: the atlas and the lens |
| Texture sharpness | About 1.4 pixels per millimetre (median), about 3 near the eye. 46% of the atlas is used |
| Full build from nothing | 5 to 12 minutes, two threads, load about 25 in the slow case |
| Rebuild after a paint change | About 76 s |
| Khronos file validator | 0 errors, 6 warnings (missing tangents, left out on purpose), 3 notices |
| Repeatability | Byte-identical in three separate builds on this machine |

<!-- /FINAL-NUMBERS-MODEL -->

> PENDING(manager): update this table after the final build, and add the before/after picture of the model polish if report 04 delivers one.

### 3.3 What went wrong, and how it was noticed

| Fault | How it was found | Fix |
|---|---|---|
| The muzzle was hidden behind the front of the rifle | First render from the player's camera | Shorter handguard, longer barrel, rifle moved in the view |
| Polymer too orange, grip pattern rotated, small text unreadable | First textured render | Reworked in the paint script |
| Hard triangle-shaped light patches on flat metal | Looking at it in Three.js, the game's engine | Deleting hidden faces had silently bent the normals of their neighbours. They are now saved and restored |
| Numbers on the magazine upside down | Looking | Turned |
| Blotchy "wear" where nothing would rub | Looking, twice | Wear limited to truly exposed edges |
| Then no visible wear at all | Looking | Threshold lowered |
| Orange, red and copper details had turned brown | Comparing previews with the original render | The model was right. The tool that shrank the preview pictures had recoloured them |

No numeric check caught any of these. The checks cover other things: closed solids, exact pivots, and moving parts that cut into each other along their travel. That last test was itself tested: a magazine shifted sideways by 2 mm was reported.

**A failure that reports success.** Joining parts that have no material makes Blender's bake print one line of information, return "finished" and leave the image untouched. The build now stops if a baked image is one constant colour.

### 3.4 How good is it?

![The resting view in a bright and in a dim test scene](../../tools/weapon-pipeline/previews/doc_first_person.jpg)

*What the player sees most of the time. The dim scene is a deliberately hard test, darker than the forest in demo 03.*

**What works.** The rifle is recognizable at once and the parts belong together. Edges are clean, and rails, screws and slots hold up at this distance.

**Where it falls short of a good hand-made asset,** most visible first:

1. **Dark sight and rail.** In the resting view the sight, its base and the rail are one dark group. In dim light they lose nearly all detail. In the game's forest, reflections of the sky keep the edges readable, but the group stays dark.
2. **Large plain plates.** Both sides of the receiver are flat with shallow panels. The reload shows the left side large, so the player does notice.
3. **Uniform wear.** There are no scratches or chips that tell a story. The metal can pass for painted plastic.
4. **Soft small text.** The large "FR-27" is crisp; the small engravings blur.
5. **A plain lens.** It is a grey film, without a coating colour or reflection.

This is one agent's reading of the pictures, in line with the manager's review (K). No artist or player has judged the model.

> PENDING(manager): the second round works on points 1 to 5. Say which of them it resolved.

---

## 4. Our pipeline: animation written as code

Everything in this section was run here (T) unless marked otherwise.

![Eight moments of the reload with times and event names](../../tools/weapon-pipeline/previews/doc_reload_strip.jpg)

*The reload in the player's view (cropped). Orange labels are events the game reacts to. Clip version of 29 December. The [full sheet](../../tools/weapon-pipeline/previews/anim_reload_sheet.png) and a [video](../../tools/weapon-pipeline/previews/anim_reload.mp4) are in the previews folder.*

### 4.1 How it works

- **No skeleton.** A rifle is made of rigid parts, so each part is moved directly.
- **A clip is a function of time.** For any moment it returns where every part is. The build samples it 60 times per second and stores the result under the clip's name.
- **One source for motion and events.** The movement that seats the magazine and the `mag_in` event use the same number, so they cannot drift apart.

**What makes the motion look mechanical instead of drawn:**

- *The weapon hangs on a spring.* The code sets a few target poses, and a simulated spring pulls the rifle towards them. It lags, overshoots a little and settles, as if held by arms.
- *Impacts are blows.* When the magazine is seated or the bolt closes, the rifle's speed changes at that instant and the spring answers with a short wobble.
- *Parts hit stops.* The bolt accelerates into its end position and stops dead, instead of easing gently into place.
- *The old magazine really falls.* It slides along its guide until it is clear, then drops under normal gravity with the speed it already had.

### 4.2 Final numbers

<!-- FINAL-NUMBERS-CLIPS -->

| Clip | Length | Events (seconds) | What happens |
|---|---|---|---|
| `idle` (loops) | 4.0 s | None | Breathing, under 1 mm |
| `fire` | 0.25 s | `shot` 0, `eject` 0.033 | Bolt, handle and trigger finish by 0.1 s, so automatic fire can restart it every 0.1 s. Kick about 10 mm; the game adds its own recoil |
| `reload` | 2.4 s | `mag_out` 0.4, `mag_in` 1.417, `charge` 1.85, `ready` 2.2 | Magazine out, new one in, handle pulled and released. No magazine is on screen for 0.35 s |
| `draw` | 0.6 s | `ready` 0.45 | Rises from below the picture |
| `inspect` | 3.6 s | `handle_back` 0.783, `charge` 1.183, `selector` 1.417, `selector_back` 1.717 | Left side, half-pull of the handle, selector, right side |

<!-- /FINAL-NUMBERS-CLIPS -->

> PENDING(manager): update this table after the final build. Report 05 is to add finer reload events and a firmer magazine change; add its before/after picture and re-render the strip above.

### 4.3 What the first version got wrong

**The first reload was correct and useless.** From the side every movement was right, and nearly all numeric checks passed. In first person the rifle had turned the wrong way: the player saw its top, and the whole magazine change was hidden behind it. Turning it to the left, up and slightly forward fixed that.

Later rounds, all judged in the player's view:

- The rifle stood completely still for more than half a second in the middle, and hardly moved in the first frames after the key press. It now tilts to show the empty opening, and starts at once.
- Pulling the handle moved the weapon by about one pixel. The pull now drags it visibly, and the two main impacts shift it by 12 to 14 pixels.
- The shot kicked too hard for automatic fire and was cut to less than half.
- `mag_in` lay between two frames, so the magazine was not quite seated when the event came. All contacts now fall on whole frames.

### 4.4 Judging motion without watching video

An agent sees still pictures. Two tools helped. **First-person contact sheets** show a frame every tenth of a second with the events marked. **A table of screen positions** lists where the rifle appears in every frame, in pixels; it exposed the standstill and the one-pixel movement, which the sheets had hidden. Whether the timing *feels* right still needs a person.

### 4.5 Automatic checks

One command builds the model and clips, checks them and copies the result into the game only if everything passes.

| Check | What it covers |
|---|---|
| Clip checks | The magazine stays on its axis inside the well; bolt, handle and trigger stay within their travel; events are in order and on whole frames; clips end at rest; the magazine swap happens off screen for common window shapes |
| File checks | Names, sizes, limits, the Khronos validator, and a re-import into Blender |
| Playback check | The file is loaded and played in Three.js in a headless browser, and parts are where they should be at the event times |
| Rebuild check | A second build must match the shipped files byte for byte |

**The clip checks were tested by breaking things.** Seven faults were put in on purpose: magazine pushed sideways, events swapped, an event between two frames, bolt travelling too far, trigger moving the wrong way, a loop that does not close, and a magazine that stays in view. All seven were reported.

### 4.6 How good is it?

**Reads well:** the magazine's release and fall, the push that seats the new one, the handle and the bolt. Each movement has a visible effect on the whole weapon.

**The weak moment** is the arrival of the new magazine. It flies in, slows down and lines itself up, which looks like magic rather than handling. The handle moving by itself is less noticeable because it is quick.

**Smaller weaknesses:** the camera never looks straight into the empty well, and `fire` looks thin without the game's recoil and muzzle flash.

> PENDING(manager): brief 06 adds extras (spent casing, spare magazine, muzzle flash). Add one picture and one line here once they ship.

---

## 5. Alternatives: free model libraries

**How this was tested.** We searched GitHub, the only model source reachable from here, downloaded single files from the most relevant projects, scaled them into our axes and rendered them with **our** first-person camera. No downloaded file is in this repository; only preview pictures are. Kenney, Quaternius, Poly Haven, Sketchfab, itch.io, OpenGameArt, Poly Pizza and Fab are blocked from here (T), so a wider search needs their hosts.

![Our rifle and five candidates in the same first-person view](../../tools/weapon-pipeline/previews/doc_compare_fp.jpg)

*Same camera, position, light and crop for all six. Ours is the version of 29 December. Size and placement of the others are our choice, and only ours was designed for this camera, which favours it. Credits are in section 10.*

**Our reading (K: one agent's eye, not a blind test).** Ours has the cleanest edges and the most distinct parts. The AR-7 has livelier wear. The generated rifle has the richest surface, but looks melted up close. The three low-poly models are too plain for this distance.

### 5.1 Candidates

| Candidate | Triangles, textures | Separate moving parts | Animations | Hands | License | Evidence |
|---|---|---|---|---|---|---|
| **Kenney blaster-repeater** ([Starter Kit FPS](https://github.com/KenneyNL/Starter-Kit-FPS)) | 700; one shared colour image | One small extra part, no trigger. Some other blasters in Kenney's kit have a separate `magazine` | None | No | CC0, stated in the README | **T** |
| **Quaternius AssaultRifle2_2** ([mirror](https://github.com/Touhid-HZ/shooter-asset-library)) | 1,792; plain colours | None: split by colour, not by part. The magazine would have to be selected by hand | None | No | CC0 according to the mirror | **T** |
| **Flat Guns West, assault rifle** by Pichuliru ([mirror](https://github.com/petroulacl/fps-asset-kit)) | 4,353; plain colours | **Yes, 13 parts on bones**: magazine with a visible cartridge, trigger, selector, charging handle, bolt, dust cover, sights, stock | None | No | **Unclear**: CC0 on OpenGameArt, CC BY 4.0 on itch.io (S) | **T** |
| **AR-7 "Vanguard"** ([AAA Weapon Pack](https://github.com/jaineil32624/AAA-Weapon-Pack)) | 25,240 plus collision shapes; 4096 px PBR | Magazine and glass only. Bolt, trigger and handle are part of the body | None | No | CC BY 4.0 for models, MIT for code | **T** |
| **"FPS AK-74m animations"** by Cransh ([mirror](https://github.com/Ayush-Mohanty/FPS-Arms-3D)) | 40,023; 4096 px PBR | Yes: rifle, two magazines, trigger, safety | **Eight: idle, draw, walk, run, shot and three reloads** (2.6 to 3.5 s) | **Yes, gloved arms** | CC BY 4.0 in the file. The mirror wrongly says MIT | **T** |
| **fc-weapons**, 27 weapons ([repository](https://github.com/zees-games/fc-weapons)) | The rifle inspected: 40,192; 1024 px PBR | In that rifle: body, bolt, furniture, magazine, stock | None in that file | No | Mixed: mostly CC BY 4.0, some CC0 (`CREDITS.md`), although the README speaks of "CC0 packs" | **T** for that rifle, R for the rest |

**Flat Guns West.** The best technical fit among the simple models, and the quickest fallback. A script pulled its magazine out cleanly, with a cartridge on top ([picture](../../tools/weapon-pipeline/previews/baseline_flatguns_side.png)). Our animation code could drive it after renaming parts. Up close it is flat black shapes, and it resembles a real rifle family. Do not ship it before the author confirms one license.

**AR-7 "Vanguard".** The closest relative of our pipeline: one of twelve weapons built by a Python toolkit in Blender and baked to PBR textures (R). It holds up well from our camera ([first person](../../tools/weapon-pipeline/previews/baseline_ar7_fp.png), [magazine out](../../tools/weapon-pipeline/previews/baseline_ar7_side.png)). A reload would need the charging handle, bolt and trigger rebuilt as separate parts.

**"FPS AK-74m animations".** It already contains what demo 03 set out to make, including hands:

![Six moments of the free animated reload](../../tools/weapon-pipeline/previews/baseline_animated_reload_fp.png)

*Shown at the author's camera position with a 65 degree field of view, textures reduced to 1024 px. "FPS AK-74m animations" by Cransh, CC BY 4.0.*

Its hands make the magazine change more convincing than ours, and it is an excellent reference for timing. We would still not ship it: it copies a real rifle, needs credit, and tells us nothing about making our own. Another of the author's models credits other people for its hands, so the origin of the parts would need checking first. Its textures total about 94 MB before reduction (T).

### 5.2 Other projects that write weapons as code

| Project | What it shows | Evidence |
|---|---|---|
| [parametric-gunsmith](https://github.com/archangel110124/parametric-gunsmith) | Parallel AI agents built a carbine, one Python program per part, against a shared file of dimensions. 169,259 triangles, 21 parts (counted by us). Its main lesson matches ours: write the dimension contract first. No license file, so read it but do not copy from it | R, T for the counts |
| [Six weapons by Claude Opus 5.5](https://github.com/Cryptopiy/Claude-Opus-5.5-Guns-3D-Models) | Six render-quality weapons with 100,000 to 850,000 faces. Self-reported: 44.6 active hours and **$55 to $359 of model usage per weapon**. Not game-ready: too heavy, and delivered as Blender files | R |
| [zee-gs-weapons](https://github.com/zees-games/zee-gs-weapons) | Scripts combine CC0 parts into new guns. Its [notes on the view model](https://github.com/zees-games/zee-gs-weapons/blob/main/docs/view-model.md) tell the same story as our section 4.3: a tester missed the reload until the gun was lifted and rolled | R |

### 5.3 Conclusion

- **For a stylized game,** take a CC0 blaster. It costs minutes, but looks like a toy from our camera.
- **For a quick realistic prototype with credits,** free CC BY models exist, one even with finished reloads.
- **For a detailed, original, animated rifle without conditions,** we found nothing. Our own rifle fills that gap for this demo. The free sets still do better on hands, and in the AR-7's case on wear.
- **Do not trust the license label of a repository.** It was wrong or contradictory for three of the sources in the table. The author's page decides.

---

## 6. Alternatives: AI 3D generation

The [sibling document](3d-asset-pipelines.md#41-text-to-3d-and-image-to-3d) lists services, prices and failure modes. No service could be called from here: the APIs are blocked (T) and there are no keys. We could, however, examine a finished example.

### 6.1 A real sample: rifles made with Tripo

The [Sint 3D](https://github.com/inhabitants/sint-3d) collection (CC BY 4.0) states that its weapons started as text or drawings, were turned into 3D by Tripo, and were then reduced to about 50,000 triangles by a script (R). We inspected two of its rifles (T).

![A generated rifle, and what happens when the magazine is cut out](../../tools/weapon-pipeline/previews/baseline_tripo_side.png)

*"Compact Rifle", 3D model by Sint.fyi, CC BY 4.0. Left: as delivered. Right: after our cut.*

| Question | Finding (T, two files) |
|---|---|
| Are the parts separate? | **No.** Each file is one object. In one rifle all 24,932 points form a single connected surface; in the other, all but 183 do |
| Can the magazine be cut out by script? | Not cleanly. Our quick attempt left torn edges and no opening for the magazine, because nothing was ever modelled inside. Even a careful cut would need a new magazine top and a new opening |
| How does it look from our camera? | Rich at first glance, with rails, screws and worn metal. Closer up, flat faces ripple, edges look melted, and small parts have no clear function ([picture](../../tools/weapon-pipeline/previews/baseline_tripo_fp.png)) |
| Textures | 2048 px colour, normal and roughness/metalness images. Highlights and shading are painted into the colour image, so they do not follow the game's light |

This is a small sample, already reduced by a third party. Newer versions may do better.

### 6.2 Is the "fused parts" problem being solved?

Partly. Part splitting is now a normal product feature, but we found no independent test on weapons, and nothing that promises correct **inner** surfaces such as a magazine well.

| Offering | What it does | Indicative cost | Evidence |
|---|---|---|---|
| **Tripo** segmentation and part completion | Splits a finished model, then fills in the hidden sides of a part | 40 credits to split, 50 to complete; another page says 5 per part | S |
| **Tripo** `generate_parts` option | Generates the model in parts from the start, but **without textures** | About $0.30 per model through a reseller | S, price S3 |
| **Meshy** Auto Split | Splits a model, optionally into 2 to 10 parts named in a prompt. Offered under 3D printing | 10 credits. The API needs a Pro plan, about $20 a month with 1,000 credits | S |
| **Hyper3D Rodin** "Bang" | Divides a model into closed components | Not found | S3 |
| **Hunyuan3D** part generation, through fal.ai or Tencent | Splits and completes parts | About $0.45 per call; another fal.ai page lists $0.04, not resolved | S |
| **Hunyuan3D-Part** (open weights: P3-SAM and X-Part) | Same idea on your own GPU; the public version is a reduced one (S) | Free, own GPU. License excludes the EU, UK and South Korea | R |
| **PartCrafter; OmniPart; HoloPart** | One image to several parts; parts guided by a mask; completing hidden sides | Free, own GPU (PartCrafter: 8 GB or more). MIT code | R |
| **PartPacker** (NVIDIA) | One image to parts | About 10 GB of GPU memory. **Non-commercial only** | R |

Our judgement (K): probably good enough to separate a visible magazine from a body, not proven for parts that must fit and slide.

### 6.3 A realistic hybrid workflow

1. An image model draws the rifle from the side, from a written design brief.
2. An image-to-3D service turns the drawing into a model.
3. An agent scales it and rebuilds the moving parts and the openings behind them as scripted Blender parts. The generated model serves as the body, or only as a visual guide.
4. Our animation code moves the parts unchanged, because the names are the same. The usual checks follow.

| Expected to win (K) | Expected to lose (K) |
|---|---|
| First impression, varied small detail, wear | Flat faces and crisp edges at 20 to 40 cm |
| Curved or organic shapes: stock, grip, fantasy weapons | Parts that must fit and slide |
| Many weapons quickly, seen from a distance | Small changes later: a script changes one number, a generated model starts again |

For one hero rifle, our result supports the scripted route (T). For a rack of background weapons we expect generation to win (K), a guess until the trial below.

### 6.4 What a small trial would need

| Item | Request |
|---|---|
| Account and key | One **fal.ai** key. It covers several 3D models plus part splitting. Alternative: a Tripo key |
| Network hosts | `fal.run`, `queue.fal.run` and the download hosts under `fal.media` (host names K; confirm during setup). For Tripo: `openapi.tripo3d.ai` plus its download host |
| Input pictures | Any image service from section 6 of the sibling document. Without one, renders of our own grey-box rifle |
| Budget | About **$11** for ten attempts, from the search-excerpt prices (S, S3): 10 pictures at about $0.05, 10 textured models at about $0.60, 10 part splits at about $0.45. Authorize **$20** to allow for retries |
| What we would measure | Whether the magazine is a closed, separate part with an opening behind it; flatness of flat faces; hours to a working reload; the same first-person picture next to our rifle, judged blind |
| Stop rule | If none of ten attempts gives a clean magazine and opening, use generation for the body or the background only |

Unknown: commercial rights for output bought through a reseller, and whether the listed prices still hold.

---

## 7. Hands and arms

**Decision: no hands in this delivery.** The rifle reloads by itself. Modern realistic shooters show gloves and sleeves animated by specialists; older games got by with simple hands or none (K).

### 7.1 What we tried (T)

![Three rigged arms posed on our placeholder by the same script](../../tools/weapon-pipeline/previews/baseline_arms_fp.png)

*The rifle is the grey box, in its first position in the view. Glove and sleeve colours are flat test colours.*

One script of about 70 lines computes the elbow from the hand position, turns the palm towards the rifle and curls the fingers. It worked on all three sources, with small fixes for each. **It is a rough pose, not a finished grip:** the left thumb points straight up and the fingers do not close around the rifle.

| Source | Facts | License | Verdict |
|---|---|---|---|
| **MPFB2** (MakeHuman for Blender), forearm and hand cut from a full human | 3,660 triangles per arm; three bones in every finger. Our quick "glove" has a jagged cuff | CC0 assets, and the makers claim no rights in the output (R) | **Best origin**: we generate it ourselves and can adjust the build. Needs a clean cut and a modelled cuff |
| **"fps arms (rigged only)"** by para, as reworked in [zee-gs-weapons](https://github.com/zees-games/zee-gs-weapons) | 4,076 triangles, one right arm to mirror, separate glove and sleeve surfaces, 22 bones, no animations | CC0 according to the rework's license note (R) and OpenGameArt (S) | **Fastest**: cleanest shape of the three in our view, needs textures |
| **[WRAD ARMS](https://github.com/wwwriks/wrad-arms)** | 1,196 triangles for both arms, one 512 px skin texture, finger bones, no animations | CC0 (license file read) | Deliberately retro, bare skin. Clashes with a detailed rifle |

A fourth find, the GDQuest arms, is non-commercial (CC BY-NC-SA 4.0, R) and was not considered.

**Not tested:** any movement. Expected risks (K) are twisted wrists, fingers passing through the magazine, and a hand that lags behind the part it holds.

### 7.2 Options

Effort is our estimate in agent-hours, not a measurement.

| Option | Work | Effort | Risk |
|---|---|---|---|
| A. No hands | None. The reload must be staged so that the empty air is not noticed | 0 | None. Looks unfinished to some players |
| B. Rigid gauntlets from simple shapes, moved like rifle parts | Two or three fixed hand shapes swapped during the reload | 2-3 h | Low technically, medium visually: can look like mittens |
| C. Left forearm and glove only, skinned, posed by code | Clean cut, glove material, four poses (hold, grab, carry, pull handle), follow the magazine and handle positions already in the reload clip | 4-7 h | Medium: twisting wrists, fingers through parts. Can fall back to A |
| D. Both arms, all clips | As C, plus the right hand and `idle`, `fire`, `draw`, `inspect` | 8-12 h | Medium to high |

### 7.3 The decision, and the next step if the owner wants hands

The weapon team's manager chose option A, for three reasons:

- **Quality.** The trial arms are far below the rifle's level, and weak hands would lower the whole impression.
- **Cost and risk.** A proper left hand is estimated at 4 to 7 agent-hours, more than the first version of the whole rifle took.
- **The reload reads acceptably without them.** Its weak moment, the arrival of the new magazine, is being improved through motion instead.

If the owner wants hands, the next step is option C:

1. Generate the left forearm and glove with MPFB2, because its license is verified and we control the shape. The "para" arm is the faster fallback.
2. Deliver it as a separate, optional file with the same clip names and lengths, driven by the same timing values. The game then works with or without it.
3. Stop after about two hours on the moving hand if it does not look right.

---

## 8. What the owner would need to authorize

Nothing here blocks demo 03. Rows are in order of value for weapons. Hands (section 7.3) need no authorization beyond a yes and the agent time. Host names marked * come from general knowledge.

| # | Decision | What it unlocks | What to authorize |
|---|---|---|---|
| 1 | **Is material that requires credit (CC BY) acceptable?** Almost every detailed free weapon model is CC BY | Detailed models with separate parts, and at least one set with finished reloads | Yes or no, plus a visible credits page in the demos |
| 2 | **May demos show recognizable real weapons?** Most free models copy real products. We assumed no | A far larger choice of models | Yes or no. We suggest staying with fictional designs, above all for anything published or sold |
| 3 | **Small AI 3D trial** (section 6.4) | A tested answer on generated weapons and part splitting | A fal.ai key stored as an environment secret, `fal.run`, `queue.fal.run`, `fal.media`*; $20 |
| 4 | **Allow the free model sites** | Reading licenses at the source, which settles cases like Flat Guns; a wider choice | No credential for `opengameart.org`, `kenney.nl`, `quaternius.com`, `polyhaven.com`, `api.polyhaven.com`, `dl.polyhaven.org`. Sketchfab downloads need `sketchfab.com`, `api.sketchfab.com`* and an account token |
| 5 | **A budget for model usage per hero asset** | A clear stopping point for look-and-adjust rounds | A figure. One public project reports $55 to $359 per weapon at render quality (R) |
| Later | **A GPU for open part-generation models** | PartCrafter, OmniPart or HoloPart without fees per model | A cloud GPU with 12 GB or more, `huggingface.co` and its download hosts* |

---

## 9. Lessons and open questions

Most transferable first.

**Organizing the work**

1. **Write the contract as code and ship a grey box first.** One file with names, pivots and distances, plus a crude model that obeys it, let model, animation and game proceed in parallel. When the detailed model arrived, the clips ran on it unchanged.
2. **Give the game a data file, not numbers to copy.** Lengths, event times and the position in view changed during the work. A game build made before the detailed rifle existed loaded it without a code change.
3. **Judge everything through the player's camera, in the game's engine.** It hides most of a rifle and enlarges the rest. The first big improvement was changing proportions, not adding detail.
4. **Use numbers for mechanics, eyes for looks.** Checks proved clearances, travel and timing, but passed bent lighting, upside-down numbers and false wear.
5. **Test the checks** by breaking something on purpose.
6. **Suspect the preview, too.** Shrinking pictures to a small colour palette turned orange into brown: a fault the model did not have.

**Modelling and textures**

7. **Outlines, exact cuts, bevels and corrected normals carry a hard-surface model a long way.** Code falls short on variety of shape and on wear that tells a story.
8. **Bake facts once and paint in code.** Looks need many tries; a try should cost about a minute, not a new bake.
9. **Fully metallic surfaces turn black without rich surroundings to reflect.** Treating the finish as coated metal, about one third metallic, kept it readable.
10. **Blender can fail silently.** Empty bakes, bent normals and data missing from the export all came with a success message. Check the output, not the exit code.

**Animation**

11. **Simulate instead of placing poses.** A spring plus a push at each impact gives lag, overshoot and settling for free.
12. **Print positions in pixels.** For an agent that cannot watch video, a table of screen positions per frame was the most useful tool.
13. **Put contacts on whole frames and compare times with a small tolerance.** A rounded 1.4167 is later than the exact frame, so a strict comparison fires one frame late.
14. **Let the game's clock drive the clip.** Then sound, ammunition count and picture stay together at any frame rate.
15. **Know the file format's quirks.** A part that does not move in a clip has no track in it. Three.js finds parts by name, so names must not contain dots or spaces. Two materials on one part split it into `name_1` and `name_2`.

**Third-party material**

16. **Ask for separable parts first.** This rules a mechanical model in or out faster than its looks do.
17. **Look for finished work first, with several search terms.** The reload set turned up in a search for arms, not for guns.
18. **Trace every license to the author's page.** Repository labels were wrong or contradictory for three sources.
19. **Round trips through Blender are not neutral.** One animated file played correctly in Three.js but had damaged arms after import and export.

**Open questions**

| Question | State |
|---|---|
| Would a player rate our rifle above the AR-7 and the generated rifle? | We think so in the resting view (section 5). Needs a blind comparison by people |
| Does the reload feel right at full speed, and how does the rifle look on a real graphics card and a Mac? | Not tested. Needs a person at the running game |
| Would a left hand improve the reload enough to justify its cost? | Open; next step in section 7.3 |
| Does current AI part splitting give usable magazines and openings? | Open; needs the trial in section 6.4 |

---

## 10. Sources

**Read directly on GitHub (R), December 2026.** Models inspected or used for previews, with the version we used: [Starter-Kit-FPS](https://github.com/KenneyNL/Starter-Kit-FPS) (185fd232), [shooter-asset-library](https://github.com/Touhid-HZ/shooter-asset-library) (1009454e), [fps-asset-kit](https://github.com/petroulacl/fps-asset-kit) (a19b7458), [AAA-Weapon-Pack](https://github.com/jaineil32624/AAA-Weapon-Pack) (fa6a4e76; the file came from an identical copy in [complete-3d-combat-pack](https://github.com/00dust81-hub/complete-3d-combat-pack)), [sint-3d](https://github.com/inhabitants/sint-3d) (944fc8c2), [FPS-Arms-3D](https://github.com/Ayush-Mohanty/FPS-Arms-3D) (c80a452e), [fc-weapons](https://github.com/zees-games/fc-weapons) (18be4538), [parametric-gunsmith](https://github.com/archangel110124/parametric-gunsmith) (6ba52f39), [zee-gs-weapons](https://github.com/zees-games/zee-gs-weapons) (700ad26a), [wrad-arms](https://github.com/wwwriks/wrad-arms) (f3987244), [MPFB2](https://github.com/makehumancommunity/mpfb2) (30c159e4).

Read only: [Claude Opus 5.5 weapon models](https://github.com/Cryptopiy/Claude-Opus-5.5-Guns-3D-Models) (f8c5854c; the cost table is in its `REPORT.md`, in Russian), [GDQuest FPS arms](https://github.com/gdquest-demos/godot-4-FPS-arms), [PartCrafter](https://github.com/wgsxm/PartCrafter), [PartPacker](https://github.com/NVlabs/PartPacker), [OmniPart](https://github.com/HKU-MMLab/OmniPart), [HoloPart](https://github.com/VAST-AI-Research/HoloPart), [Hunyuan3D-Part](https://github.com/Tencent-Hunyuan/Hunyuan3D-Part).

**Search excerpts of the vendor's or author's own pages (S):** [Flat Guns West on OpenGameArt](https://opengameart.org/content/cc0-flat-guns-west) and [on itch.io](https://pichuliru.itch.io/cc0-flat-guns-west), [fps arms (rigged only)](https://opengameart.org/content/fps-arms-rigged-only), [Tripo credits](https://www.tripo3d.ai/help/credit/how-do-credits-work), [Tripo on splitting models](https://www.tripo3d.ai/blog/auto-split-model-into-parts), [Tripo text-to-model](https://developers.tripo3d.com/en/docs/generation-text-to-model/standard), [Meshy Auto Split](https://docs.meshy.ai/en/api/auto-split), [Meshy API pricing](https://docs.meshy.ai/en/api/pricing), [Meshy plans](https://meshy.ai/pricing), [Hunyuan 3D on fal.ai](https://fal.ai/hunyuan-3d), [Tencent 3D pricing](https://www.tencentcloud.com/document/product/1284/75281), [Hunyuan3D-Part model page](https://huggingface.co/tencent/Hunyuan3D-Part).

**Search excerpts of third-party pages (S3):** [Runware price list for Tripo](https://runware.ai/collections/family-tripo), [Rodin Bang on Scenario](https://help.scenario.com/articles/7603337491-rodin-hyper3d-bang-the-essentials), [Rodin Bang on Layer](https://www.layer.ai/docs/models/hyper3d-bang.md), [3Dnatives on Rodin Gen-2.5](https://www.3dnatives.com/en/hyper3d-rodin-gen-2-5-ai-3d-print-preparation-10092026/).

**Credits for the preview pictures** (including the comparison in section 5). "AR-7 Vanguard" by Jaineil Rana / Jaking Company, CC BY 4.0. 3D models by Sint.fyi, CC BY 4.0, https://github.com/inhabitants/sint-3d. "FPS AK-74m animations" by [Cransh](https://sketchfab.com/ccransh), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [original page](https://sketchfab.com/3d-models/fps-ak-74m-animations-94be8385c402474cacd39bc096c6ca14). "Flat Guns West" by Pichuliru. Kenney, Quaternius, para and wriks: CC0. All were rescaled and re-rendered, and the cut in the Sint 3D picture is ours.

# How an AI agent team can obtain 3D game assets

Status: final for demo 01, December 2026. Three pipelines were run and measured; AI image and AI 3D services could not be tried (section 3).

This document covers how agents, working without a human artist and without a graphical interface, can produce or obtain the models, textures and animations a 3D game needs. It says what was tried in this repository's environment, what else exists, and what the owner would have to authorize to go further.

**How to read the evidence.** Every option carries one of these labels. Only **T** was tested here.

| Label | Meaning |
|---|---|
| **T** | Tested in this repository's Linux container, by an agent, for demo 01 |
| **R** | Not tested. The project's own license or README file was read on GitHub |
| **S** | Not tested. From web search excerpts of the vendor's own pages; the pages themselves could not be opened from here |
| **S3** | Not tested. From web search excerpts of third-party pages; treat as approximate |
| **K** | Not tested. General knowledge, not checked for this document |

No vendor price or terms page could be opened from here, so every price below comes from search excerpts. Prices and product versions change monthly. Re-check any of them before paying.

**Terms used below**

- *Mesh*: the surface of a model, made of triangles. *Topology* is how those triangles are laid out; bad topology deforms badly when animated.
- *UV map*: how a flat image is wrapped onto a mesh.
- *PBR maps*: the set of images describing a surface (albedo = colour, normal = small bumps, roughness, metalness).
- *Rig*: the skeleton inside a character. *Retargeting* is applying an animation made for one skeleton to another.
- *glTF/GLB*: the open 3D file format Godot imports best. *FBX* and *USD* are the common alternatives.
- *Equirectangular map*: a flat 2:1 image of a whole sphere, like a common world map. Its left and right edges meet (the *seam*), and its top and bottom rows each shrink to one point (the *poles*).
- *Seed*: a fixed starting number that makes "random" detail come out the same every time.
- *LOD*: a simplified copy of a model used when it is far away.
- *CC0*: public-domain-like, no conditions. *CC BY*: free, but the author must be credited.

---

## 1. Summary and recommendation

1. **Agents can make a complete asset set for a space scene with code alone (T).** Demo 01 ships 19 textures and 5 models, 26.5 MB in total, made without a human artist, GUI, GPU, account or paid service. The set can be rebuilt from scripts in a few minutes.
2. **The look is stylized-realistic, not photographic.** Every planet is recognizable at a glance and no seams or pole defects were found. Textures turn soft when the camera is very close, and surface features are only approximately placed.
3. **Use code first for** planets, skies, rocks, props, vehicles and other hard-surface objects. The scripts are Python: NumPy for textures, Blender as a Python module for models.
4. **When people will recognize real outlines, feed the generator a small open dataset.** Earth uses 1.24 MB of public-domain coastline data; everything else on it is generated. This was the most effective single step for recognizability.
5. **Real NASA maps are a workable option, not a full replacement.** From here, 7 of 10 bodies could be fetched, three of them at low resolution. More needs network permission.
6. **Do not expect code to make characters, creatures or cloth.** This is a judgement, not a test result. Use CC0 libraries first, then AI 3D services.
7. **AI image and AI 3D generation remain untested.** There was no tool, key or network access. Nothing here says whether they would do better or worse.
8. **Budget for looking, not only for generating.** Agents rendered their work, looked at it and corrected it two to seven times per planet. Numeric checks alone passed versions that looked wrong (section 3.5).

**Recommended next steps:** decide the art style and budget, allow the free asset hosts, then authorize one image model and one 3D service for a small trial (section 6).

---

## 2. Environment constraints found

| Constraint | Finding | Consequence |
|---|---|---|
| Compute | 4 shared CPUs, 15 GB RAM, **no GPU** | Enough for everything shipped in demo 01. Open-weight AI 3D and image models are impractical here. Blender's Cycles renderer works on CPU; EEVEE needs a GPU |
| Credentials | No API keys or cloud credentials | No paid service can be called |
| Network, reachable | github.com, raw.githubusercontent.com, codeload.github.com, PyPI, googleapis.com, amazonaws.com | Code, Python packages and GitHub-hosted assets are available |
| Network, blocked | nasa.gov, usgs.gov, wikimedia.org, Poly Haven, ambientCG, kenney.nl, Sketchfab, Hugging Face, download.blender.org; the APIs of Meshy, Tripo, Recraft, Stability, OpenAI, Replicate, fal | Most asset libraries, model weights and AI services need the owner to allow their hosts |
| Blender | `bpy` 5.3.1 works as a Python module: glTF export and re-import, Cycles CPU rendering. Draco and meshopt compression libraries are missing | Full scripted modelling without a GUI; export uncompressed |
| Engine | Godot 4.8 runs headless. With `xvfb-run godot --rendering-driver opengl3` it also renders images in software | Imports and engine conventions can be tested automatically, without a GPU or a screen |
| Web search | Works. Opening most vendor pages does not | Vendor facts below rest on search excerpts (S), not on reading the page |

---

## 3. Pipelines tried for demo 01 (solar system)

All shipped files, with sizes, scripts and licenses, are listed in `demos/01-solar-system/assets/MANIFEST.md`. The quickest way to judge the result is the overview image, [`contact_sheet.png`](../../tools/asset-pipeline/previews/contact_sheet.png). Setup and commands are in the [pipeline README](../../tools/asset-pipeline/README.md).

"Agent time" below is wall-clock time for one agent, including waiting for renders on a shared machine. Token cost was not recorded.

### 3.1 Procedural textures (NumPy)

| Field | Finding (T) |
|---|---|
| What | Colour maps for the Sun, eight planets and the Moon (2048x1024); normal maps for Mercury, Earth, the Moon and Mars; Earth clouds, night lights and a water mask for ocean glint; Saturn's ring strip; a 4096x2048 starfield. 19 PNG files, 25.0 MB |
| How | About 3,900 lines of Python with NumPy, SciPy and Pillow, fixed seeds. All detail is computed from the 3D direction on the sphere, not from the pixel position. Craters are stamped one by one, gas-giant bands are carried along a synthetic wind field, and geography is written as latitude/longitude tables |
| Result | All 19 files regenerate byte for byte (`build_all.py --verify`, which also covers the 5 models), on the same machine with the same package versions; other machines were not tested. No seam in the measurements or in the views inspected (numbers in section 7) |
| Quality | Good to very good for a stylized-realistic look. Strongest: Earth, Jupiter, Saturn, Mars and the Moon. Mars and the Moon show the right large features in roughly the right places |
| Cost | About two agent-hours in total, spread over parallel agents (table below). 187 s to regenerate everything with three parallel jobs. No GPU and no services |
| Verdict | **Worked. Default for planets, skies and similar surfaces** |

| Work package | Agent time | Look-and-adjust rounds | Generation time |
|---|---|---|---|
| Shared library, preview renderer, Moon | 12 min | 4 | Moon 17 s |
| Mercury, Venus, Mars | 25 min | 4, 4, 7 | 35 s, 9 s, 44 s |
| Earth (4 maps) | 40 min | 5 at full size, 2 at half size | 127 s |
| Jupiter, Saturn and rings, Uranus, Neptune | 30 min | About 5 for Jupiter, 2-3 for the others | 111 s, 42 s, 6 s, 61 s |
| Sun, starfield | 15 min | 3, 4 | 21 s, 17 s |

**What is weak**

- One pixel covers 0.18 degrees, so a planet goes soft once it is drawn much larger than about 1,000 pixels across.
- Feature positions on the Moon, Mercury and Mars come from the model's general knowledge and are approximate. Earth's mountains and climate zones are too; only its coastlines, lakes, rivers and ice are real data.
- Earth's cloud layer is heavy and hides much of the land. Close up it looks a little like marbled ink.
- Venus has more contrast than the real planet, Neptune is bluer, and Uranus is nearly featureless by design. Star positions are random; only the Milky Way's orientation is real.

**Not verified here:** how the textures look inside the running game. The game team checks that separately.

### 3.2 Scripted Blender models (`bpy`)

| Field | Finding (T) |
|---|---|
| What | Three asteroids (2,600-3,800 triangles), a space probe (10,688) and a small ship (3,708), as GLB. 1.5 MB together |
| How | About 1,300 lines of Python. Asteroids: a dense sphere displaced with noise and craters, then reduced, unwrapped and baked to 512x512 textures in Blender. Probe and ship: assembled from simple shapes (boxes, tubes, turned and lofted bodies) placed by arithmetic |
| Result | All five pass the pipeline's own validation and re-import without loss. All load in Godot 4.8 with the expected size, orientation and materials. Two builds were byte-identical on this machine |
| Quality | Probe and ship read clearly as what they are. The ship is generic, and surfaces are clean flat colours without panel lines or wear. Asteroids suit background use: up close the silhouette is polygonal and the texture blurs |
| Cost | About 26 agent-minutes; three to four look-and-adjust rounds for the first asteroid shapes. A full build takes 47-69 s, a preview render 13-24 s per model |
| Verdict | **Worked. Default for props, vehicles, rocks and modular pieces** |

**Not tried:** geometry nodes, LODs, collision shapes, characters, and rendering these models inside Godot (only the import was checked). `bpy` 5.3.1 needs exactly Python 3.13 and is a 428 MB download.

### 3.3 Real data (public-domain maps and models)

| Field | Finding (T) |
|---|---|
| What | Real maps for Venus, Earth, the Moon, Mars, Jupiter, Saturn and Neptune, plus Earth's night lights and a star map. Optional; **not shipped with the game** |
| How | [A 210-line script](../../tools/asset-pipeline/realdata/README.md) downloads files from fixed GitHub versions, checks their fingerprints, repairs edges and converts them to the game's format |
| Result | One run takes 38 s, downloads 23 MB and writes 24 MB. Automatic checks against known landmarks and coastlines confirmed that Earth, the Moon, Mars and Venus are not mirrored; for Saturn and Neptune the orientation is assumed |
| Quality | Earth, the Moon and Mars are good. **Jupiter, Saturn and Neptune are 720x360 sources**: soft up close, and Jupiter and Saturn are oversaturated. The Venus map is false-colour radar, not what the eye sees |
| Gaps | No public-domain source was found on GitHub for the Sun, Uranus or Saturn's rings. Mercury exists only as CC BY 4.0. NASA and USGS sites are blocked |
| Licensing | Most files rest on NASA's repository statement "free and without copyright", but another file in the same repository names a software license. The Moon map comes from a third-party copy. Individual files carry no credits |
| Cost | About 10 agent-minutes, mostly spent finding sources and checking licenses |
| Verdict | **Partly worked. Keep as an option**; revisit if NASA and USGS hosts are allowed |

**Real 3D models.** NASA's GitHub repository holds 257 GLB files, including Voyager, Cassini and Hubble. 221 of them use Draco compression, which neither Godot 4.8 nor our Blender module can open. A script of about 50 lines using the `DracoPy` package converted two Voyager models, and an asteroid shape model was converted from STL. The script was an experiment and is not in the repository. Scale differs from model to model.

### 3.4 AI image generation

| Field | |
|---|---|
| What | Generate one Mars-like 2:1 planet texture with an image model connected to the agent session, then check its projection, wrap seam, poles, resolution and cost |
| How | Searched the session's available tools once for `recraft` and once for `image generation` |
| Result | **Not possible.** `recraft` matched nothing. `image generation` returned only unrelated file-reading tools. No image was generated. Direct API calls were not attempted: there are no keys and the main image API hosts are blocked |
| Quality | Unknown. Nothing in this document should be read as a judgement of image-model quality for planet textures |
| Cost | Two tool searches, no money |
| Verdict | Blocked by access, not by a technical failure. Worth one retry once a service is authorized (section 6). Expect the wrap seam and the poles to be the weak points, for the reasons in section 4.2 |

### 3.5 What we learned about working this way

These points should carry over to later demos.

1. **The look-render-adjust loop made the quality.** A small software renderer drew each texture on a sphere in seconds, so an agent could see its own work and correct it. Build such a preview tool first.
2. **Numbers and eyes catch different defects; use both.** For Mercury, Venus and Mars, the seam and pole metrics passed in every round, including rounds that looked wrong. Measurements in turn found defects that looking had missed.

| Defect | Found by |
|---|---|
| Needle-like streaks at the poles | 3x zoom; metrics and small previews missed it |
| Volcanoes that read as craters | Render with a low sun |
| Flat, ribbon-like mountains | Zoomed views |
| Storms that appeared to rotate the wrong way | Measurement; missed by eye |
| Stretched stars near the poles, over-bright galactic core | Measurement; missed by eye |
| Mirrored sky | Test render inside Godot |

3. **Model knowledge is good enough for positions, not for outlines.** Tables of craters, cities, climate zones and mountain ranges written from memory were good enough at a scale of about 1-2 degrees. That figure is the worker's judgement, not a survey against a reference map. Coastlines need data.
4. **"Small open data in, procedural generator out" is worth reusing.** It fits when recognition depends on a few outlines or positions, those exist as small openly licensed files, and the rest is texture. Candidates are street maps for cities, elevation data for terrain and outlines of race tracks. It does not help when the texture itself is what people recognize, such as Jupiter's bands or a face.
5. **For hard-surface models, build from explicit shapes with exact dimensions.** Agents place parts reliably by arithmetic. Blender added most value in reducing, unwrapping, baking and exporting, less in inventing shapes.
6. **Check engine conventions in the engine.** With its default sky coordinates, Godot showed our star map mirrored. A corrected lookup was tested and handed to the game team, which has applied it.
7. **A successful exit code is not a successful import.** Godot returns 0 even when model imports fail, and it rejects common GLB compression (sections 4.6 and 7).
8. **Fix every random seed and test for identical output.** Two Blender builds first differed because of one built-in bevel operation. Without the test this would have gone unnoticed.

---

## 4. Wider landscape

### 4.1 Text-to-3D and image-to-3D

These turn a sentence or a picture into a textured mesh. In practice agents get better control with two steps: generate a concept image, then convert that image to 3D.

**Hosted services** (all have an HTTP API an agent can drive without a GUI)

| Option | Output | Rigging | Indicative cost | Output license | Evidence |
|---|---|---|---|---|---|
| **Meshy** (7.5) | GLB, FBX and others; textured, PBR | Yes, plus animation library; humanoids are the safe case, its docs conflict on four-legged models | Needs Pro plan or higher; **plan price and dollar value of a credit not found**. Text-to-3D with 2K textures 30 credits, rigging 5, each animation 3 | Paid plans: customer owns output. Free plan: CC BY 4.0, no API | S |
| **Tripo** (H3.1, H3.5, P2) | GLB by default; FBX available (S3) | Yes, plus retargeting to preset motions | H3.1 $0.10-0.20, H3.5 $0.30-0.40 per model; rig $0.25; animation $0.10 each. A second official page prices in credits instead | Free web tier is restricted; **commercial rights for API output not confirmed** | S, license S3 |
| **Rodin / Hyper3D** (Gen-2.5) | GLB, USDZ, FBX, OBJ, STL | Not checked | Direct API needs a business subscription, about $120/month (excerpt was garbled). About $0.40 per model through resellers | Not checked | S, resale price S3 |
| **Tencent Hunyuan3D** (3.x) | Textured mesh, optional PBR | Not checked | $0.02 per credit; one documented low-poly PBR call is 35 credits, so about $0.70 (our calculation, from pages dated January 2026). Resellers list v3.6 at about $1.30 textured | Not checked for the hosted service | S |
| **fal.ai** (aggregator) | Depends on model | Not checked | TRELLIS.2 about $0.30, Hunyuan3D v3 from $0.225, Rodin from $0.40 per model | Follows each model's terms | S; the $0.30 figure is from a page almost three years old |

*Example budget, using Tripo's listed prices:* one textured H3.5 character, rigged, with five animations is about $0.40 + $0.25 + $0.50 = **$1.15** (our sum, not a quote). Assume several attempts per accepted asset.

**Open-weight models**

| Model | Needs | License | Evidence |
|---|---|---|---|
| **TRELLIS.2** (Microsoft, image to GLB with PBR) | NVIDIA GPU with 24 GB or more, Linux. About 3 s to 60 s per model on an H100, depending on resolution | MIT for code and weights. Its nvdiffrast dependency permits research or evaluation use only, which needs a legal look before commercial use; whether it affects generated models is an open question | R |
| **Hunyuan3D 2.1** (Tencent, image to PBR mesh) | 10 GB of GPU memory for shape, 21 GB for texture, 29 GB for both | Tencent community license: **excludes the EU, UK and South Korea**; separate permission above 1 million monthly users; Tencent claims no rights in outputs | R |
| **Stable Fast 3D / SPAR3D** (Stability) | About 6 GB / 7-10.5 GB of GPU memory. Experimental Mac support | Free commercially up to $1M annual revenue | R, license S |
| **TripoSG** (geometry only, K) | NVIDIA GPU with 8 GB or more | MIT | R |

- **Why not run them here:** they are built for CUDA GPUs with 6-29 GB of memory, this container has none, and Hugging Face, which hosts the weights, is blocked. Newer Hunyuan3D 3.x versions appear to be hosted-only (S3).
- **On an Apple Silicon Mac** it is possible but rough. Community ports of TRELLIS.2 ask for 24 GB or more of memory. One tester on an M1 Max reported about 3.5 minutes for the shape but over an hour for texture baking, with an unusable texture (S3).
- **On a rented GPU** the open models become practical. That needs a cloud account and adds operations work; per-call services are simpler at small volumes.

**Typical failure modes** (K, partly S3): invented or mushy back sides; dense, irregular triangles that animate badly; fused parts that should be separate, such as doors and wheels; lighting baked into the colour texture; garbled small text; inconsistent style and scale across a set. Good for props and background objects, weaker for hero characters and anything with moving parts. Independent benchmarks were hard to find; most comparisons online are written by vendors.

**What we would need:** an account and key, the service's API and download hosts allowlisted, and no GPU. Agents should download results immediately. Meshy appears to keep API files for about three days below its enterprise plan, fal.ai keeps queue results for one hour, and Tripo's own Go SDK warns that model links expire after about five minutes (all S).

### 4.2 AI image generation (textures, skyboxes, concept art, UI)

| Option | Strength | Drive headlessly? | Indicative cost per image | Evidence |
|---|---|---|---|---|
| **Recraft** | Vector (SVG) and consistent brand-style art; good fit for UI and icons | API, and an official hosted MCP server with account sign-in instead of a key. The two are billed separately: MCP uses subscription credits | About $0.007-0.25 raster, up to $0.30 vector | S |
| **OpenAI GPT Image 2.6** | Instruction following | API | About $0.025 at default settings. `gpt-image-1.5` is retired; `gpt-image-2` ends February 2027 | S |
| **Google Nano Banana 3** (Gemini) | Large output sizes | API | $0.034 at 1K, $0.113 at 4K, $0.34 at 8K. Imagen 4 has been shut down | S |
| **FLUX.2** (Black Forest Labs) | API plus downloadable weights | API, or own GPU | From about $0.014. Klein 4B weights are Apache 2.0; Klein 9B and Dev weights are non-commercial by default | S, Dev S3 |
| **Stable Diffusion family** | Large ecosystem of tiling and control add-ons | API, or own GPU | Free commercially up to $1M revenue; GPU needed | K |
| **Skybox AI** (Blockade Labs) | Made for 360-degree panoramas | API | Plans from about $20/month; which tier includes API use is unclear | S |

No image model was tested here (section 3.4). Commercial-use terms of image outputs were not checked.

**Problems specific to game textures** (K)

- **Tiling.** General models do not guarantee that opposite edges match. Fixes are special tiling modes in self-hosted models, or offsetting the image and repainting the seam.
- **Planet maps and skyboxes.** A globe texture is an equirectangular image: the left and right edges must meet, and the top and bottom rows each collapse to one point. General models imitate the look without obeying the geometry, so expect a seam and pinched poles. More reliable: generate flat material patches and let code project them by 3D direction, which is seamless by construction. The projection half of that is what demo 01 uses (T); feeding it AI-made patches is untested.
- **Fake lighting.** Generated "textures" often contain shadows and highlights that then clash with the game's own light.
- **PBR maps.** Image models give colour only. Normal and roughness can be estimated from colour, but the result is a guess. Open models for this include Ubisoft CHORD and Comfy Tatami (the latter reported as Apache 2.0, S). Procedural generation has the advantage here: it knows the height it used, so colour and normal map always match (T).
- **Consistency.** Ten separate prompts give ten styles. Use one reference image or saved style for the whole set and review the set side by side.

### 4.3 Rigging and animation

Nothing in this section was tested here.

| Option | What it does | Drive headlessly? | Cost and license | Evidence |
|---|---|---|---|---|
| **Quaternius Universal Animation Library** | 120+ ready clips on one humanoid skeleton; glTF, FBX | Yes, they are files | CC0; free standard version, paid extras | S |
| **Tripo / Meshy rigging** | Auto-rig plus preset motions; Meshy returns FBX and GLB | Yes, API | See 4.1 | S |
| **Mixamo** (Adobe) | Humanoid auto-rig and large motion library | **No known public API**; needs a person in a browser | Free, royalty-free in games; raw files may not be redistributed, so **do not commit them to a public repo** | S3, API K |
| **AccuRIG 2** | Free humanoid auto-rig, FBX/USD export | Windows desktop app; no command line found, which is not proof that none exists | Free; account needed to export | S3 |
| **Rigify via `bpy`** | Blender's own rig generator, scripted | Yes. Agent must place the joints and fix the skin weights | Free | K |
| **UniRig / SkinTokens** | Open AI auto-riggers, also for non-humanoids | Yes, on a GPU with 8 GB / 14 GB | MIT code | R |
| **Kimodo** (NVIDIA) | Text to motion | Yes, about 17 GB of GPU memory, less with text encoding on CPU | Apache 2.0 code; model licenses vary, and one variant is research-only | R |
| **HY-Motion 1.0** (Tencent) | Text to motion | Yes, 24-26 GB of GPU memory | **Sources conflict on the license** and the license file was not found; check before use | R, license S3 |
| **Move AI, DeepMotion** | Video to motion | APIs offered | Usage-based or quoted; prices not confirmed | S3 |

- **Mechanical motion needs none of this.** Orbits, wheels, doors, turrets and cameras are simple transforms that agents write in engine code or keyframe with `bpy`.
- **For humanoids, use one standard skeleton for every character** and share one animation library. That avoids most retargeting work.
- **Typical failures** (K): sliding feet, elbows and shoulders that collapse, broken fingers, and no usable auto-rig for unusual body shapes.

### 4.4 Procedural generators agents can script

| Tool | Good for | Output | License | Evidence |
|---|---|---|---|---|
| **Blender `bpy`** (modifiers, geometry nodes) | General modelling, UVs, baking, rendering previews | glTF, FBX, USD, OBJ | GPL tool; your output is yours | **T**; results in 3.2. Geometry nodes not tried |
| **NumPy / SciPy / Pillow** | Textures, height maps, planet maps | PNG | Permissive | **T**; results in 3.1 |
| **CadQuery, build123d** | Precise hard-surface parts with exact holes and bevels | STEP, STL and others; convert for games | Open source | K; both available on PyPI |
| **OpenSCAD, SDF libraries, manifold3d** | Boolean shapes, organic blends | Meshes without UVs | Open source | K |
| **trimesh** | Mesh inspection, repair, conversion | glTF, OBJ, STL | MIT | K; on PyPI |
| **MPFB / MakeHuman** | Parametric, rigged humans in Blender | Through Blender | GPL tool, CC0 assets, no claim on output | R |
| **Infinigen** | Procedural nature and interiors | OBJ, FBX, USD and others after baking. Slow; the raw scenes are far too heavy for real-time games | BSD-3 | R |
| **Tree, terrain and city add-ons** | Vegetation, landscapes, buildings | Through Blender | Varies per add-on | K |

Quality depends on how well the agent can describe a shape in code. Hard-surface and mathematical shapes worked here (T); faces, animals and cloth are expected not to (K). An agent must render and look at its results, because a script that runs without errors can still produce a wrong-looking object. No credentials or GPU are needed, and most tools install from PyPI or GitHub.

### 4.5 Free asset libraries

| Library | Content | License | Agent access | Evidence |
|---|---|---|---|---|
| **KayKit** (on GitHub) | Low-poly characters, dungeon and other packs | CC0 (character pack checked) | **Reachable today** | R; repository reachable **T**, no model used yet |
| **Kenney** | Large, consistent low-poly sets, UI, audio | CC0 assets | Website blocked; Godot starter kits on GitHub **reachable today** | R; repository reachable **T**, no model used yet |
| **Quaternius** | Low-poly models, animations | CC0 | Website access not checked from here | S |
| **Poly Haven** | High-quality HDRIs, textures, models | CC0 | API; a distinct User-Agent and a "Powered by Poly Haven" credit are required for API use. Its pages disagree on whether commercial API use is free. The assets themselves are CC0 | S |
| **ambientCG** | PBR materials | CC0 | Documented API | S |
| **NASA 3D Resources** | Spacecraft, some celestial models | Stated as "free and without copyright", with rules on the NASA logo and on implying endorsement; some items credit outside contributors | Reachable on GitHub; most GLBs need Draco decoding first (section 3.3) | **T** for access and conversion, license R |
| **Sketchfab** | Over 1 million free models | Per model: CC0, CC BY, and also non-commercial or no-derivatives variants. **Filter each one** | API returns glTF, GLB, USDZ; needs a user account | S |
| **Objaverse / XL** | Very large research collections | **Per object**; the collection's license does not cover the objects. Not every author agreed to the collection | Hosted on Hugging Face, blocked | S |
| **OpenGameArt** | Mixed 2D, 3D, audio | Per item, including share-alike and GPL | No official API known | K |

The main weakness of libraries is style: packs from different authors rarely match. Prefer building a whole demo from one author's packs. Record source, author and license for every file in the demo's asset manifest. Expect license checking to be the main work: many "NASA texture" collections on GitHub have no traceable origin (T).

### 4.6 Post-processing an agent should own

| Step | Tool | Finding | Evidence |
|---|---|---|---|
| Validate glTF | Khronos glTF-Validator 2.0.0-dev.3.10 | Ran from its GitHub release. Passed a good file; failed a deliberately corrupted one with a clear code and exit status 1 | **T** |
| Simplify, make LODs | gltfpack 1.3, option `-si 0.25 -noq` | A sphere went from 16,128 to 4,032 triangles and loaded in Godot | **T** |
| Compress meshes | gltfpack `-c`, `-cc`, or default quantization | Smaller files (398 KB to 111 KB in our sample), but **Godot 4.8 refuses to load them** | **T** |
| Compress textures (KTX2/Basis) | gltfpack `-tc` or `-tu`, with `-noq` | Loads in Godot 4.8 with the right size. Pixels not compared | **T** |
| Edit glTF files | gltf-transform (Node.js) | MIT. Not run here | R |
| Decode Draco GLBs | `DracoPy` 2.2.0 and a short script | Turned files that Godot 4.8 refuses into plain GLB that loads | **T** |
| Check geometry | Our [`validate_glb.py`](../../tools/asset-pipeline/blender/validate_glb.py) | Confirms that parts are closed and face outward, sizes match, and there are no stray objects. It catches flipped surfaces that a Blender render does not show | **T** |
| Engine-side settings | Godot import presets | LOD generation is switched on by default for imported models (T); its effect and Godot's GPU texture compression were not measured (K). Plain GLB and PNG are usually enough | T / K |
| Visual check | Render previews, then review with a vision-capable model | Found defects that every numeric check had passed (section 3.5). Needs a 3x zoom on the poles, a low-sun view and a feature close-up; thumbnails are not enough | **T** |

**Practical rule for Godot:** ship plain GLB, or run gltfpack only with `-noq` and without `-c` or `-cc`.

---

## 5. Recommended pipeline per asset type

| Asset type | Default with what we have today | Basis | Upgrade if the owner authorizes it |
|---|---|---|---|
| Planets, moons | Procedural textures sampled by 3D direction, plus small open vector data where outlines matter | **T** | NASA and USGS hosts for sharper real maps and elevation data |
| Skyboxes | Procedural starfield or gradient sky; check orientation in the engine | **T** for stars, K for gradients | Poly Haven HDRIs; Skybox AI for stylized scenes |
| Rocks, asteroids | Scripted `bpy`: displace, reduce, bake | **T** | Poly Haven scans for close-up rocks |
| Hard-surface props, vehicles | Scripted `bpy` from explicit shapes; CC0 packs on GitHub | **T** for `bpy`, R for packs | fal.ai comparison of image-to-3D models; keep moving parts as separate meshes |
| Terrain | NumPy height maps with noise and craters or erosion, engine terrain or `bpy` mesh | K; same methods as the planet maps | Elevation data; Poly Haven and ambientCG ground materials |
| Environments, buildings | Modular pieces from `bpy` or CC0 packs, placed by code | K | Kenney, Quaternius and Poly Haven hosts; AI-generated hero pieces |
| Characters | CC0 rigged characters (KayKit); MPFB for realistic proportions | R, untested | Tripo or Meshy: concept image, model, auto-rig |
| Animation | Code-driven for machines; clips included in CC0 packs | K | Quaternius library; Tripo or Meshy motions; GPU text-to-motion later |
| UI, icons, 2D | SVG written by the agent; engine themes | K | Recraft for vector sets; any image API for concept art |

Audio is out of scope.

---

## 6. Open questions and requests for the owner

In priority order. None of these blocks demo 01.

Host names marked * come from general knowledge and must be confirmed during setup; the others appeared in vendor or agency search results (S). Download hosts often differ from the API host. Trial budgets are our estimates.

| # | Decision | What it unlocks | What to authorize |
|---|---|---|---|
| 1 | **Art style and budget.** Stylized low-poly or realistic? What may a one-off trial cost, and what is the monthly ceiling? | Everything below. Low-poly suits agents, the CC0 libraries and mobile | An answer. We suggest low-poly for the next demo and about $30 for one trial of rows 3 and 4 |
| 2a | **Allow CC0 asset libraries** | Free characters, props, materials and skies at once | No credential. `api.polyhaven.com`, `dl.polyhaven.org`, possibly `cdn.polyhaven.com`, `ambientcg.com`, `kenney.nl`, `quaternius.com` |
| 2b | **Allow NASA and USGS map hosts** | First-hand Moon maps up to 16K and Mercury mosaics (S); Mars and Venus mosaics and elevation data for true relief (K) | No credential. `svs.gsfc.nasa.gov` and `planetarymaps.usgs.gov` add the most, with `astrogeology.usgs.gov` for the catalogue. Some USGS files are 2-4 GB |
| 3 | **Connect one AI image tool** | The first real test of AI textures, concept art and UI; also the input for image-to-3D | Recraft: connect its hosted MCP server `mcp.recraft.ai` with an account sign-in, **or** an API key with `external.api.recraft.ai`*. Alternatives: a Gemini key (`generativelanguage.googleapis.com`*, may already be reachable, not checked) or an OpenAI key (`api.openai.com`*). About $5-10; a Recraft subscription is priced separately |
| 4 | **Open one AI 3D account** | A character and prop trial in the next demo, the area where code is weakest | For a comparison of several models: a fal.ai key with `queue.fal.run`, `fal.run`* and its media hosts under `fal.media`*; about $20. For a rigged, animated character: a Tripo key with `openapi.tripo3d.ai`, or a Meshy key (Pro plan) with `api.meshy.ai`*, plus download hosts; roughly $1-2 per character before retries |
| 5 | **Is CC BY material acceptable?** It requires a visible credits list | A real Mercury map now, and a far larger choice of models later | Yes or no. Until then we use CC0 and public domain only |
| 6 | **Real maps as the default look, or as an option?** | A clear target for the next version | A choice. We suggest keeping the generated set as the default: it covers all ten bodies in one style. Real maps cover seven and differ in style and sharpness |
| 7 | **Is a star catalogue with an unclear license chain acceptable?** `johanley/star-catalog` on GitHub is declared CC0 by its compiler, but its sources (Hipparcos, Yale, SIMBAD) have no license statement there | Real constellations (5,112 stars). A small change to the generator | Yes or no. The NASA star map in the real-data set also has real star positions, with a clearer origin but as a softer image |
| 8 | **Will any demo be sold or published, and where?** | Correct license choices. Steam asks developers to disclose AI-generated content that players see (S3). The Hunyuan3D open weights exclude the EU, UK and South Korea (R) | An answer before the first release |
| Later | **GPU access for open-weight models** | No per-model fees, more control, more setup work | A cloud GPU account and `huggingface.co` with its download hosts*. Or tell us the MacBook Pro's chip and memory: 24 GB or more allows a slow local trial (S3) |

Store keys as environment secrets. Never paste them into chat or commit them.

---

## 7. Appendix: how to verify agent-made assets

An asset is accepted only when it passes the automatic checks and has been looked at.

**Planet and skybox textures**

1. *Format*: exact size, colour mode and file weight.
2. *Wrap seam*: compare the average difference between the last and first columns with the average difference between ordinary neighbouring columns. The ratio should be about 1 or lower.
3. *Poles*: variation along the first and last rows should be close to zero, since each row is nearly a single point.
4. *Sphere preview*: render the texture on a sphere from the front, over the seam, and over each pole. Flat images hide pole problems.

**Measured on the shipped textures (T)**

| Check | Result | How to read it |
|---|---|---|
| Wrap seam ratio | 0.46 to 1.11 for all maps; night lights 0.00, because black ocean meets black ocean | About 1.0 or below means no seam. Ordinary columns vary between about 0.6 and 1.4 on a rough map, so look closer above about 1.5 |
| Pole-row variation | At most 2.5 of 255 brightness levels (Sun); 2.2 for Earth's clouds; 1.0 or less for the rest | Below about 3 is fine. Normal maps are excluded: their directions turn around the pole |
| Repeatability | 24 of 24 shipped files (19 textures, 5 models) identical in a rebuild on the same machine, checked against `tools/asset-pipeline/checksums.sha256` | A different CPU, system or library version may change some bytes |

These numbers are necessary, not sufficient. Add a 3x zoom at both poles, a low-sun view for relief, and a check inside the engine for orientation. For Earth, comparing the maps with the land outline was cheap and precise: none of the 63,640 lit pixels in the night map falls where less than 35% of the pixel is land.

**Models**

1. *Validate* with glTF-Validator: no errors. On our corrupted test file it reported `ACCESSOR_INDEX_OOB` and exited with status 1.
2. *Re-import* into a fresh Blender scene and compare object count, triangle count, size and materials with the original.
3. *Import into Godot headless, then load the result in a script.* **Do not trust the exit code.** In our test three of seven files failed to import and Godot still returned 0. The check must scan the log for `ERROR` and confirm that each model loads with the expected triangle count.
4. *Render previews* from several angles and have a vision-capable model review them against the request.

**Compression test behind the rule in 4.6** (one textured sphere, gltfpack 1.3, Godot 4.8 stable)

| Variant | Size | Loads in Godot |
|---|---|---|
| Uncompressed | 398 KB | Yes |
| Simplified, `-si 0.25 -noq` | 131 KB | Yes, 4,032 triangles |
| Quantized (gltfpack default) | 264 KB | **No**: `KHR_mesh_quantization` not supported |
| Meshopt, `-noq -c` | 230 KB | **No**: `EXT_meshopt_compression` not supported |
| Meshopt and quantized, `-cc` | 111 KB | **No** |
| KTX2 texture, `-noq -tc` | 390 KB | Yes |
| KTX2 texture, high quality, `-noq -tu` | 427 KB | Yes |

The sample's texture is a small synthetic grid, so the file sizes say little about real assets. The validator does not understand the meshopt and KTX2 extensions; it reports them as notices, not errors. Draco was tested separately with a NASA model: Godot 4.8 refuses it with "required extension 'KHR_draco_mesh_compression' is not supported".

**Main sources**

Read directly on GitHub: [TRELLIS.2](https://github.com/microsoft/TRELLIS.2), [Hunyuan3D 2.1](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1), [nvdiffrast](https://github.com/NVlabs/nvdiffrast), [Stable Fast 3D](https://github.com/Stability-AI/stable-fast-3d), [SPAR3D](https://github.com/Stability-AI/stable-point-aware-3d), [TripoSG](https://github.com/VAST-AI-Research/TripoSG), [UniRig](https://github.com/VAST-AI-Research/UniRig), [SkinTokens](https://github.com/VAST-AI-Research/SkinTokens), [Kimodo](https://github.com/nv-tlabs/kimodo), [HY-Motion](https://github.com/Tencent-Hunyuan/HY-Motion-1.0), [MPFB](https://github.com/makehumancommunity/mpfb2), [Infinigen](https://github.com/princeton-vl/infinigen), [KayKit Adventurers](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0), [Kenney City Builder kit](https://github.com/KenneyNL/Starter-Kit-City-Builder), [NASA 3D Resources](https://github.com/nasa/NASA-3D-Resources), [NASA WebWorldWind](https://github.com/NASAWorldWind/WebWorldWind), [star-catalog](https://github.com/johanley/star-catalog). Data used in the shipped Earth maps: [Natural Earth](https://github.com/nvkelso/natural-earth-vector) 1:50m, version 5.1.2, public domain.

Search excerpts only: [Meshy API pricing](https://docs.meshy.ai/en/api/pricing), [Meshy rigging](https://docs.meshy.ai/en/api/rigging), [Meshy ownership](https://help.meshy.ai/en/articles/10137554-what-is-the-ownership-of-the-generated-models), [Tripo pricing](https://developers.tripo3d.ai/en/pricing), [Rodin Gen-2.5](https://docs.hyper3d.ai/en/api-specification/rodin-gen2-5), [Hyper3D pricing](https://hyper3d.ai/pricing), [Tencent 3D pricing](https://www.tencentcloud.com/document/product/1284/75281), [fal pricing](https://fal.ai/pricing), [Hunyuan 3D v3.6 on fal](https://fal.ai/models/hunyuan-3d/v3.6/image-to-3d), [Recraft API pricing](https://www.recraft.ai/docs/api-reference/pricing), [Recraft MCP](https://www.recraft.ai/blog/recraft-mcp), [Recraft remote server](https://www.recraft.ai/docs/mcp-reference/remote-server), [Tripo Go SDK](https://pkg.go.dev/github.com/VAST-AI-Research/tripo-go-sdk), [fal queue API](https://fal.ai/docs/documentation/model-apis/inference/queue.md), [OpenAI images](https://developers.openai.com/api/docs/guides/image-generation), [OpenAI deprecations](https://platform.openai.com/docs/deprecations), [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing), [FLUX.2](https://docs.bfl.ai/flux_2), [Skybox AI API](https://skybox.blockadelabs.com/api-membership), [Stability license](https://stability.ai/license), [Quaternius animations](https://quaternius.com/packs/universalanimationlibrary.html), [Poly Haven API](https://polyhaven.com/our-api), [Poly Haven API repository](https://github.com/Poly-Haven/Public-API), [ambientCG API](https://docs.ambientcg.com/api/v3/), [ambientCG license](https://docs.ambientcg.com/license), [NASA CGI Moon Kit](https://svs.gsfc.nasa.gov/4720), [USGS Mercury mosaic](https://astrogeology.usgs.gov/search/map/mercury_messenger_mdis_global_mosaic_250m), [Sketchfab download API](https://sketchfab.com/developers/download-api/guidelines), [Objaverse](https://huggingface.co/datasets/allenai/objaverse), [Mixamo FAQ](https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html), [TRELLIS.2 on an M1 Max](https://lilting.ch/en/articles/trellis2-m1-max-hands-on), [Steam AI disclosure](https://www.pcgamer.com/software/ai/steam-updates-ai-disclosure-form-to-specify-that-its-focused-on-ai-generated-content-that-is-consumed-by-players-not-efficiency-tools-used-behind-the-scenes/).

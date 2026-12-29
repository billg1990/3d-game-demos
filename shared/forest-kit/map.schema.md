# Forest kit: `map.json` schema (version 1)

Status: **final for the kit of 29 Dec 2026** (see `MANIFEST.md` for the files and checksums).
Since the first draft only optional fields were added and three texts were made precise after the
two game teams measured them: the cell diagonal (4.1), the tint encoding (4.3) and the fog formula
(9). The level itself (numbers, instance counts) changes whenever the generator is re-run, so
loaders must read everything from `map.json` and hard-code nothing.

`map.json` is the single description of the forest level. Two engines read it: Godot 4.8
(demo 02) and Three.js (demo 03). Everything else in the kit is referenced from it by a path
relative to the folder that contains `map.json`.

A small hand-made example is in [`sample/`](sample/): `map.sample.json`,
`terrain_height.sample.bin`, `terrain_splat.sample.png`. It uses a coarse grid (41 samples) and
model files that do not exist, so it also tests the placeholder path of a loader.

## 1. Conventions

| Topic | Rule |
|---|---|
| Axes | Right-handed, **+Y up**, metres. Same as glTF, Godot and Three.js, so positions and rotations are used unchanged in both engines |
| Compass | North = **-Z**, east = +X. The world is a square centred on the origin: x and z run from `-size_m/2` to `+size_m/2` |
| Angles | **Radians.** `yaw` is a rotation about +Y, counter-clockwise seen from above (the value both engines take as `rotation.y`) |
| Facing | A thing with yaw 0 faces **+Z** (the glTF "front"). Facing direction = `(sin yaw, 0, cos yaw)`. A camera in either engine looks along its local -Z, so a camera that should look along a facing yaw gets `rotation.y = yaw + PI` |
| Colours | Strings `"#rrggbb"`, **sRGB**. `Color.html()` in Godot and `new THREE.Color(str)` both convert correctly |
| Image rows | Row 0 of every map image and of the height grid is the **north edge (z = -size/2)**; column 0 is the west edge (x = -size/2). A top-down picture with north up is the image as stored |
| Numbers | Plain JSON numbers, finite, positions rounded to 3 decimals |
| Paths | Relative to the folder of `map.json`, forward slashes |
| Unknown fields | Loaders must ignore fields they do not know |

## 2. Top level

```jsonc
{
  "version": 1,
  "name": "forest_01",
  "generator": { "tool": "tools/forest-kit", "seed": 1234 },   // informational
  "world":     { ... },   // section 3
  "terrain":   { ... },   // section 4
  "water":     { ... },   // section 5
  "models":    { ... },   // section 6
  "instances": [ ... ],   // section 7
  "gameplay":  { ... },   // section 8
  "environment": { ... }, // section 9
  "views":     [ ... ]    // section 10
}
```

## 3. `world`

```jsonc
"world": {
  "size_m": 200.0,                       // side of the square, metres
  "playable_min": [-84.0, -84.0],        // [x, z] corner of the area the player may walk in
  "playable_max": [ 84.0,  84.0],
  "chunk_size_m": 25.0                   // suggested cell size for grouping instances and terrain (section 7.2)
}
```

Guarantees of the generator: outside the playable rectangle the ground rises into a ridge covered
with trees, and from any playable point at eye heights 1.5 to 4 m the edge of the terrain is hidden
by ground, trees or fog. Games must still clamp the player to the playable rectangle; there is no
collision wall in the data.

## 4. `terrain`

```jsonc
"terrain": {
  "samples": 401,                        // the height grid is samples x samples values
  "height_file": "terrain_height.bin",   // uint16 little-endian, row-major, no header: samples*samples*2 bytes
  "height_preview": "terrain_height.png",// optional: the same data as a 16-bit greyscale PNG, for tools and people
  "height_min_m": -3.2,                  // value 0 maps to this height
  "height_max_m": 17.5,                  // value 65535 maps to this height
  "splat_file": "terrain_splat.png",     // 8-bit RGB, no alpha
  "splat_channels": ["dirt", "rock", "sand"],   // R, G, B; the base layer fills the rest
  "base_layer": "grass",
  "tint_file": "terrain_tint.png",       // optional, may be absent: 8-bit RGB colour variation, see 4.3
  "layers": {
    "grass": { "albedo": "textures/ground_grass_albedo.jpg", "normal": "textures/ground_grass_normal.jpg",
               "tile_m": 4.0, "roughness": 0.95 },
    "dirt":  { ... }, "rock": { ... }, "sand": { ... }
  }
}
```

### 4.1 Height grid

- Value `v` at row `j`, column `i` is stored at byte offset `2 * (j * samples + i)`, little-endian.
- `cell = size_m / (samples - 1)`. Sample `(i, j)` sits at `x = -size_m/2 + i * cell`,
  `z = -size_m/2 + j * cell`. Samples are **on the grid vertices** (the first and last sample are
  exactly on the world edges).
- `height_m = height_min_m + v / 65535 * (height_max_m - height_min_m)`.
- Height at any point: bilinear interpolation of the four surrounding samples. Every instance `y`
  in section 7 was computed this way, so an engine that builds its mesh from the full grid gets
  instances that sit on the ground. If you build a coarser mesh (every 2nd sample), still use the
  full grid for the player's ground height, or feet and tree bases will float or sink by a few cm.
- Triangulation: the kit does not prescribe a diagonal; all its own numbers (instance `y`,
  validation) use the bilinear surface. **Draw the ground with the diagonal your collision uses.**
  Measured by demo 02: Godot's `HeightMapShape3D` under Jolt splits each cell from `(i+1, j)` to
  `(i, j+1)`; two flat triangles differ from the bilinear surface by up to 0.13 m on the steepest
  cells of this map (under 3 cm on more than 98 % of it), and the wrong diagonal by up to 0.28 m.
  An earlier draft of this file named the other diagonal; ignore that.
- **Do not load the PNG in an engine.** Godot 4.8 `Image.load_from_file` turns a 16-bit PNG into
  8-bit (measured), and a browser canvas does the same. The `.bin` is the engine input.
- Godot: read with `FileAccess.get_buffer()` then `decode_u16()`, or build a `HeightMapShape3D`
  from the floats. A `.bin` file is not a Godot resource: add `*.bin` to the export preset's
  `include_filter`, or it will be missing from the exported game.
- Three.js: `new Uint16Array(await (await fetch(url)).arrayBuffer())`.

### 4.2 Splat map (ground material weights)

- 8-bit RGB PNG, any size (1024 x 1024 expected), covering the whole world. No alpha channel on
  purpose: alpha invites premultiplication and Godot's "fix alpha border" import step, both of
  which change the colour bytes.
- Weight of `splat_channels[k]` = channel k / 255. Weight of `base_layer` = `1 - (R+G+B)/255`,
  never negative (the generator keeps `R+G+B <= 255`).
- Lookup for a world position: `u = (x + size_m/2) / size_m`, `v = (z + size_m/2) / size_m`,
  with `v = 0` at the **first image row**. Godot's UV origin is the top-left of the image, so this
  is used directly. In Three.js set `texture.flipY = false` (the default `true` would mirror
  north and south).
- It is data, not colour: sample it **linear** (Godot: no `source_color` hint, import as lossless,
  mipmaps on; Three.js: `texture.colorSpace = THREE.NoColorSpace`).

### 4.3 Layers and tint

- Each layer has tiling `albedo` (sRGB, JPEG) and `normal` (tangent space, OpenGL convention,
  linear) textures. One repeat covers `tile_m` metres.
- Lay the tiles with **image-right = east (+X) and image-up = north (-Z)**. Godot (v runs down the
  image): `uv = vec2(x, z) / tile_m`. Three.js with the default `flipY = true` (v runs up the
  image): `uv = vec2(x, -z) / tile_m`.
- With that layout the normal map reads: red = +X (east), green = -Z (north), blue = up. On this
  map's gentle slopes it is fine to use that as a world-space normal directly and then tilt it by
  the terrain normal; no per-vertex tangents are needed.
- `roughness` is one number per layer; metallic is 0.
- `tint_file` (optional): low-frequency colour variation over the whole map, same UV as the splat
  map. Multiply the blended albedo by `tint * 2`, where **"128 = no change" refers to the stored
  bytes**: either sample it as sRGB colour and multiply the sRGB-encoded albedo, or load it as raw
  data and multiply linear albedo by `(2 * t) ^ 2.2`. It hides texture repetition at a distance.
  Skip it if absent.
- The ground normal maps are JPEG: **renormalize after sampling** (length error 2-3 % on average).
- `textures/textures.json` lists per texture the mean colour, the relief the normal map encodes and
  a `second_scale_hint`: sampling the same map a second time at `uv * 0.23` and mixing it in with
  distance (from 5 m to 22 m, up to 65 %) hides the 4 m repeat.

## 5. `water`

```jsonc
"water": {
  "level_m": -0.6,                         // y of the water surface; the same everywhere
  "surface": { "file": "models/water_surface.glb", "node": "water_surface" },  // optional mesh, see below
  "river": {
    "points": [[x, z, half_width_m], ...],  // centreline, ordered upstream -> downstream
    "max_depth_m": 1.1,
    "flow_speed_mps": 0.6                  // suggestion for scrolling the water texture
  },
  "appearance": {                          // suggestions; each engine writes its own water shader
    "shallow_color": "#5fa39a", "deep_color": "#1f4d55",
    "depth_fade_m": 1.0,                   // depth at which the deep colour is reached
    "opacity_shallow": 0.35, "opacity_deep": 0.9,
    "roughness": 0.08, "foam_color": "#eef6f2", "foam_shore_width_m": 0.35,
    "wave_height_m": 0.03, "wave_length_m": 1.6,
    "normal_map": "textures/water_normal.jpg",   // optional: tiling ripple normal map (OpenGL convention, linear)
    "normal_tile_m": 3.0                         // one repeat covers this many metres; scroll two copies at different speeds
  }
}
```

- The ground is below `level_m` only inside the river corridor. Elsewhere it is at least 0.3 m
  above it. A loader may therefore draw one big horizontal plane at `level_m` and let the terrain
  hide the rest.
- `surface` (optional) is a ribbon mesh that follows the river, a little wider than the channel,
  modelled at y = 0: place it at `(0, level_m, 0)`, no rotation, no scale. `TEXCOORD_0.x` runs
  0 -> 1 from the left bank to the right bank looking downstream; `TEXCOORD_0.y` is the distance
  along the river in metres divided by 4 (so a texture repeats every 4 m and scrolling `v` moves
  it downstream).
- Water depth at a point = `level_m - terrain height`. A water shader can get it by sampling the
  height data as a texture; no depth buffer trick is needed.

## 6. `models`

A dictionary keyed by model id. An id is lower-case `snake_case`.

```jsonc
"models": {
  "tree_oak_a": {
    "category": "tree",                    // tree | rock | bush | groundcover | prop
    "file": "models/tree_oak.glb",         // several ids may share one file
    "lods": [                              // nearest first, at least one; numbers are measured from the file
      { "node": "tree_oak_a_lod0", "triangles": 4612, "materials": ["bark_oak", "leaves_oak"] },
      { "node": "tree_oak_a_lod1", "triangles": 516,  "materials": ["leaves_oak"] }
    ],
    "lod_distances_m": [32.0],             // lods[k] is used up to lod_distances_m[k]; length = lods - 1
    "cull_distance_m": null,               // hide beyond this distance; null = never
    "bounds": { "radius_m": 5.35, "height_m": 11.24, "min_y_m": -0.25 },   // measured, at scale 1: farthest vertex
                                           // from the Y axis, highest and lowest vertex, over all LODs
    "colliders": [                         // model space, at scale 1; may be empty
      { "type": "cylinder", "center": [0, 2.0, 0], "radius": 0.34, "height": 4.0 }
    ],
    "wind": "tree",                        // tree | plant | none, see 6.3
    "cast_shadow": true
    // "planned": true appears only when the model file was missing at build time: the numbers are then targets, not measurements
  }
}
```

### 6.1 Files and nodes

- A `.glb` holds several models as **named top-level nodes** at the origin, so they can share
  textures. Take the node called `lods[k].node`; ignore the others.
- Godot: `load(file).instantiate().find_child(node)` is a `MeshInstance3D`; its `mesh` has one
  surface per material and goes straight into a `MultiMesh`.
- Three.js: `gltf.scene.getObjectByName(node)` is a `Mesh` when the model has one material and a
  **`Group` of meshes (named `<node>_1`, `<node>_2`) when it has two**. Make one `InstancedMesh`
  per child mesh. Tell bark from leaves by `material.name`, not by the suffix.
- In this kit only the near trees (`tree_*_lod0`) have two materials (bark + foliage). Far trees
  (`tree_*_lod1`) and every plant, rock and prop have one, so each is one draw call per batch.
  `lods[k].materials` lists them. Iterate over surfaces / children; never index them.
- Model origin is on the ground at the centre of the base (trunk centre for trees). +Y up.
  Models are built to be sunk slightly: the mesh continues 0.15 to 0.3 m below the origin so that
  slopes do not expose the underside.
- If `file` is missing or fails to load, draw a placeholder from `category` and `bounds`
  (tree: cylinder + cone or sphere; rock: sphere; others: nothing) and keep the colliders.

### 6.2 Materials in the models

| Material name starts with | glTF settings | Meaning |
|---|---|---|
| `bark`, `rock`, `wood`, `stone` | opaque, single-sided | Solid surfaces. Albedo + normal map |
| `leaves`, `needles`, `plant`, `grass` | `alphaMode: MASK`, `alphaCutoff: 0.5`, `doubleSided: true` | Cut-out foliage. Never `BLEND`, so no sorting is needed. Enable alpha-to-coverage if you use MSAA |

- `COLOR_0` (vertex colour), when present, is baked ambient occlusion and colour variation. glTF
  says it multiplies the base colour, and both engines do that by default (Godot sets
  `vertex_color_use_as_albedo`, Three.js sets `vertexColors`; measured). Keep that behaviour in
  custom shaders.
- Foliage normals point outward from the crown (grass: upward), not along the card, so leaves
  shade softly. Do not recompute normals. **Both engines turn the normal round on back faces of
  double-sided materials; undo that for foliage** (Godot shader: `NORMAL = FRONT_FACING ? NORMAL :
  -NORMAL;`, Three.js: patch `normal_fragment_begin`), or half of the grass and the back of every
  leaf card go dark (measured in Godot).
- Roughness in the files: foliage 0.9, plants and grass 0.95 (equal to the ground, otherwise tufts
  go pale against the sun), rock 0.88, wood 0.87.
- The foliage atlases use a CLAMP sampler. Turn on anisotropic filtering for them; cards seen at a
  flat angle smear without it.
- Vertex colours carry much of the look of rocks and timber (moss, worn edges, plank tints, down
  to 0.24 in one channel). A material that drops `COLOR_0` changes them a lot.

### 6.3 Wind data

Wind animation is done by each engine's vertex shader. The models carry weights in the second UV
set (`TEXCOORD_1`; Godot `UV2`, Three.js attribute `uv1`). Both engines ignore it by default, so
models look right with stock materials.

| Channel | Meaning |
|---|---|
| `TEXCOORD_1.x` | **Bend**, 0 to 1: how far the vertex moves when the whole plant sways. 0 at the ground, rising with height and with distance from the trunk |
| `TEXCOORD_1.y` | **Flutter**, 0 to 1: small fast motion of leaves and blade tips. 0 on bark and wood |

`wind` in the model entry says which motion fits: `tree` (slow sway, strong flutter), `plant`
(bushes, ferns, grass: sway of the whole thing, light flutter), `none`. Reference vertex code
(world space, per instance; `seed` = any hash of the instance position):

```
phase   = dot(instance_origin.xz, vec2(0.13, 0.17)) + seed
sway    = sin(time * 1.1 + phase) * 0.6 + sin(time * 2.3 + phase * 1.7) * 0.4
flutter = sin(time * 7.0 + dot(world_pos, vec3(3.1, 2.3, 2.7)))
world_pos.xz += wind_dir.xz * (sway * bend * bend * sway_amount)        // 0.25 m trees, 0.08 m plants
world_pos    += normal * (flutter * flutter_w * flutter_amount)          // 0.03 m
```

`environment.wind` (section 9) gives direction and strength.

### 6.4 Colliders

Simple shapes in model space, to be scaled by the instance scale and rotated by its yaw.

| `type` | Fields | Notes |
|---|---|---|
| `cylinder` | `center [x,y,z]`, `radius`, `height` | Axis along Y. Trunks, stumps, boulders. A first-person controller without a physics engine can treat it as a circle in XZ |
| `box` | `center [x,y,z]`, `size [x,y,z]`, optional `yaw` | Bridge deck and rails, logs. A box whose top is walkable has `"walkable": true` |

Bushes and ground cover have no colliders.

## 7. `instances`

```jsonc
"instances": [
  { "model": "tree_oak_a", "count": 2, "data": [ 12.5, 1.204, -30.25, 3.927, 1.08,   -4.0, 0.911, 7.5, 0.35, 0.94 ] },
  { "model": "rock_a",     "count": 1, "data": [ ... ] }
]
```

### 7.1 Layout

- One entry per model id. `data` is a flat array of `count * 5` numbers:
  **`x, y, z, yaw, scale`** per instance.
- `y` is where the model origin goes. Use it as given; do not re-sample the terrain. It equals
  the ground height at `(x, z)` (section 4.1) for everything except the bridge, whose origin is
  on top of its deck, above the water.
- Transform = translate(x, y, z) * rotateY(yaw) * scale(scale, scale, scale).
- Order within an entry is stable for a given seed and is sorted by chunk (7.2), then by x.

### 7.2 Chunks and levels of detail

Hundreds of trees and thousands of grass tufts are expected (the kit's `MANIFEST.md` states the
budget). Neither engine culls single instances of a `MultiMesh` / `InstancedMesh`, so group them:

- Chunk index of an instance: `cx = floor((x + size_m/2) / chunk_size_m)`, same for z.
- Make one MultiMesh / InstancedMesh per (model, LOD, chunk). Show LOD k of a chunk while the
  distance from the camera to the chunk centre is within its range; hide the chunk beyond
  `cull_distance_m`. Godot can do this with `visibility_range_begin/end` on each
  `MultiMeshInstance3D`.
- Ground cover (`category: groundcover`) is the bulk of the instances and has a
  `cull_distance_m`; do not give it shadows.

## 8. `gameplay`

```jsonc
"gameplay": {
  "spawn":   { "position": [x, y, z], "yaw": 3.14159 },          // y = ground height; facing = (sin yaw, 0, cos yaw)
  "targets": [ { "position": [x, y, z], "yaw": 0.0, "visible_from_spawn": true }, ... ],   // stand a target here, facing yaw
  "max_wade_depth_m": 0.4,          // suggestion: block the player where the water is deeper
  "landmarks": [ { "name": "bridge", "type": "bridge", "position": [x, y, z], "radius_m": 6.0 },
                 { "name": "ford",   "type": "ford",   "position": [x, y, z], "radius_m": 5.0 },
                 { "name": "clearing_spawn", "type": "clearing", "position": [x, y, z], "radius_m": 12.0 } ],
  "paths":   [ { "name": "main", "width_m": 1.6, "points": [[x, z], ...] } ]   // trails; already painted in the splat map and kept free of objects
}
```

The river can be crossed at every landmark of type `bridge` (walk on the bridge's box colliders)
and `ford` (water at most 0.25 m deep).

Targets: every target has at least 1 m of room to the nearest trunk, rock, bush or log and stands
on ground no steeper than 15 degrees. Those with `"visible_from_spawn": true` (four in this map,
about 20, 26, 38 and 57 m away) can be seen from the spawn point itself within 45 degrees of the
spawn direction, face it, and have a lane kept free of trunks, pine boughs, bushes, reeds and tall
grass. The others face a spot on a trail and are found by walking. A plate of fixed size gets small
beyond about 30 m; enlarging far targets is the game's choice.

## 9. `environment`

```jsonc
"environment": {
  "sun": {
    "direction": [0.42, 0.67, 0.61],   // unit vector from the scene TOWARDS the sun
    "color": "#fff1d6",
    "intensity": 1.0                   // relative; 1.0 = the look the previews were made with
  },
  "ambient": { "sky_color": "#9db8d6", "ground_color": "#4a5a3a", "intensity": 0.5 },   // hemisphere fill
  "sky": {
    "zenith_color": "#3f78c8", "horizon_color": "#bcd6ea", "ground_color": "#3c4a34",
    "texture": "textures/sky_equirect.jpg",   // optional 2:1 panorama with clouds and no sun disc
    "sun_disc_deg": 1.2
  },
  "fog": { "color": "#b9cfdc", "density": 0.0065, "start_m": 35.0, "end_m": 260.0 },  // see the fog formula below
  "wind": { "direction": [0.8, 0.0, 0.6], "strength": 1.0 },                           // direction the wind blows TOWARDS, unit, y = 0
  "exposure": 1.0,
  "tonemap": "filmic"                // suggestion: ACES or filmic in both engines
}
```

- **Fog formula:** the share of fog colour at distance `d` metres is `1 - exp(-density * d)`
  (plain exponential, as in Godot's `fog_density` and in the kit's Blender previews). With 0.0065
  that is 28 % at 50 m and 48 % at 100 m. **Three.js `FogExp2` is a different formula** (it squares
  the exponent): do not pass `density` to it; write the factor yourself. `start_m` / `end_m` are
  an alternative for engines that only have linear fog; use one or the other.
- To aim a directional light: its rays travel along `-sun.direction`. Godot: place the light at
  the origin and `look_at(-direction)`. Three.js: `light.position.copy(direction).multiplyScalar(100)`
  with the target at the origin.
- Sky panorama direction convention: the image centre faces north (-Z), east (+X) is at 3/4 of the
  width, up is the top row: `u = 0.5 + atan2(d.x, -d.z) / (2 PI)`, `v = 0.5 - asin(d.y) / PI`.
  How each engine's built-in panorama maps relative to this is recorded in `MANIFEST.md` once
  measured; the clouds have no strong direction, so a wrong yaw is harmless but a mirrored sky is
  not if you add a sun disc from the texture.

## 10. `views`

```jsonc
"views": [ { "name": "spawn_eye", "position": [x, y, z], "target": [x, y, z], "fov_deg": 70.0 }, ... ]
```

Named camera shots (vertical field of view, 16:9) for automated screenshots. The kit's own
previews use them, so a Godot or Three.js screenshot from the same view can be compared with the
reference picture `tools/forest-kit/previews/level_view_<name>.jpg`.

## 11. Minimal loader outline

```
map = parse(map.json)
heights = read uint16 grid -> metres
terrain mesh: (samples-1)^2 cells, or per chunk; uv = world position (see 4.2, 4.3)
terrain material: blend 4 layers by splat weights, multiply tint
water: plane or ribbon at water.level_m
for entry in map.instances:
    model = map.models[entry.model]; mesh = node of model.lods[0] from model.file, or a placeholder
    group the entry's instances by chunk -> one instanced batch per chunk and LOD
    add model.colliders for each instance (trees, rocks, props)
sun, ambient, sky, fog from map.environment
player at map.gameplay.spawn; clamp to world.playable_min/max
```

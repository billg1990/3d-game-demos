/**
 * Demo 03 contracts: the types every module agrees on.
 *
 * This file contains TYPES ONLY (no runtime code), so any module may import it, including the pure
 * simulation code under `src/sim` that must run in Node without a DOM.
 *
 * Rules:
 *  - Never rename or remove anything here without the domain manager's agreement.
 *  - Additive changes (new optional fields, new event names) are allowed; mark them with a comment
 *    saying which brief added them and list them in your report.
 *
 * Conventions used everywhere in this demo:
 *  - Right-handed, +Y up, metres, seconds, radians.
 *  - The level is a square centred on the origin: x and z run from -size/2 to +size/2.
 *  - "Yaw" is a rotation about +Y, counter-clockwise seen from above; it is exactly three.js
 *    `object.rotation.y`.
 *  - The camera uses Euler order 'YXZ': `camera.rotation.set(pitch, yaw, 0)`. With yaw = 0 and
 *    pitch = 0 it looks along -Z. Positive pitch looks up. The player's horizontal forward vector
 *    is (-sin(yaw), 0, -cos(yaw)) and the right vector is (cos(yaw), 0, -sin(yaw)).
 *  - glTF models keep the glTF convention: asset front faces +Z, so a thing with FACING yaw `a`
 *    faces (sin(a), 0, cos(a)). The forest map stores facing yaws. A camera that should look
 *    along a facing yaw `a` has camera yaw `a + PI`. Field comments say which kind a yaw is.
 *  - The rifle is modelled with its barrel along -Z so it can be parented to the camera with
 *    identity rotation.
 *  - North is -Z, east is +X.
 *  - Colours are linear-sRGB triples in 0..1 unless a comment says otherwise.
 */

import type { PerspectiveCamera, Scene, Texture, WebGLRenderer } from 'three';
import type { GLTF } from 'three/addons/loaders/GLTFLoader.js';

/* ------------------------------------------------------------------------------------------ */
/* Basic value types                                                                          */
/* ------------------------------------------------------------------------------------------ */

export interface Vec3Like {
  x: number;
  y: number;
  z: number;
}

/** Linear RGB, each 0..1. */
export type Rgb = readonly [number, number, number];

/** What a surface is made of. Drives impact effects, decals and synthesized sounds. */
export type SurfaceKind = 'grass' | 'dirt' | 'rock' | 'sand' | 'wood' | 'foliage' | 'water' | 'metal';

/** A camera pose: eye position plus look angles. */
export interface CameraPose {
  x: number;
  y: number;
  z: number;
  yaw: number;
  pitch: number;
}

/** Deterministic random numbers. All gameplay randomness goes through one of these. */
export interface Rng {
  /** Uniform in [0, 1). */
  next(): number;
  /** Uniform in [min, max). */
  range(min: number, max: number): number;
  /** A new independent stream derived from this one and a label. */
  fork(label: string): Rng;
}

/* ------------------------------------------------------------------------------------------ */
/* Level data: produced by src/level, consumed by everything else.                            */
/* It is the forest kit's map.json (shared/forest-kit/map.schema.md, version 1) after loading: */
/* same content, camelCase names, colours converted from "#rrggbb" sRGB to linear, binary      */
/* files decoded, URLs made asset-relative. Only src/level knows the JSON layout.              */
/* ------------------------------------------------------------------------------------------ */

export interface WorldBounds {
  /** Side length of the square level in metres. */
  readonly size: number;
  /** The player is kept inside this rectangle (x and z). */
  readonly playableMin: { readonly x: number; readonly z: number };
  readonly playableMax: { readonly x: number; readonly z: number };
  /** Suggested cell size for grouping instances, metres. */
  readonly chunkSize: number;
}

export interface Heightfield {
  /** Side length of the square level in metres. */
  readonly size: number;
  /** Samples per side (for example 401). Sample (ix, iz) is at
   *  x = -size/2 + ix * size / (resolution - 1), z = -size/2 + iz * size / (resolution - 1).
   *  Row 0 is the north edge (z = -size/2), column 0 the west edge (x = -size/2). */
  readonly resolution: number;
  /** Heights in metres, row-major: data[iz * resolution + ix]. */
  readonly data: Float32Array;
  readonly minHeight: number;
  readonly maxHeight: number;
}

/** Ground-cover weights on the CPU, used to answer "what am I standing on".
 *  Channel k (0 = R, 1 = G, 2 = B) weights `TerrainDef.channelLayers[k]`; the base layer gets
 *  the rest: 1 - (R + G + B) / 255. */
export interface SplatMap {
  readonly width: number;
  readonly height: number;
  /** Bytes per pixel in `data`: 3 (RGB) or 4 (RGBA, alpha unused). */
  readonly stride: 3 | 4;
  /** Row-major, same orientation as the heightfield (column -> +X, row -> +Z). */
  readonly data: Uint8Array;
}

export interface GroundLayer {
  /** Layer name from the map ('grass', 'dirt', 'rock', 'sand'). */
  readonly name: string;
  readonly surface: SurfaceKind;
  /** Asset-relative URL of a tiling sRGB albedo texture, or null to use `color`. */
  readonly albedoUrl: string | null;
  /** Asset-relative URL of a tiling tangent-space normal map (OpenGL convention), or null. */
  readonly normalUrl: string | null;
  /** Colour used when the albedo texture is missing (linear). */
  readonly color: Rgb;
  /** World metres covered by one repeat of the textures. */
  readonly tileSize: number;
  readonly roughness: number;
}

export interface TerrainDef {
  readonly splat: SplatMap | null;
  /** Asset-relative URL of the splat image (to use as a texture), or null. */
  readonly splatUrl: string | null;
  /** Asset-relative URL of the optional low-frequency tint image (sRGB), or null. */
  readonly tintUrl: string | null;
  readonly baseLayer: GroundLayer;
  /** Layers weighted by splat channels R, G, B. */
  readonly channelLayers: readonly [GroundLayer, GroundLayer, GroundLayer];
}

export interface WaterDef {
  /** World Y of the flat water surface. Water exists wherever the terrain is below this level. */
  readonly level: number;
  /** Optional ribbon mesh that follows the river (see the schema, section 5), or null. */
  readonly surfaceMesh: { readonly url: string; readonly node: string } | null;
  /** Centreline of the river, upstream to downstream. May be empty. */
  readonly riverPath: ReadonlyArray<{ readonly x: number; readonly z: number; readonly halfWidth: number }>;
  readonly maxDepth: number;
  /** Flow speed in m/s along the path (visual only). */
  readonly flowSpeed: number;
  readonly shallowColor: Rgb;
  readonly deepColor: Rgb;
  /** Depth in metres at which the deep colour is reached. */
  readonly depthFade: number;
  readonly opacityShallow: number;
  readonly opacityDeep: number;
  readonly roughness: number;
  readonly foamColor: Rgb;
  readonly foamShoreWidth: number;
  readonly waveHeight: number;
  readonly waveLength: number;
}

export interface SunDef {
  /** Unit vector pointing from the scene towards the sun. */
  readonly direction: Vec3Like;
  readonly color: Rgb;
  /** Relative intensity from the map: 1.0 is the intended look. The world scales it to a
   *  three.js light intensity. */
  readonly intensity: number;
}

export interface AmbientDef {
  readonly skyColor: Rgb;
  readonly groundColor: Rgb;
  /** Relative intensity from the map. */
  readonly intensity: number;
}

export interface FogDef {
  readonly color: Rgb;
  /** Exponential fog density from the map. 0 disables fog. */
  readonly density: number;
  /** Linear-fog alternative from the map, metres. */
  readonly start: number;
  readonly end: number;
}

export interface SkyDef {
  readonly zenithColor: Rgb;
  readonly horizonColor: Rgb;
  readonly groundColor: Rgb;
  /** Asset-relative URL of an optional 2:1 panorama without a sun disc, or null.
   *  Direction convention: u = 0.5 + atan2(d.x, -d.z) / (2 PI), v = 0.5 - asin(d.y) / PI. */
  readonly textureUrl: string | null;
  /** Angular diameter of the sun disc to draw, degrees. */
  readonly sunDiscDeg: number;
}

export interface WindDef {
  /** Unit direction the wind blows towards, in the ground plane. */
  readonly direction: { readonly x: number; readonly z: number };
  readonly strength: number;
}

/** Collision hint of a model, in the model's own space at scale 1. To place it in the world,
 *  scale by the instance scale, rotate by the instance yaw, add the instance position. */
export type ModelCollider =
  | {
      readonly type: 'cylinder';
      /** Centre of the cylinder (mid-height); its axis is +Y. */
      readonly center: readonly [number, number, number];
      readonly radius: number;
      readonly height: number;
    }
  | {
      readonly type: 'box';
      readonly center: readonly [number, number, number];
      /** Full size along the box's own X, Y, Z. */
      readonly size: readonly [number, number, number];
      /** Extra rotation about +Y in model space. */
      readonly yaw: number;
      /** True when the top is meant to be walked on (bridge deck, log). */
      readonly walkable: boolean;
    };

export type ModelCategory = 'tree' | 'rock' | 'bush' | 'groundcover' | 'prop';

export interface ModelLod {
  /** Name of the top-level node inside the .glb. */
  readonly node: string;
  readonly triangles: number;
}

export interface ModelDef {
  readonly id: string;
  readonly category: ModelCategory;
  /** Asset-relative URL of the .glb (several models may share one file), or null when there is
   *  no file; the world then draws a simple generated mesh from `category` and `bounds`. */
  readonly url: string | null;
  /** Nearest first, at least one entry. */
  readonly lods: readonly ModelLod[];
  /** lods[k] is used up to lodDistances[k] metres; length is lods.length - 1. */
  readonly lodDistances: readonly number[];
  /** Hidden beyond this distance in metres; null means never hidden. */
  readonly cullDistance: number | null;
  /** Size at scale 1, around the model origin (on the ground, centre of the base). */
  readonly bounds: { readonly radius: number; readonly height: number };
  readonly colliders: readonly ModelCollider[];
  /** Which wind motion fits; weights are in the model's second UV set (x = bend, y = flutter). */
  readonly wind: 'tree' | 'plant' | 'none';
  readonly castShadow: boolean;
  /** What bullets and feet hit on this model's colliders (derived from the category). */
  readonly surface: SurfaceKind;
}

/** All instances of one model. */
export interface InstanceGroup {
  readonly model: string;
  readonly count: number;
  /** Five numbers per instance: x, y, z, yaw, uniform scale. */
  readonly data: Float32Array;
}

export interface SpawnDef {
  /** Feet position. */
  readonly position: Vec3Like;
  /** CAMERA yaw (see the conventions at the top of this file). The loader has already converted
   *  the map's facing yaw: camera yaw = map yaw + PI. */
  readonly yaw: number;
}

export interface TargetDef {
  /** Generated by the loader: 'target_0', 'target_1', ... */
  readonly id: string;
  /** Position of the target's base on the ground. */
  readonly position: Vec3Like;
  /** FACING yaw as in the map: the target's face points along (sin(yaw), 0, cos(yaw)). */
  readonly yaw: number;
}

export interface Landmark {
  readonly name: string;
  /** 'bridge', 'ford', 'clearing', ... */
  readonly type: string;
  readonly position: Vec3Like;
  readonly radius: number;
}

export interface TrailPath {
  readonly name: string;
  readonly width: number;
  readonly points: ReadonlyArray<{ readonly x: number; readonly z: number }>;
}

/** A named camera shot from the map, used for automated screenshots. */
export interface LevelView {
  readonly name: string;
  readonly position: Vec3Like;
  readonly target: Vec3Like;
  /** Vertical field of view in degrees (16:9). */
  readonly fovDeg: number;
}

export interface LevelData {
  readonly name: string;
  /** 'kit' when loaded from assets/forest/map.json, 'builtin' for the generated fallback level. */
  readonly source: 'kit' | 'builtin';
  readonly bounds: WorldBounds;
  readonly heightfield: Heightfield;
  readonly terrain: TerrainDef;
  readonly water: WaterDef | null;
  readonly models: Readonly<Record<string, ModelDef>>;
  readonly instances: readonly InstanceGroup[];
  readonly spawn: SpawnDef;
  readonly targets: readonly TargetDef[];
  /** The map's suggestion for the deepest water a player should wade through, metres. */
  readonly maxWadeDepth: number;
  readonly landmarks: readonly Landmark[];
  readonly paths: readonly TrailPath[];
  readonly sun: SunDef;
  readonly ambient: AmbientDef;
  readonly sky: SkyDef;
  readonly fog: FogDef;
  readonly wind: WindDef;
  readonly exposure: number;
  readonly views: readonly LevelView[];
}

/* ------------------------------------------------------------------------------------------ */
/* Simulation: implemented by src/sim (pure, deterministic, no DOM, no rendering)             */
/* ------------------------------------------------------------------------------------------ */

/** A solid, static obstacle in world space. The tops of all colliders are solid: a player who
 *  lands on one stands on it. */
export type StaticCollider =
  | {
      readonly shape: 'cylinder';
      readonly x: number;
      readonly z: number;
      /** Bottom and top of the cylinder (world Y). */
      readonly y0: number;
      readonly y1: number;
      readonly radius: number;
      readonly surface: SurfaceKind;
      /** True: the player steps up onto the top without jumping when it is within step height. */
      readonly walkable: boolean;
    }
  | {
      readonly shape: 'box';
      /** Centre. */
      readonly x: number;
      readonly y: number;
      readonly z: number;
      /** Half extents along the box's own X, Y, Z axes. */
      readonly hx: number;
      readonly hy: number;
      readonly hz: number;
      /** Rotation about +Y. */
      readonly yaw: number;
      readonly surface: SurfaceKind;
      readonly walkable: boolean;
    };

export interface RayHit {
  /** Distance from the ray origin in metres. */
  distance: number;
  point: Vec3Like;
  /** Unit surface normal at the hit, facing the ray origin. */
  normal: Vec3Like;
  surface: SurfaceKind;
  kind: 'terrain' | 'collider' | 'water';
  /** Index into `CollisionWorld.colliders`, or -1. */
  colliderIndex: number;
}

export interface RaycastOptions {
  /** When true the water surface stops the ray (kind 'water'). Default false: the ray passes
   *  through the water surface and hits the river bed. */
  stopAtWater?: boolean;
}

/** Everything the player and bullets can touch that never moves. */
export interface CollisionWorld {
  readonly heightfield: Heightfield;
  /** World Y of the water surface, or null when the level has no water. */
  readonly waterLevel: number | null;
  /** The player is kept inside the playable rectangle of these bounds. */
  readonly bounds: WorldBounds;
  readonly colliders: readonly StaticCollider[];
  /** Terrain height (bilinear), clamped at the level edges. */
  heightAt(x: number, z: number): number;
  /** Unit terrain normal, written to `out` and returned. */
  normalAt(x: number, z: number, out: Vec3Like): Vec3Like;
  /** Surface kind of the dominant ground layer at this point. */
  surfaceAt(x: number, z: number): SurfaceKind;
  /** Depth of water above the terrain at this point; 0 on dry land. */
  waterDepthAt(x: number, z: number): number;
  /** Adds a collider after construction (targets, props placed by the game). Returns its index. */
  addCollider(collider: StaticCollider): number;
  /** Indices of colliders whose X/Z footprint may overlap the circle. Appends to `out`. */
  queryCircle(x: number, z: number, radius: number, out: number[]): number[];
  /** Nearest hit along the ray against terrain and colliders, or null. `direction` must be unit. */
  raycast(
    origin: Vec3Like,
    direction: Vec3Like,
    maxDistance: number,
    options?: RaycastOptions,
  ): RayHit | null;
}

/** What the player wants to do during one fixed step. */
export interface PlayerInput {
  /** Strafe: -1 = left, +1 = right. */
  moveX: number;
  /** -1 = backward, +1 = forward. */
  moveZ: number;
  sprint: boolean;
  /** True while the jump key is held. */
  jump: boolean;
  /** Absolute look angles for this step. */
  yaw: number;
  pitch: number;
}

export interface PlayerState {
  /** Feet position. */
  position: Vec3Like;
  velocity: Vec3Like;
  yaw: number;
  pitch: number;
  grounded: boolean;
  sprinting: boolean;
  /** Current eye height above the feet (it dips briefly on landing). */
  eyeHeight: number;
  /** Horizontal speed in m/s. */
  speed: number;
  /** Water depth at the feet in metres (0 on dry land). */
  waterDepth: number;
  /** Advances by 1 for every stride while walking on the ground; used for head bob and steps. */
  stepPhase: number;
  /** Seconds since the feet last touched the ground. */
  airTime: number;
}

export type PlayerEvent =
  | { type: 'jump' }
  /** `surface`: what the feet came down on (the river bed under water).  // added by brief 08 */
  | { type: 'land'; speed: number; surface?: SurfaceKind }
  | { type: 'footstep'; surface: SurfaceKind; wading: boolean; foot: 0 | 1 };

/** Timings and capacities of the weapon logic. Built from the rifle manifest plus game tuning. */
export interface WeaponTimings {
  readonly magazineSize: number;
  /** Seconds between shots while the trigger is held. */
  readonly fireInterval: number;
  /** True: holding fire keeps shooting. False: one shot per trigger pull. */
  readonly automatic: boolean;
  /** Seconds from the start of the reload at which each event happens. */
  readonly reloadMagOut: number;
  readonly reloadMagIn: number;
  readonly reloadCharge: number;
  /** Time at which the reload is complete and the weapon can fire again (the manifest's
   *  `ready` event). */
  readonly reloadDuration: number;
}

export interface WeaponInput {
  /** True while the fire button is held. */
  fire: boolean;
  /** True while the reload key is held. */
  reload: boolean;
  /** True while aiming down sights. */
  ads: boolean;
}

export type WeaponPhase = 'ready' | 'reloading';

export type ReloadStage = 'start' | 'mag_out' | 'mag_in' | 'charge' | 'ready';

export interface WeaponState {
  phase: WeaponPhase;
  /** Rounds in the magazine (a chambered round is not modelled separately). */
  ammo: number;
  /** Seconds since the current phase began. */
  phaseTime: number;
  /** Seconds until the next shot is allowed. */
  cooldown: number;
  /** Last reload stage reached during the current reload, or null. */
  reloadStage: ReloadStage | null;
  /** View kick from recoil that is still being recovered, in radians (pitch up is positive). */
  recoilPitch: number;
  recoilYaw: number;
  /** Consecutive shots in the current burst; resets when the trigger is released. */
  burst: number;
  /** Total shots fired since the weapon was created. */
  shotsFired: number;
}

export type WeaponEvent =
  | {
      type: 'shot';
      /** Aim error of this shot in radians, to be added to the camera's look angles. */
      spreadYaw: number;
      spreadPitch: number;
      /** Rounds left after this shot. */
      ammo: number;
    }
  | { type: 'dry_fire' }
  | { type: 'reload'; stage: ReloadStage; ammo: number };

/* ------------------------------------------------------------------------------------------ */
/* Rifle manifest: normalised form of public/assets/weapons/rifle.meta.json                   */
/* ------------------------------------------------------------------------------------------ */

export interface WeaponManifest {
  /** Asset-relative URL of the model, or null to use the generated placeholder rifle. */
  readonly modelUrl: string | null;
  /** Node names inside the model. `root` is static and is what the game positions; `body` is
   *  its child and carries the whole-weapon motion baked into the clips (recoil, reload tilt);
   *  the moving parts and the empties are children of `body`. */
  readonly nodes: {
    readonly root: string;
    readonly body: string;
    readonly magazine: string;
    readonly bolt: string;
    readonly chargingHandle: string;
    readonly trigger: string;
    /** Empty at the muzzle crown on the bore axis; the bore runs along its -Z. */
    readonly muzzle: string;
    /** Empty at the ejection port. */
    readonly eject: string;
    /** Empty on the sight line: where the camera sits when aiming down the sights. */
    readonly aim: string;
  };
  readonly clips: {
    readonly idle: string;
    readonly fire: string;
    readonly reload: string;
  };
  /** Rounds per magazine. The rifle's metadata does not state it; the game's tuning does. */
  readonly magazineCapacity: number;
  /** Clip lengths in seconds. The `fire` clip is longer than the gap between shots: restart it
   *  on every shot. */
  readonly clipDurations: {
    readonly idle: number;
    readonly fire: number;
    readonly reload: number;
  };
  /** Event times in seconds from the start of the `fire` clip. */
  readonly fireEvents: {
    readonly shot: number;
    readonly eject: number;
  };
  /** Event times in seconds from the start of the `reload` clip. The weapon can fire again
   *  at `ready`, which may be a little before the clip ends. */
  readonly reloadEvents: {
    readonly magOut: number;
    readonly magIn: number;
    readonly charge: number;
    readonly ready: number;
  };
  /** True while the art team's file is still a grey-box stand-in (or ours, generated in code). */
  readonly placeholder: boolean;
  /** Unit direction in which spent casings leave, in the rifle root's space (+X right, +Y up,
   *  -Z forward). */
  readonly ejectDirection: readonly [number, number, number];
  /** How the rifle root sits relative to the view-model camera when held at the hip. */
  readonly view: {
    readonly hipPosition: readonly [number, number, number];
    /** XYZ Euler angles in degrees. */
    readonly hipRotationDeg: readonly [number, number, number];
    /** Vertical field of view of the view-model camera in degrees. */
    readonly fovDeg: number;
    /** Near clip plane of the view-model camera, metres. */
    readonly near: number;
  };
}

/* ------------------------------------------------------------------------------------------ */
/* Application shell: implemented by src/app and src/input                                    */
/* ------------------------------------------------------------------------------------------ */

export type QualityName = 'low' | 'medium' | 'high';

/** What one quality level means. Every system reads the numbers it needs from here. */
export interface QualityProfile {
  readonly name: QualityName;
  /** Upper limit for the renderer pixel ratio (the device's ratio is used when lower). */
  readonly maxPixelRatio: number;
  /** Upper limit for the number of pixels drawn; the ratio is lowered until the picture fits, but never
   *  below 0.5.  // added by brief 08 */
  readonly maxPixels: number;
  /** Shadow map side in pixels; 0 disables shadows. */
  readonly shadowMapSize: number;
  /** Radius around the camera covered by the shadow map, metres. */
  readonly shadowDistance: number;
  /** 0..1 fraction of grass instances drawn. */
  readonly grassDensity: number;
  /** Grass is not drawn beyond this distance, metres. */
  readonly grassDistance: number;
  /** Trees, rocks and bushes are not drawn beyond this distance, metres. */
  readonly vegetationDistance: number;
  /** Multisample antialiasing. */
  readonly antialias: boolean;
  /** How the world's surfaces are shaded. 'full': normal maps, PBR ground and stone. 'simple': one colour
   *  read per ground layer and matte lighting, for weak graphics chips.  // added by brief 07 */
  readonly surfaceDetail: 'simple' | 'full';
  /** Anisotropic filtering of the world's textures (1 = off).  // added by brief 07 */
  readonly textureAnisotropy: number;
  /** Upper limits for pooled effects. */
  readonly maxDecals: number;
  readonly maxParticles: number;
}

export interface Settings {
  quality: QualityName;
  /** Mouse-look sensitivity in radians per CSS pixel of movement. */
  sensitivity: number;
  invertY: boolean;
  /** Vertical field of view of the world camera in degrees. */
  fovDeg: number;
  /** Master volume 0..1. */
  volume: number;
  /** Sound off without losing the volume setting.  // added by the manager for round 2 */
  muted: boolean;
  /** Camera movement of the body: head bob, strafe lean, landing nod.  // added by brief 04 */
  headBob: boolean;
  showDebug: boolean;
}

export interface SettingsStore {
  get(): Readonly<Settings>;
  set(patch: Partial<Settings>): void;
  /** Calls `listener` after every change. Returns a function that stops the subscription. */
  subscribe(listener: (settings: Readonly<Settings>, changed: Partial<Settings>) => void): () => void;
  /** The profile of the current quality level. */
  profile(): QualityProfile;
}

/** Things the player can do. Keys and buttons are mapped to these in src/input. */
export type InputAction =
  | 'forward'
  | 'back'
  | 'left'
  | 'right'
  | 'sprint'
  | 'jump'
  | 'fire'
  | 'ads'
  | 'reload'
  // added by the manager for round 2: F, B and M
  | 'inspect'
  | 'fireMode'
  | 'toggleMute'
  | 'toggleDebug'
  | 'cycleQuality';

export interface InputState {
  /** True while the pointer is locked to the canvas (or the test hook pretends it is). */
  readonly pointerLocked: boolean;
  /** True while the action's key or button is held. Always false unless the game is 'playing'. */
  isDown(action: InputAction): boolean;
  /** True when the action went down since the last call to `endTick()`. */
  wasPressed(action: InputAction): boolean;
  /** Returns the mouse movement accumulated since the last call, in CSS pixels, and clears it.
   *  Outliers (the occasional huge jump some browsers report) are already removed. */
  consumeLook(out: { dx: number; dy: number }): { dx: number; dy: number };
  /** Called by the game loop after each fixed step; clears the `wasPressed` edges. */
  endTick(): void;
  /** Holds or releases an action from code (test hook, on-screen controls later). */
  setVirtual(action: InputAction, down: boolean): void;
  /** Adds look movement from code, as if the mouse had moved. */
  addVirtualLook(dx: number, dy: number): void;
}

export type GameStateName = 'loading' | 'ready' | 'playing' | 'paused' | 'error';

/** Events on the game's bus. Keys are event names, values are payloads. */
export interface GameEvents {
  state: { from: GameStateName; to: GameStateName };
  resize: { width: number; height: number; pixelRatio: number };
  settings: { settings: Readonly<Settings>; changed: Partial<Settings> };
  'player:jump': Record<string, never>;
  /** `surface`: what the feet came down on (absent when the emitter does not know).  // manager, round 3 */
  'player:land': { speed: number; surface?: SurfaceKind };
  'player:footstep': { surface: SurfaceKind; wading: boolean; foot: 0 | 1 };
  /** A shot left the barrel. `hit` is what it struck, if anything (targets included: then
   *  `targetId` is set and `hit.kind` is 'collider' with `hit.surface` 'metal' or 'wood'). */
  'weapon:shot': {
    origin: Vec3Like;
    direction: Vec3Like;
    hit: RayHit | null;
    /** Set when the shot struck a target instead of the static world. */
    targetId: string | null;
    ammo: number;
  };
  'weapon:dryfire': Record<string, never>;
  /** `cues`: names of all events of the reload clip in this rifle's file, so that a listener knows at
   *  'charge' whether a 'bolt_home' of its own will follow.  // added by brief 09 */
  'weapon:reload': { stage: ReloadStage; ammo: number; cues?: readonly string[] };
  /** A target was struck. `energy` is 0..1 and scales the reaction and the sound. */
  'target:hit': {
    id: string;
    /** 'gong', 'plate' or 'spinner' (TargetKind in src/sim).  // added by the manager for round 2 */
    kind: string;
    point: Vec3Like;
    energy: number;
    /** Size of the target relative to the plain one (1 when absent): larger steel rings lower.
     *  // added by brief 12 */
    scale?: number;
  };
  /** The rifle is being raised at the start of play (the `draw` clip).  // manager, round 2 */
  'weapon:draw': Record<string, never>;
  /** The fire selector was switched.  // manager, round 2 */
  'weapon:firemode': { automatic: boolean };
  /** A named moment of a rifle clip, exactly as listed under `clips.<clip>.events` in rifle.meta.json
   *  (for example reload: 'mag_touch', 'handle_pull', 'bolt_home'; inspect: 'selector'). Sent for EVERY
   *  listed event, also those that already have an event of their own, at the simulated time it falls
   *  on. Sound and effects may react to names they know and must ignore the rest.  // manager, round 3 */
  'weapon:cue': {
    clip: string;
    name: string;
    /** Names of all events of that clip.  // added by brief 09 */
    cues?: readonly string[];
  };
  /** A spent casing hit the ground for the first time.  // manager, round 2 */
  'weapon:casing': { point: Vec3Like; surface: SurfaceKind };
  /** The old magazine hit the ground for the first time (only with a spare magazine model).
   *  // added by brief 09 */
  'weapon:magazine': { point: Vec3Like; surface: SurfaceKind };
  /** The player was moved from outside the simulation (test hook `setPose`). Whoever interpolates
   *  between fixed steps must drop the old position and look angles now.  // added by brief 01 */
  'player:teleport': Record<string, never>;
  /** The browser refused to capture the mouse (Chrome does for about a second after Esc). The
   *  game stays where it was; show "click again".  // added by brief 01 */
  'play:refused': Record<string, never>;
  /** The GPU context was lost: nothing is drawn until 'graphics:restored'.  // added by brief 01 */
  'graphics:lost': Record<string, never>;
  /** The GPU context is back. three.js re-uploads meshes and textures by itself, but the content
   *  of render targets (PMREM environment maps, reflections) is gone: rebuild it here.
   *  // added by brief 01 */
  'graphics:restored': Record<string, never>;
  /** The game has been drawing slowly for some seconds although a lower quality level exists. Sent at
   *  most once per visit; `fps` is the measured average.  // added by brief 08 */
  'performance:slow': { fps: number };
}

export interface EventBus<Events> {
  on<K extends keyof Events>(name: K, listener: (payload: Events[K]) => void): () => void;
  emit<K extends keyof Events>(name: K, payload: Events[K]): void;
}

/** Loads files below the asset root (`<page>/assets/`). All URLs are relative to that root,
 *  for example 'forest/map.json' or 'weapons/rifle.glb'. */
export interface AssetStore {
  /** Absolute URL for an asset-relative path. */
  url(path: string): string;
  /** True when the file exists (HTTP 200 and not an HTML fallback page). */
  exists(path: string): Promise<boolean>;
  json<T = unknown>(path: string): Promise<T>;
  bytes(path: string): Promise<Uint8Array>;
  /** Loads a texture. `srgb` marks colour textures; data textures (normal maps) pass false. */
  texture(path: string, options?: { srgb?: boolean; repeat?: boolean }): Promise<Texture>;
  gltf(path: string): Promise<GLTF>;
}

/** Offsets that other systems add to the player's view. The weapon system writes them and the
 *  player system applies them when it places the camera. */
export interface ViewModifiers {
  /** Recoil kick in radians, added to the look angles. */
  kickPitch: number;
  kickYaw: number;
  /** Multiplies the world camera's field of view (1 = normal, < 1 = zoomed for aiming). */
  fovScale: number;
  /** Multiplies mouse sensitivity (lower while aiming). */
  sensitivityScale: number;
  /** How far the rifle is raised to the eye: 0 at the hip, 1 fully aimed. The HUD hides its
   *  crosshair as this rises.  // added by the manager for round 2 */
  aim: number;
}

export interface GameTime {
  /** Simulated seconds since the level started (advances only while playing). */
  sim: number;
  /** Fixed steps since the level started. */
  tick: number;
  /** Rendered frames since the page loaded. */
  frame: number;
  /** Seconds of animation time for visuals that keep moving while paused or in menus. */
  visual: number;
}

/** Numbers from the last drawn frame (both passes and the shadow map).  // added by brief 01 */
export interface RenderStats {
  calls: number;
  triangles: number;
  /** Drawing-buffer size in pixels. */
  width: number;
  height: number;
  /** Time spent in the last frame in ms. In the real loop this is CPU time only; in
   *  `__fps.render()` it includes waiting for the GPU. */
  frameMs: number;
}

/** What the shell knows about the health of the game, for the HUD.  // added by brief 01 */
export interface Diagnostics {
  /** Things that are broken, oldest first (each message once). */
  readonly errors: readonly string[];
  /** Things that were missing and replaced by a stand-in. */
  readonly warnings: readonly string[];
  readonly render: Readonly<RenderStats>;
  /** Frames per second, averaged over about the last second. 0 until the loop has run. */
  readonly fps: number;
  /** True after the browser refused the mouse, until the next successful start. */
  readonly playRefused: boolean;
  /** True when the chosen quality wants another antialiasing mode than the one that was fixed at
   *  start-up; it takes effect after reloading the page. */
  readonly antialiasNeedsReload: boolean;
  /** Milliseconds each stage of starting the game took, in order.  // added by brief 08 */
  readonly startup: Readonly<Record<string, number>>;
  /** Records and prints a warning, each text once. Optional like the whole object.  // added by brief 09 */
  warn?(text: string): void;
  /** `debugInfo()` of every system that has one, plus the shell's own lines. */
  debugInfo(): Array<{ system: string; info: Record<string, string | number> }>;
}

/** Everything a system needs. Created by the app shell, passed to every system factory. */
export interface GameContext {
  readonly canvas: HTMLCanvasElement;
  /** Container for HUD and menu DOM; it covers the canvas. */
  readonly overlay: HTMLElement;
  readonly renderer: WebGLRenderer;
  /** The world: terrain, vegetation, water, sky, effects in world space. */
  readonly scene: Scene;
  readonly camera: PerspectiveCamera;
  /** Second pass drawn over the world after the depth buffer is cleared: the rifle.
   *  `viewCamera` is part of `viewScene`; systems parent first-person objects to `viewCamera`.
   *  Every frame, after all `frameUpdate` calls and before drawing, the shell copies the world
   *  camera's position and rotation to `viewCamera`, which keeps its own field of view and clip
   *  planes. Fog does not apply to this pass. */
  readonly viewScene: Scene;
  readonly viewCamera: PerspectiveCamera;
  readonly level: LevelData;
  readonly world: CollisionWorld;
  readonly assets: AssetStore;
  readonly events: EventBus<GameEvents>;
  readonly settings: SettingsStore;
  readonly input: InputState;
  readonly rng: Rng;
  readonly time: GameTime;
  /** Shared player state. The player system owns and mutates it. */
  readonly player: PlayerState;
  /** Shared weapon state. The weapon system owns and mutates it. */
  readonly weapon: WeaponState;
  readonly view: ViewModifiers;
  /** Errors, warnings and frame statistics for the HUD. Always set by the shell; optional only so
   *  that test code which builds partial contexts keeps compiling.  // added by brief 01 */
  readonly diagnostics?: Diagnostics;
  /** True when the page was opened with `?test=1`. */
  readonly testMode: boolean;
  readonly state: GameStateName;
  /** Asks for pointer lock and starts or resumes play. Must be called from a user gesture. */
  requestPlay(): void;
  /** Releases the pointer and pauses. */
  pause(): void;
  /** Changes the graphics level for the player and says so on the screen first: the first change to a
   *  level makes the picture stand still while its shaders are built. Without a frame loop (test mode)
   *  it happens at once.  // added by brief 12 */
  changeQuality(quality: QualityName): void;
  /** Lets a system expose extra functions on the test hook under `window.__fps.ext[name]`. */
  registerTestExtension(name: string, api: Record<string, (...args: never[]) => unknown>): void;
}

/** A part of the game. All methods are optional. Systems run in the order they are registered. */
export interface GameSystem {
  readonly name: string;
  /** Loads assets and builds objects. Runs once, before the game leaves 'loading'. */
  init?(): Promise<void> | void;
  /** One fixed simulation step of `dt` seconds (1/60). Only called while playing. */
  fixedUpdate?(dt: number): void;
  /** Once per rendered frame, before drawing. `dt` is real seconds since the last frame
   *  (a fixed 1/60 in test mode); `alpha` is how far the frame is between two fixed steps. */
  frameUpdate?(dt: number, alpha: number): void;
  /** Lines for the debug overlay. */
  debugInfo?(): Record<string, string | number>;
  dispose?(): void;
}

export type SystemFactory = (ctx: GameContext) => GameSystem;

/* ------------------------------------------------------------------------------------------ */
/* Test hook: `window.__fps`, present only with `?test=1`                                      */
/* ------------------------------------------------------------------------------------------ */

export interface TestSnapshot {
  state: GameStateName;
  time: GameTime;
  levelSource: 'kit' | 'builtin';
  player: PlayerState;
  weapon: WeaponState;
  camera: CameraPose;
  settings: Settings; // added by brief 01
  /** Numbers from the last rendered frame. */
  render: { calls: number; triangles: number; width: number; height: number; frameMs: number };
  /** Messages of errors caught since load (window errors, failed loads, console.error). */
  errors: string[];
  /** Missing optional files and other things a stand-in took care of.  // added by brief 01 */
  warnings: string[];
}

export interface TestApi {
  /** Resolves when loading has finished (state 'ready' or 'error'). */
  whenReady(): Promise<GameStateName>;
  /** Enters 'playing' without pointer lock. */
  play(): void;
  pause(): void;
  /** Advances the simulation by `ticks` fixed steps without drawing. */
  step(ticks: number): void;
  /** Draws one frame now and waits for the GPU to finish it. Returns the frame time in ms. */
  render(): number;
  /** Moves the player. Named poses come from `getNamedPoses(level)`; a pose object gives the eye. */
  setPose(pose: string | CameraPose): void;
  poseNames(): string[];
  setInput(action: InputAction, down: boolean): void;
  look(dx: number, dy: number): void;
  setQuality(quality: QualityName): void;
  /** Changes any settings, as the settings menu would.  // added by brief 01 */
  setSettings(patch: Partial<Settings>): void;
  snapshot(): TestSnapshot;
  /** Errors and warnings so far. Works at any time, also when loading failed and `snapshot()`
   *  has nothing to report yet.  // added by brief 01 */
  problems(): { errors: string[]; warnings: string[] };
  /** Extra functions registered by systems through `ctx.registerTestExtension`. */
  ext: Record<string, Record<string, (...args: never[]) => unknown>>;
}

/** Everything a shot leaves in the world, behind three calls: `strike`, `step`, `draw`. */
import { Color, Group, type Matrix4, type Object3D, type Texture, Vector3 } from 'three';
import type { GameContext, QualityProfile, RayHit, Rng, Vec3Like } from '../../core/contracts';
import type { TargetHit } from '../../sim';
import type { Extras } from '../extras';
import { Shade } from '../shade';
import { Casings, MAGAZINE_TUNING } from './casings';
import { MuzzleFlash } from './flash';
import { burstAt, MARK_STYLES, PLATE_MARK } from './impacts';
import { Marks } from './marks';
import { Particles } from './particles';
import { createFlashTexture, createMarkTexture, createSpriteTexture } from './sprites';
import { Tracers } from './tracers';

/** Pool sizes: the largest values any quality level asks for. */
const MAX_MARKS = 128;
const MAX_PARTICLES = 700;
/** One streak for every second bullet; one for each draws a solid line at 10 shots per second. */
const TRACER_EVERY = 2;

export class Effects {
  readonly group = new Group();
  readonly marks: Marks;
  readonly particles: Particles;
  readonly casings: Casings;
  /** The old magazines, when there is a model of one. */
  readonly magazines: Casings | null;
  readonly tracers = new Tracers();
  readonly flash: MuzzleFlash | null;
  readonly textures: readonly Texture[];
  private readonly world: GameContext['world'];
  private readonly rng: Rng;
  private readonly shade: Shade;
  /** How bright loose dust looks: what the sun and what the sky add, as on a white matte surface. */
  private readonly sunOnDust: Color;
  private readonly skyOnDust: Color;
  private readonly dustLight = new Color();
  /** Metres around the player in which there are shadows at all; 0 when they are switched off. */
  private shadowReach = 0;
  private shots = 0;
  /** A streak waits for the next frame: only then is it known where the muzzle is on screen. */
  private waiting = false;
  private readonly waitingFor = new Vector3();
  private waitingSince = 0;

  constructor(ctx: GameContext, muzzle: Object3D | null, extras: Extras) {
    const profile = ctx.settings.profile();
    this.world = ctx.world;
    this.rng = ctx.rng.fork('weapon-effects');
    const sprites = createSpriteTexture();
    const markMap = createMarkTexture();
    const flashMap = createFlashTexture();
    markMap.anisotropy = Math.min(8, ctx.renderer.capabilities.getMaxAnisotropy());
    this.textures = [sprites, markMap, extras.flash?.texture ?? flashMap];
    const { sun, ambient } = ctx.level;
    this.shade = new Shade(ctx.level);
    this.sunOnDust = new Color(...sun.color).multiplyScalar(0.55 * sun.intensity);
    this.skyOnDust = new Color(...ambient.skyColor).multiplyScalar(0.6 * ambient.intensity);
    this.particles = new Particles(MAX_PARTICLES, profile.maxParticles, sprites);
    this.marks = new Marks(MAX_MARKS, profile.maxDecals, markMap);
    this.casings = new Casings(extras.casing, ctx.world, (point, surface) =>
      ctx.events.emit('weapon:casing', { point: { ...point }, surface }),
    );
    this.magazines = extras.magazine
      ? new Casings(
          extras.magazine,
          ctx.world,
          (point, surface) => ctx.events.emit('weapon:magazine', { point: { ...point }, surface }),
          MAGAZINE_TUNING,
        )
      : null;
    this.flash = muzzle ? new MuzzleFlash(flashMap, muzzle, extras.flash) : null;
    this.group.name = 'weapon-effects';
    this.group.add(this.marks.mesh, this.particles.mesh, this.casings.mesh, this.tracers.mesh);
    if (this.magazines) this.group.add(this.magazines.mesh);
    if (this.flash) this.group.add(this.flash.worldLight);
    this.applyProfile(profile);
  }

  applyProfile(profile: QualityProfile): void {
    this.marks.setLimit(profile.maxDecals);
    this.particles.setLimit(profile.maxParticles);
    this.shadowReach = profile.shadowDistance;
    // Changing this makes three.js rebuild shaders; it happens only together with a quality change.
    if (this.flash) this.flash.worldLight.visible = profile.name !== 'low';
  }

  /** Share of the sun, 0..1, that reaches a point `distance` metres from the player. */
  sunAt({ x, y, z }: Vec3Like, distance: number): number {
    return distance < this.shadowReach ? this.shade.sunAt(x, y, z) : 1;
  }

  /** The rifle went off at simulated time `at`; the bullet flies to `end`. */
  shoot(end: Vec3Like, at: number, aimed: number): void {
    this.flash?.fire(at, this.rng, aimed);
    if (this.shots % TRACER_EVERY === 0) {
      this.waiting = true;
      this.waitingFor.set(end.x, end.y, end.z);
      this.waitingSince = at;
    }
    this.shots += 1;
  }

  /** The bullet struck something. `plate` and `owner` are set for the moving part of a target. */
  strike(
    hit: RayHit,
    direction: Vec3Like,
    at: number,
    plate: TargetHit | null,
    owner: number,
    pivot: Matrix4 | null,
  ): void {
    const { rng, world } = this;
    const sun = this.sunAt(hit.point, hit.distance);
    const light = this.dustLight.copy(this.sunOnDust).multiplyScalar(sun).add(this.skyOnDust);
    burstAt(this.particles, hit, direction, at, rng, world, light);
    if (plate && pivot) {
      const side = { x: 0, y: 0, z: plate.local.z >= 0 ? 1 : -1 };
      this.marks.add(PLATE_MARK, plate.local, side, rng.next(), rng.next(), owner, pivot);
      return;
    }
    const style = MARK_STYLES[hit.surface];
    if (style) this.marks.add(style, hit.point, hit.normal, rng.next(), rng.next());
  }

  step(dt: number): void {
    this.casings.step(dt);
    this.magazines?.step(dt);
  }

  /** True when `draw` needs to know where the muzzle is. */
  needsMuzzle(time: number): boolean {
    return this.waiting || (this.flash?.isLit(time) ?? false);
  }

  draw(time: number, alpha: number, muzzleInWorld: Vector3 | null): void {
    if (this.waiting) {
      if (muzzleInWorld) this.tracers.spawn(muzzleInWorld, this.waitingFor, this.waitingSince);
      this.waiting = false;
    }
    this.particles.update(time);
    this.tracers.update(time);
    this.casings.draw(alpha);
    this.magazines?.draw(alpha);
    this.flash?.update(time, muzzleInWorld);
  }

  dispose(): void {
    this.group.removeFromParent();
    this.marks.dispose();
    this.particles.dispose();
    this.casings.dispose();
    this.magazines?.dispose();
    this.tracers.dispose();
    this.flash?.dispose();
    for (const texture of this.textures) texture.dispose();
  }
}

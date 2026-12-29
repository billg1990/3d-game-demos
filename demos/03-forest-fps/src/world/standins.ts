/**
 * Generated plants, rocks and props for models without a file. They are sized by the model's `bounds`
 * and follow the kit's conventions (origin on the ground, weights in `uv1`, material name prefixes),
 * so the rest of the renderer does not know the difference.
 */
import {
  BoxGeometry,
  BufferAttribute,
  BufferGeometry,
  Color,
  CylinderGeometry,
  DoubleSide,
  IcosahedronGeometry,
  Matrix4,
  MeshStandardMaterial,
  Quaternion,
  type Texture,
  Vector3,
} from 'three';
import type { ModelDef } from '../core/contracts';
import { clamp, fbm, seededRandom } from '../level/noise';
import { createBladeTexture, createLeafTexture, createNeedleTexture } from './pixels';

export interface ModelPart {
  geometry: BufferGeometry;
  material: MeshStandardMaterial;
}

type Random = () => number;

/** Collects triangles with every attribute the plant materials need. */
class MeshBuilder {
  private readonly position: number[] = [];
  private readonly normal: number[] = [];
  private readonly uv: number[] = [];
  private readonly weight: number[] = [];
  private readonly color: number[] = [];
  private readonly index: number[] = [];

  vertex(p: Vector3, n: Vector3, u: number, v: number, bend: number, flutter: number, c: Color): number {
    this.position.push(p.x, p.y, p.z);
    this.normal.push(n.x, n.y, n.z);
    this.uv.push(u, v);
    this.weight.push(clamp(bend, 0, 1), flutter);
    this.color.push(c.r, c.g, c.b);
    return this.position.length / 3 - 1;
  }

  triangle(a: number, b: number, c: number): void {
    this.index.push(a, b, c);
  }

  /** Adds a finished geometry; `paint` gives each vertex its colour and bend weight. */
  add(
    geometry: BufferGeometry,
    transform: Matrix4,
    paint: (p: Vector3, n: Vector3, color: Color) => number,
  ): void {
    const source = geometry.index ? geometry : geometry.clone();
    const position = source.getAttribute('position');
    const normal = source.getAttribute('normal');
    const uv = source.getAttribute('uv');
    const turn = new Matrix4().extractRotation(transform);
    const p = new Vector3();
    const n = new Vector3();
    const color = new Color();
    const base = this.position.length / 3;
    for (let i = 0; i < position.count; i++) {
      p.fromBufferAttribute(position, i).applyMatrix4(transform);
      n.fromBufferAttribute(normal, i).applyMatrix4(turn).normalize();
      const bend = paint(p, n, color);
      this.vertex(p, n, uv.getX(i), uv.getY(i), bend, 0, color);
    }
    if (source.index) for (const i of source.index.array) this.index.push(base + i);
    else for (let i = 0; i < position.count; i++) this.index.push(base + i);
    geometry.dispose();
  }

  build(): BufferGeometry {
    const geometry = new BufferGeometry();
    geometry.setAttribute('position', new BufferAttribute(new Float32Array(this.position), 3));
    geometry.setAttribute('normal', new BufferAttribute(new Float32Array(this.normal), 3));
    geometry.setAttribute('uv', new BufferAttribute(new Float32Array(this.uv), 2));
    geometry.setAttribute('uv1', new BufferAttribute(new Float32Array(this.weight), 2));
    geometry.setAttribute('color', new BufferAttribute(new Float32Array(this.color), 3));
    geometry.setIndex(this.index);
    return geometry;
  }
}

interface Blob {
  center: Vector3;
  radius: Vector3;
}

export class StandInLibrary {
  private readonly owned: Array<{ dispose(): void }> = [];
  private readonly textures = new Map<string, Texture>();
  private readonly materials = new Map<string, MeshStandardMaterial>();

  /** Mesh parts for one level of detail of a model. */
  build(model: ModelDef, lod: number): ModelPart[] {
    // The seed depends on the id, so two oaks in the catalogue get two shapes.
    let seed = 17;
    for (const ch of model.id) seed = (seed * 31 + ch.charCodeAt(0)) >>> 0;
    const random = seededRandom(seed);
    const parts = this.create(model, lod, random, seed);
    for (const part of parts) this.owned.push(part.geometry);
    return parts;
  }

  dispose(): void {
    for (const thing of [...this.owned, ...this.textures.values(), ...this.materials.values()])
      thing.dispose();
  }

  private create(model: ModelDef, lod: number, random: Random, seed: number): ModelPart[] {
    switch (model.category) {
      case 'tree':
        return /pine|fir|spruce|conifer/.test(model.id)
          ? this.conifer(model, lod, random)
          : this.broadleaf(model, lod, random);
      case 'bush':
        return this.bush(model, random);
      case 'groundcover':
        return this.tuft(model, random);
      case 'rock':
        return [{ geometry: rock(model, random, seed), material: this.solid('rock') }];
      case 'prop':
        return [{ geometry: prop(model), material: this.solid('wood') }];
    }
  }

  private solid(name: 'rock' | 'wood' | 'bark'): MeshStandardMaterial {
    return this.material(name, () => new MeshStandardMaterial({ vertexColors: true, roughness: 0.92 }));
  }

  private cutout(name: string, paint: () => Texture): MeshStandardMaterial {
    return this.material(name, () => {
      const map = paint();
      this.textures.set(name, map);
      return new MeshStandardMaterial({
        map,
        vertexColors: true,
        alphaTest: 0.5,
        side: DoubleSide,
        roughness: 0.9,
      });
    });
  }

  private material(name: string, create: () => MeshStandardMaterial): MeshStandardMaterial {
    let material = this.materials.get(name);
    if (!material) {
      material = create();
      material.name = name;
      this.materials.set(name, material);
    }
    return material;
  }

  private broadleaf(model: ModelDef, lod: number, random: Random): ModelPart[] {
    const { radius: R, height: H } = model.bounds;
    const birch = model.id.includes('birch');
    const trunkRadius = trunkRadiusOf(model);
    const bark = new MeshBuilder();
    const barkColor = birch ? new Color(0.62, 0.6, 0.55) : new Color(0.115, 0.075, 0.05);
    trunk(bark, trunkRadius, H * 0.62, lod === 0 ? 9 : 5, H, barkColor);

    // The crown: a big middle blob with smaller ones around it.
    const crownBottom = H * (birch ? 0.34 : 0.3);
    const middle = (crownBottom + H) / 2;
    const blobs: Blob[] = [
      {
        center: new Vector3(0, middle + H * 0.03, 0),
        radius: new Vector3(R * 0.6, (H - crownBottom) * 0.46, R * 0.6),
      },
    ];
    const around = 8;
    for (let k = 0; k < around; k++) {
      const a = ((k + random() * 0.6) / around) * Math.PI * 2;
      const r = R * (0.5 + random() * 0.16);
      const size = R * (0.32 + random() * 0.16);
      blobs.push({
        center: new Vector3(
          Math.cos(a) * r,
          crownBottom + (H - crownBottom) * (0.16 + random() * 0.5),
          Math.sin(a) * r,
        ),
        radius: new Vector3(size, size * 0.82, size),
      });
      if (lod === 0) branch(bark, blobs[k + 1]!.center, H * 0.32, trunkRadius * 0.42, H, barkColor);
    }
    const hue = birch ? new Color(0.62, 0.86, 0.3) : new Color(0.4, 0.58, 0.27);
    const leaves = new MeshBuilder();
    const cards = lod === 0 ? 420 : 110;
    leafCards(leaves, blobs, cards, R * (lod === 0 ? 0.27 : 0.52), hue, H, crownBottom, random);
    core(bark, blobs, lod === 0 ? 1 : 0, H, hue.clone().multiplyScalar(0.1));
    return [
      { geometry: bark.build(), material: this.solid('bark') },
      { geometry: leaves.build(), material: this.cutout('leaves', () => createLeafTexture(5)) },
    ];
  }

  private bush(model: ModelDef, random: Random): ModelPart[] {
    const { radius: R, height: H } = model.bounds;
    const blobs: Blob[] = [];
    for (let k = 0; k < 4; k++) {
      const a = (k / 4) * Math.PI * 2 + random();
      const size = R * (0.5 + random() * 0.14);
      blobs.push({
        center: new Vector3(Math.cos(a) * R * 0.38, H * (0.42 + random() * 0.14), Math.sin(a) * R * 0.38),
        radius: new Vector3(size, H * 0.44, size),
      });
    }
    const hue = new Color(0.42, 0.62, 0.28).multiplyScalar(0.8 + random() * 0.4);
    const solid = new MeshBuilder();
    core(solid, blobs, 0, H, hue.clone().multiplyScalar(0.12));
    const leaves = new MeshBuilder();
    leafCards(leaves, blobs, 90, R * 0.46, hue, H, 0, random);
    return [
      { geometry: solid.build(), material: this.solid('bark') },
      { geometry: leaves.build(), material: this.cutout('leaves', () => createLeafTexture(5)) },
    ];
  }

  private conifer(model: ModelDef, lod: number, random: Random): ModelPart[] {
    const { radius: R, height: H } = model.bounds;
    const bark = new MeshBuilder();
    trunk(bark, trunkRadiusOf(model), H * 0.95, lod === 0 ? 8 : 5, H, new Color(0.13, 0.08, 0.055));
    const bottom = H * 0.2;
    // Dark inner cone, so the gaps between the branches do not show the sky.
    const cone = new CylinderGeometry(0.02, R * 0.2, H * 0.74, lod === 0 ? 9 : 6, 1, true);
    bark.add(cone, new Matrix4().makeTranslation(0, bottom + H * 0.38, 0), (p, _n, c) => {
      c.setRGB(0.03, 0.05, 0.028);
      return (p.y / H) ** 1.5;
    });
    const needles = new MeshBuilder();
    const tiers = lod === 0 ? 15 : 9;
    const hue = new Color(0.44, 0.56, 0.38);
    const p = new Vector3();
    const n = new Vector3();
    const color = new Color();
    for (let t = 0; t < tiers; t++) {
      const f = t / (tiers - 1);
      const y = bottom + (H * 0.985 - bottom) * f ** 0.75;
      const reach = R * (1.08 - f * 0.94) * (0.9 + random() * 0.2);
      const branches = Math.max(4, Math.round((lod === 0 ? 10 : 6) * (1 - f * 0.45)));
      const twist = random() * 7;
      for (let k = 0; k < branches; k++) {
        const a = ((k + random() * 0.4) / branches) * Math.PI * 2 + twist;
        const dx = Math.cos(a);
        const dz = Math.sin(a);
        const length = reach * (0.85 + random() * 0.3);
        const width = length * 0.52 + 0.1;
        const droop = 0.62 + random() * 0.2 - f * 0.35;
        const shade = (0.62 + 0.5 * f) * (0.85 + random() * 0.3);
        // A roof-shaped strip: it leaves the trunk level, bends down, and its edges hang lower than
        // its middle. (Flat branches vanish when seen from the side, which is how a player sees them.)
        const rows: number[][] = [];
        const steps = lod === 0 ? [0, 0.5, 1] : [0, 1];
        for (const s of steps) {
          const along = length * s;
          const drop = -droop * length * s * (0.35 + 0.65 * s);
          color.copy(hue).multiplyScalar(shade * (0.55 + 0.6 * s));
          const row: number[] = [];
          for (const side of [-1, 0, 1]) {
            const hang = side === 0 ? 0 : -width * (0.45 + 0.35 * s);
            p.set(dx * along - dz * side * width, y + drop + hang, dz * along + dx * side * width);
            n.set(dx * 0.8 - dz * side * 0.35, 0.65, dz * 0.8 + dx * side * 0.35).normalize();
            const bend = (Math.max(p.y, 0) / H) ** 1.5 + 0.12 * s;
            row.push(needles.vertex(p, n, side * 0.5 + 0.5, s, bend, s * 0.7, color));
          }
          rows.push(row);
        }
        for (let s = 0; s + 1 < rows.length; s++) {
          for (let c = 0; c < 2; c++) {
            needles.triangle(rows[s]![c]!, rows[s]![c + 1]!, rows[s + 1]![c + 1]!);
            needles.triangle(rows[s]![c]!, rows[s + 1]![c + 1]!, rows[s + 1]![c]!);
          }
        }
      }
    }
    return [
      { geometry: bark.build(), material: this.solid('bark') },
      { geometry: needles.build(), material: this.cutout('needles', () => createNeedleTexture(6)) },
    ];
  }

  private tuft(model: ModelDef, random: Random): ModelPart[] {
    const { radius: R, height: H } = model.bounds;
    const tall = H > 0.6;
    const blades = new MeshBuilder();
    const p = new Vector3();
    // Straight up, like the ground below: the tuft is then lit like the ground and blends in.
    const up = new Vector3(0, 1, 0);
    const root = new Color(0.2, 0.27, 0.13);
    const tip = tall ? new Color(0.62, 0.62, 0.4) : new Color(0.38, 0.52, 0.27);
    const cards = 4;
    for (let k = 0; k < cards; k++) {
      const a = ((k + random() * 0.5) / cards) * Math.PI;
      const dx = Math.cos(a);
      const dz = Math.sin(a);
      const lean = (random() - 0.5) * 0.5 * R;
      const offset = (random() - 0.5) * 0.7 * R;
      const corner = (side: number, v: number) => {
        p.set(dx * side * R * 1.15 - dz * (offset + lean * v), v * H * 1.12 - 0.02, dz * side * R * 1.15);
        p.z += dx * (offset + lean * v);
        return blades.vertex(p, up, side * 0.5 + 0.5, v, v, v * 0.5, v > 0.5 ? tip : root);
      };
      const bl = corner(-1, 0);
      const br = corner(1, 0);
      const tr = corner(1, 1);
      const tl = corner(-1, 1);
      blades.triangle(bl, br, tr);
      blades.triangle(bl, tr, tl);
    }
    const name = tall ? 'grass_tall' : 'grass';
    return [
      {
        geometry: blades.build(),
        material: this.cutout(name, () => createBladeTexture(tall ? 12 : 11, tall)),
      },
    ];
  }
}

function trunkRadiusOf(model: ModelDef): number {
  const collider = model.colliders[0];
  return collider?.type === 'cylinder' ? collider.radius * 0.9 : model.bounds.height * 0.028;
}

function trunk(
  out: MeshBuilder,
  radius: number,
  length: number,
  sides: number,
  height: number,
  color: Color,
): void {
  const geometry = new CylinderGeometry(radius * 0.3, radius, length + 0.3, sides, 5, true);
  out.add(geometry, new Matrix4().makeTranslation(0, length / 2 - 0.15, 0), (p, _n, c) => {
    // Roots flare out; bark is darker near the ground.
    const flare = 1 + 0.55 * Math.max(0, 1 - p.y / 0.7) ** 2;
    p.x *= flare;
    p.z *= flare;
    const streak = 0.85 + 0.35 * fbm(Math.atan2(p.z, p.x) * 3, p.y * 0.8, 3, 2);
    c.copy(color).multiplyScalar(streak * (0.7 + 0.3 * clamp(p.y / 2, 0, 1)));
    return (p.y / height) ** 2 * 0.8;
  });
}

function branch(
  out: MeshBuilder,
  to: Vector3,
  fromY: number,
  radius: number,
  height: number,
  color: Color,
): void {
  const from = new Vector3(0, fromY, 0);
  const direction = to.clone().sub(from);
  const length = direction.length();
  const turn = new Quaternion().setFromUnitVectors(new Vector3(0, 1, 0), direction.normalize());
  const middle = from.clone().add(to).multiplyScalar(0.5);
  const geometry = new CylinderGeometry(radius * 0.35, radius, length, 5, 1, true);
  out.add(geometry, new Matrix4().compose(middle, turn, new Vector3(1, 1, 1)), (p, _n, c) => {
    c.copy(color).multiplyScalar(0.8);
    return (p.y / height) ** 2 * 0.8;
  });
}

/** Dark, simple bodies inside the crown; they stop the sky from shining through everywhere. */
function core(out: MeshBuilder, blobs: readonly Blob[], detail: number, height: number, color: Color): void {
  for (const blob of blobs) {
    const geometry = new IcosahedronGeometry(1, detail);
    const transform = new Matrix4().compose(
      blob.center,
      new Quaternion(),
      blob.radius.clone().multiplyScalar(0.72),
    );
    out.add(geometry, transform, (p, _n, c) => {
      c.copy(color);
      return (p.y / height) ** 2;
    });
  }
}

/** Leaf cards on the surface of the blobs. Normals point away from the crown's middle, so the whole
 *  crown shades like one soft body. */
function leafCards(
  out: MeshBuilder,
  blobs: readonly Blob[],
  count: number,
  size: number,
  hue: Color,
  height: number,
  bottom: number,
  random: Random,
): void {
  const areas = blobs.map((b) => b.radius.x * b.radius.y);
  const totalArea = areas.reduce((a, b) => a + b, 0);
  const middle = blobs.reduce((sum, b) => sum.add(b.center), new Vector3()).divideScalar(blobs.length);
  const direction = new Vector3();
  const p = new Vector3();
  const q = new Vector3();
  const n = new Vector3();
  const side = new Vector3();
  const up = new Vector3();
  const color = new Color();
  blobs.forEach((blob, b) => {
    const cards = Math.max(3, Math.round((count * areas[b]!) / totalArea));
    for (let k = 0; k < cards; k++) {
      // Even directions (golden spiral) with a little disorder.
      const y = 1 - (2 * (k + 0.5)) / cards;
      const a = k * 2.399963 + random() * 0.8;
      const r = Math.sqrt(1 - y * y);
      direction.set(Math.cos(a) * r, y, Math.sin(a) * r);
      p.copy(direction)
        .multiply(blob.radius)
        .multiplyScalar(0.82 + random() * 0.26)
        .add(blob.center);
      // Skip cards that would sit deep inside another blob.
      const hidden = blobs.some(
        (other) => other !== blob && q.copy(p).sub(other.center).divide(other.radius).length() < 0.7,
      );
      if (hidden) continue;
      n.copy(p).sub(middle).normalize().multiplyScalar(0.6).add(direction).normalize();
      // The card faces outwards, tilted at random.
      side
        .set(random() - 0.5, random() - 0.5, random() - 0.5)
        .cross(direction)
        .normalize();
      up.copy(direction)
        .cross(side)
        .addScaledVector(direction, (random() - 0.5) * 1.1)
        .normalize();
      const half = size * (0.75 + random() * 0.5);
      const f = clamp((p.y - bottom) / (height - bottom), 0, 1);
      const shade = (0.55 + 0.6 * f) * (0.8 + random() * 0.4);
      color.copy(hue).multiplyScalar(shade);
      color.r *= 0.9 + random() * 0.3;
      const bend = (p.y / height) ** 1.5 * 0.9 + 0.1;
      const corner = (s: number, t: number) => {
        q.copy(p)
          .addScaledVector(side, s * half)
          .addScaledVector(up, t * half);
        return out.vertex(q, n, s * 0.5 + 0.5, t * 0.5 + 0.5, bend, 1, color);
      };
      const bl = corner(-1, -1);
      const br = corner(1, -1);
      const tr = corner(1, 1);
      const tl = corner(-1, 1);
      out.triangle(bl, br, tr);
      out.triangle(bl, tr, tl);
    }
  });
}

/** A boulder: a noisy ball with a few flat faces cut off. */
function rock(model: ModelDef, random: Random, seed: number): BufferGeometry {
  const { radius: R, height: H } = model.bounds;
  const small = R < 0.6;
  // Shared vertices give smooth shading; IcosahedronGeometry has three per triangle.
  const source = new IcosahedronGeometry(1, small ? 1 : 3);
  const position = source.getAttribute('position');
  const lookup = new Map<string, number>();
  const points: Vector3[] = [];
  const index: number[] = [];
  for (let i = 0; i < position.count; i++) {
    const p = new Vector3().fromBufferAttribute(position, i);
    const key = `${p.x.toFixed(4)},${p.y.toFixed(4)},${p.z.toFixed(4)}`;
    let at = lookup.get(key);
    if (at === undefined) {
      at = points.length;
      lookup.set(key, at);
      points.push(p);
    }
    index.push(at);
  }
  source.dispose();
  const cuts = Array.from({ length: 11 }, () => ({
    normal: new Vector3(random() - 0.5, (random() - 0.35) * 0.9, random() - 0.5).normalize(),
    at: 0.62 + random() * 0.26,
  }));
  for (const p of points) {
    p.multiplyScalar(1 + 0.16 * fbm(p.x * 1.4 + 5, p.y * 1.4 + p.z * 1.7, seed, 3));
    for (const cut of cuts) {
      const beyond = p.dot(cut.normal) - cut.at;
      if (beyond > 0) p.addScaledVector(cut.normal, -beyond * 0.9);
    }
    // From a little below the ground to the full height.
    p.set(p.x * R * 1.12, (p.y * 0.62 + 0.42) * H, p.z * R * 1.12);
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute(
    'position',
    new BufferAttribute(new Float32Array(points.flatMap((p) => [p.x, p.y, p.z])), 3),
  );
  geometry.setIndex(index);
  geometry.computeVertexNormals();
  const normal = geometry.getAttribute('normal');
  const colors = new Float32Array(points.length * 3);
  points.forEach((p, i) => {
    const stain = fbm(p.x * 3 + p.y, p.z * 3 - p.y, seed + 4, 3);
    const moss = clamp((normal.getY(i) - 0.55) * 2.2 + stain * 1.3, 0, 1) * (small ? 0.2 : 0.65);
    const light = (0.23 + 0.09 * stain) * (0.7 + 0.3 * clamp(p.y / (H * 0.4), 0, 1));
    colors[i * 3] = light * (1 - moss) + 0.085 * moss;
    colors[i * 3 + 1] = light * 0.98 * (1 - moss) + 0.14 * moss;
    colors[i * 3 + 2] = light * 0.9 * (1 - moss) + 0.03 * moss;
  });
  geometry.setAttribute('color', new BufferAttribute(colors, 3));
  geometry.setAttribute('uv', new BufferAttribute(new Float32Array(points.length * 2), 2));
  return geometry;
}

/** Bridges, logs and stumps: the collision shapes themselves, as timber. */
function prop(model: ModelDef): BufferGeometry {
  const out = new MeshBuilder();
  const color = new Color(0.2, 0.13, 0.08);
  const paint = (p: Vector3, _n: Vector3, c: Color) => {
    c.copy(color).multiplyScalar(0.8 + 0.5 * fbm(p.x * 5, p.z * 1.5 + p.y * 4, 8, 2));
    return 0;
  };
  for (const shape of model.colliders) {
    const [x, y, z] = shape.center;
    if (shape.type === 'cylinder') {
      const geometry = new CylinderGeometry(shape.radius * 0.95, shape.radius, shape.height, 12);
      out.add(geometry, new Matrix4().makeTranslation(x, y, z), paint);
    } else {
      const [w, h, d] = shape.size;
      const geometry = new BoxGeometry(w, h, d, 1, 1, Math.max(1, Math.round(d)));
      const transform = new Matrix4().makeRotationY(shape.yaw).setPosition(x, y, z);
      out.add(geometry, transform, paint);
    }
  }
  if (model.colliders.length === 0) {
    const { radius, height } = model.bounds;
    const geometry = new BoxGeometry(radius * 1.4, height, radius * 1.4);
    out.add(geometry, new Matrix4().makeTranslation(0, height / 2, 0), paint);
  }
  return out.build();
}

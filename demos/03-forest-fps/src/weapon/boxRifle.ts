/**
 * The rifle of last resort: grey boxes with the art team's node names and three short clips, all made
 * in code. Used only when the real files are missing or broken (`?noassets=1`).
 */
import {
  AnimationClip,
  BoxGeometry,
  Euler,
  Group,
  Mesh,
  MeshStandardMaterial,
  Object3D,
  Quaternion,
  QuaternionKeyframeTrack,
  VectorKeyframeTrack,
} from 'three';
import { FALLBACK_MANIFEST } from './manifest';

type Triple = readonly [number, number, number];

const DARK = 0x2b2e31;
const LIGHT = 0x7d8085;

function box(name: string, at: Triple, size: Triple, color: number, offset: Triple = [0, 0, 0]): Mesh {
  const geometry = new BoxGeometry(...size).translate(...offset);
  const mesh = new Mesh(geometry, new MeshStandardMaterial({ color, metalness: 0.5, roughness: 0.5 }));
  mesh.name = name;
  mesh.position.set(...at);
  return mesh;
}

function empty(name: string, at: Triple): Object3D {
  const node = new Object3D();
  node.name = name;
  node.position.set(...at);
  return node;
}

const MAGAZINE: Triple = [0, -0.02, -0.13];
const BOLT: Triple = [0, 0.058, -0.12];
const HANDLE: Triple = [-0.026, 0.072, -0.16];

function moves(node: string, times: number[], places: Triple[]): VectorKeyframeTrack {
  return new VectorKeyframeTrack(`${node}.position`, times, places.flat());
}

function turns(node: string, times: number[], degrees: Triple[]): QuaternionKeyframeTrack {
  const values = degrees.flatMap((d) => {
    const [x, y, z] = d.map((n) => (n * Math.PI) / 180) as [number, number, number];
    return new Quaternion().setFromEuler(new Euler(x, y, z)).toArray();
  });
  return new QuaternionKeyframeTrack(`${node}.quaternion`, times, values);
}

export function createBoxRifle(): { root: Object3D; clips: AnimationClip[] } {
  const { clipDurations, reloadEvents, nodes } = FALLBACK_MANIFEST;
  const root = new Group();
  root.name = nodes.root;
  const body = box(nodes.body, [0, 0, 0], [0.042, 0.07, 0.32], DARK, [0, 0.05, -0.05]);
  root.add(body);
  const barrel = box('barrel', [0, 0.058, -0.38], [0.018, 0.018, 0.36], LIGHT);
  const grip = box('grip', [0, -0.05, 0.02], [0.03, 0.1, 0.045], DARK);
  const sight = box('sight', [0, 0.1, -0.03], [0.03, 0.03, 0.05], DARK);
  const magazine = box(nodes.magazine, MAGAZINE, [0.024, 0.13, 0.06], LIGHT, [0, -0.055, 0]);
  const bolt = box(nodes.bolt, BOLT, [0.046, 0.02, 0.06], LIGHT);
  const handle = box(nodes.chargingHandle, HANDLE, [0.022, 0.012, 0.012], LIGHT);
  const trigger = box(nodes.trigger, [0, -0.012, -0.045], [0.006, 0.026, 0.006], LIGHT);
  body.add(barrel, grip, sight, magazine, bolt, handle, trigger);
  body.add(empty(nodes.muzzle, [0, 0.058, -0.56]), empty(nodes.eject, [0.024, 0.064, -0.12]));
  body.add(empty(nodes.aim, [0, 0.13, 0.13]));

  const { magOut, magIn, charge } = reloadEvents;
  const length = clipDurations.reload;
  const boltBack: Triple = [BOLT[0], BOLT[1], BOLT[2] + 0.07];
  const handleBack: Triple = [HANDLE[0], HANDLE[1], HANDLE[2] + 0.07];
  const below: Triple = [0, -0.2, -0.13];
  const away: Triple = [0, -0.9, 0];
  const clips = [
    new AnimationClip('idle', clipDurations.idle, [
      moves(nodes.body, [0, 2, 4], [[0, 0, 0], [0, -0.001, 0], [0, 0, 0]]), // prettier-ignore
    ]),
    new AnimationClip('fire', clipDurations.fire, [
      moves(nodes.bolt, [0, 0.03, 0.09], [BOLT, boltBack, BOLT]),
      moves(nodes.body, [0, 0.02, 0.1], [[0, 0, 0], [0, 0.003, 0.008], [0, 0, 0]]), // prettier-ignore
    ]),
    new AnimationClip('reload', length, [
      turns(nodes.body, [0, 0.35, charge, length], [[0, 0, 0], [16, 0, -22], [10, 0, -12], [0, 0, 0]]), // prettier-ignore
      moves(
        nodes.magazine,
        [0, magOut - 0.1, magOut, magOut + 0.3, magIn - 0.35, magIn - 0.12, magIn, length],
        [MAGAZINE, MAGAZINE, below, away, away, below, MAGAZINE, MAGAZINE],
      ),
      moves(nodes.chargingHandle, [0, charge - 0.25, charge, charge + 0.05], [HANDLE, HANDLE, handleBack, HANDLE]), // prettier-ignore
      moves(nodes.bolt, [0, charge - 0.25, charge, charge + 0.05], [BOLT, BOLT, boltBack, BOLT]),
    ]),
  ];
  return { root, clips };
}

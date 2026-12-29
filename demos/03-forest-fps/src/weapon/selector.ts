/**
 * The fire-selector lever. No clip moves it when the player switches the fire mode, so the game turns
 * it. How far and about which axis is read from the `inspect` clip, in which the lever is worked.
 */
import { type AnimationClip, type Object3D, Quaternion, Vector3 } from 'three';

/** Without a clip to learn from: 45 degrees about the sideways axis. */
const DEFAULT_THROW = new Quaternion().setFromAxisAngle(new Vector3(1, 0, 0), Math.PI / 4);

export interface Selector {
  set(automatic: boolean): void;
  update(time: number): void;
}

/** The pose furthest from `rest` that the clip gives the node, or null. */
export function furthestPose(
  clip: AnimationClip | undefined,
  node: string,
  rest: Quaternion,
): Quaternion | null {
  const track = clip?.tracks.find((t) => t.name === `${node}.quaternion`);
  if (!track) return null;
  let best: Quaternion | null = null;
  const pose = new Quaternion();
  for (let i = 0; i + 3 < track.values.length; i += 4) {
    pose.fromArray(track.values, i);
    if (pose.angleTo(rest) > (best ? best.angleTo(rest) : 0.05)) best = pose.clone();
  }
  return best;
}

export function createSelector(node: Object3D, inspect: AnimationClip | undefined): Selector {
  const rest = node.quaternion.clone();
  const thrown = furthestPose(inspect, node.name, rest) ?? rest.clone().multiply(DEFAULT_THROW);
  let goal = rest;
  let last = -Infinity;
  return {
    set(automatic) {
      goal = automatic ? rest : thrown;
    },
    update(time) {
      // A quick flick of the thumb: 8 radians per second.
      const step = Math.min(Math.max(time - last, 0), 1) * 8;
      last = time;
      if (!node.quaternion.equals(goal)) node.quaternion.rotateTowards(goal, step);
    },
  };
}

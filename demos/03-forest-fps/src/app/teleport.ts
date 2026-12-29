/** Puts the player somewhere else. Used by the test hook and by the benchmark. */
import type { CameraPose, GameContext } from '../core/contracts';
import { createPlayerState } from '../sim';

/**
 * Puts the player where the EYE is at the pose, standing still. It writes `ctx.player` and the camera,
 * and emits 'player:teleport'. For this to hold, the player system must derive the camera from
 * `ctx.player` every frame and, if it interpolates between two fixed steps, forget the older step on
 * 'player:teleport'.
 */
export function teleportPlayer(ctx: GameContext, target: Readonly<CameraPose>): void {
  const { player, camera } = ctx;
  // Everything transient (landing dip, step phase, air time) starts over.
  Object.assign(player, createPlayerState(ctx.level.spawn));
  player.position.x = target.x;
  player.position.y = target.y - player.eyeHeight;
  player.position.z = target.z;
  player.yaw = target.yaw;
  player.pitch = target.pitch;
  player.waterDepth = ctx.world.waterDepthAt(target.x, target.z);
  camera.position.set(target.x, target.y, target.z);
  camera.rotation.set(target.pitch, target.yaw, 0);
  ctx.events.emit('player:teleport', {});
}

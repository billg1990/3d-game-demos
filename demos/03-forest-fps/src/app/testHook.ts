/**
 * `window.__fps`, present only with `?test=1`: lets a script load, step, draw and inspect the game
 * without waiting for real time. See `TestApi` in the contract.
 */
import type { CameraPose, GameContext, TestApi, TestSnapshot } from '../core/contracts';
import { getNamedPoses } from '../level';
import { createPlayerState } from '../sim';
import { FIXED_STEP } from './loop';
import type { Shell } from './shell';

declare global {
  interface Window {
    __fps?: TestApi;
  }
}

export function installTestHook(shell: Shell): void {
  const context = (): GameContext => {
    if (!shell.ctx) throw new Error('the level has not been loaded; await __fps.whenReady() first');
    return shell.ctx;
  };
  const poses = () => getNamedPoses(context().level);

  /**
   * Puts the player where its EYE is at the pose. It writes `ctx.player` and the camera, and emits
   * 'player:teleport'. For this to hold, the player system must derive the camera from
   * `ctx.player` every frame and, if it interpolates between two fixed steps, forget the older
   * step on 'player:teleport'.
   */
  function setPose(pose: string | CameraPose): void {
    const ctx = context();
    const target = typeof pose === 'string' ? poses()[pose] : pose;
    if (!target) {
      throw new Error(`unknown pose "${String(pose)}"; known: ${Object.keys(poses()).join(', ')}`);
    }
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
    shell.events.emit('player:teleport', {});
  }

  function snapshot(): TestSnapshot {
    const { level, player, weapon, camera } = context();
    // A JSON round trip gives a deep copy without live objects.
    return JSON.parse(
      JSON.stringify({
        state: shell.state,
        time: shell.time,
        levelSource: level.source,
        player,
        weapon,
        camera: {
          x: camera.position.x,
          y: camera.position.y,
          z: camera.position.z,
          yaw: camera.rotation.y,
          pitch: camera.rotation.x,
        },
        settings: shell.settings.get(),
        render: shell.diagnostics.render,
        errors: shell.diagnostics.errors,
        warnings: shell.diagnostics.warnings,
      } satisfies TestSnapshot),
    ) as TestSnapshot;
  }

  window.__fps = {
    whenReady: () => shell.finishedLoading,
    play: () => shell.playVirtually(),
    pause: () => shell.pause(),
    step(ticks) {
      shell.playVirtually();
      if (shell.state !== 'playing') throw new Error(`cannot step in state "${shell.state}"`);
      for (let i = 0; i < ticks; i++) shell.stepOnce();
    },
    render: () => shell.runFrame(FIXED_STEP, 0, true),
    setPose,
    poseNames: () => Object.keys(poses()),
    setInput: (action, down) => shell.input.setVirtual(action, down),
    look: (dx, dy) => shell.input.addVirtualLook(dx, dy),
    setQuality: (quality) => shell.settings.set({ quality }),
    setSettings: (patch) => shell.settings.set(patch),
    snapshot,
    problems: () => ({
      errors: [...shell.diagnostics.errors],
      warnings: [...shell.diagnostics.warnings],
    }),
    ext: shell.testExtensions,
  };
}

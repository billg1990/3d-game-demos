/**
 * The player: turns input into movement (`stepPlayer` from src/sim, once per fixed step) and
 * places the camera on the body.
 *
 *  - The camera is derived from `ctx.player` every frame and interpolated between two fixed steps;
 *    'player:teleport' drops the older step.
 *  - Mouse look is applied before every step and every frame, whichever comes first.
 *  - `ctx.view` (recoil kick, aim zoom, aim sensitivity), written by the weapon, is applied here.
 *  - Bob, lean, nod and the sprint view (`feel.ts`) are offsets on the camera only. Shots start from
 *    `ctx.player`, which stays honest.
 */
import { MathUtils } from 'three';
import type { GameContext, GameSystem, PlayerEvent, PlayerInput } from '../core/contracts';
import { stepPlayer } from '../sim';
import {
  copyOffsets,
  createCameraFeel,
  landingNod,
  MOVE_TUNING,
  resetCameraFeel,
  stepCameraFeel,
} from './feel';
import { cameraPitch, lookPitch } from './look';

const { lerp, radToDeg } = MathUtils;

export function createPlayerSystem(ctx: GameContext): GameSystem {
  const { camera, events, input, player, view } = ctx;
  const look = { dx: 0, dy: 0 };
  const step: PlayerInput = { moveX: 0, moveZ: 0, sprint: false, jump: false, yaw: 0, pitch: 0 };
  const happened: PlayerEvent[] = [];
  const feel = createCameraFeel();
  /** Eye position and camera offsets before the latest fixed step; frames show a mix of both. */
  const before = { x: 0, y: 0, z: 0, offsets: { ...feel.offsets } };
  /** Switched off by the test hook for pictures from exact poses. */
  let effectsOn = true;

  function rememberStep(): void {
    before.x = player.position.x;
    before.y = player.position.y + player.eyeHeight;
    before.z = player.position.z;
    copyOffsets(feel.offsets, before.offsets);
  }
  rememberStep();
  events.on('player:teleport', () => {
    resetCameraFeel(feel);
    rememberStep();
  });

  function applyLook(): void {
    input.consumeLook(look);
    if (look.dx === 0 && look.dy === 0) return;
    const { sensitivity, invertY } = ctx.settings.get();
    const scale = sensitivity * view.sensitivityScale;
    player.yaw -= look.dx * scale;
    player.pitch = lookPitch(player.pitch, look.dy, scale, invertY, MOVE_TUNING.maxPitch);
  }

  function tellOthers(event: PlayerEvent): void {
    if (event.type === 'jump') events.emit('player:jump', {});
    else if (event.type === 'footstep') events.emit('player:footstep', event);
    else {
      landingNod(feel, event.speed);
      events.emit('player:land', event);
    }
  }

  const axis = (positive: boolean, negative: boolean) => Number(positive) - Number(negative);

  ctx.registerTestExtension('player', {
    /** Switches bob, lean, nod and the sprint view on or off. */
    effects: (on: boolean) => {
      effectsOn = on;
    },
    /** Eye height above the level's zero and the camera offsets after the latest step. */
    feel: () => ({ eye: player.position.y + player.eyeHeight, ...feel.offsets }),
  });

  return {
    name: 'player',
    fixedUpdate(dt) {
      applyLook();
      rememberStep();
      step.moveX = axis(input.isDown('right'), input.isDown('left'));
      step.moveZ = axis(input.isDown('forward'), input.isDown('back'));
      step.sprint = input.isDown('sprint');
      step.jump = input.isDown('jump') || input.wasPressed('jump');
      step.yaw = player.yaw;
      step.pitch = player.pitch;
      happened.length = 0;
      stepPlayer(player, step, ctx.world, dt, happened, MOVE_TUNING);
      for (const event of happened) tellOthers(event);
      stepCameraFeel(feel, player, view.aim, dt);
    },
    frameUpdate(_dt, alpha) {
      applyLook();
      const { position, eyeHeight, yaw, pitch } = player;
      const { headBob, fovDeg } = ctx.settings.get();
      // While nothing is being simulated the latest state is the one to show.
      const t = ctx.state === 'playing' && !ctx.testMode ? alpha : 1;
      const motion = effectsOn && headBob ? 1 : 0;
      const now = feel.offsets;
      const was = before.offsets;

      const right = lerp(was.right, now.right, t) * motion;
      camera.position.set(
        lerp(before.x, position.x, t) + right * Math.cos(yaw),
        lerp(before.y, position.y + eyeHeight, t) + lerp(was.up, now.up, t) * motion,
        lerp(before.z, position.z, t) - right * Math.sin(yaw),
      );
      camera.rotation.set(
        cameraPitch(pitch, view.kickPitch + lerp(was.pitch, now.pitch, t) * motion),
        yaw + view.kickYaw,
        lerp(was.roll, now.roll, t) * motion,
      );
      const sprintFov = effectsOn ? lerp(was.fov, now.fov, t) : 0;
      const fov = (fovDeg + sprintFov) * view.fovScale;
      if (camera.fov !== fov) {
        camera.fov = fov;
        camera.updateProjectionMatrix();
      }
    },
    debugInfo: () => ({
      position: [player.position.x, player.position.y, player.position.z].map((v) => v.toFixed(2)).join(' '),
      // `|| 0` turns "-0" into "0".
      yaw: `${Math.round(radToDeg(player.yaw)) || 0} deg`,
      pitch: `${Math.round(radToDeg(player.pitch)) || 0} deg`,
      speed: `${player.speed.toFixed(1)} m/s`,
      ground: player.grounded ? ctx.world.surfaceAt(player.position.x, player.position.z) : 'in the air',
    }),
  };
}

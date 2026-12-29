import { describe, expect, it } from 'vitest';
import type { InputAction } from '../core/contracts';
import { mouseAction } from './bindings';
import { InputCore, isLookOutlier } from './inputCore';

function playing(): InputCore {
  const input = new InputCore();
  input.setActive(true);
  input.pointerLocked = true;
  return input;
}

const look = (input: InputCore) => input.consumeLook({ dx: 0, dy: 0 });

describe('InputCore actions', () => {
  it('reports held actions and one press edge until endTick', () => {
    const input = playing();
    input.press('forward', 'KeyW');
    expect(input.isDown('forward')).toBe(true);
    expect(input.wasPressed('forward')).toBe(true);
    input.endTick();
    expect(input.wasPressed('forward')).toBe(false);
    expect(input.isDown('forward')).toBe(true);
    input.release('forward', 'KeyW');
    expect(input.isDown('forward')).toBe(false);
  });

  it('does not lose a click that starts and ends between two steps', () => {
    const input = playing();
    input.press('fire', 'mouse0');
    input.release('fire', 'mouse0');
    expect(input.isDown('fire')).toBe(false);
    expect(input.wasPressed('fire')).toBe(true);
    input.endTick();
    expect(input.wasPressed('fire')).toBe(false);
  });

  it('keeps an action held while any of its keys is held', () => {
    const input = playing();
    input.press('forward', 'KeyW');
    input.endTick();
    input.press('forward', 'ArrowUp');
    expect(input.wasPressed('forward')).toBe(false);
    input.release('forward', 'ArrowUp');
    expect(input.isDown('forward')).toBe(true);
  });

  it('treats virtual input like a key', () => {
    const input = playing();
    input.setVirtual('jump', true);
    expect(input.isDown('jump')).toBe(true);
    expect(input.wasPressed('jump')).toBe(true);
    input.setVirtual('jump', false);
    expect(input.isDown('jump')).toBe(false);
  });

  it('reports nothing unless active, and releases everything when play stops', () => {
    const input = new InputCore();
    input.press('forward', 'KeyW');
    input.addVirtualLook(5, 5);
    expect(input.isDown('forward')).toBe(false);
    input.setActive(true);
    expect(input.isDown('forward')).toBe(false);
    input.press('forward', 'KeyW');
    input.addVirtualLook(5, 5);
    input.setActive(false);
    input.setActive(true);
    expect(input.isDown('forward')).toBe(false);
    expect(input.wasPressed('forward')).toBe(false);
    expect(look(input)).toEqual({ dx: 0, dy: 0 });
  });

  it('hands shell actions over in every state and never holds them', () => {
    const input = new InputCore();
    const seen: InputAction[] = [];
    input.onShellAction = (action) => seen.push(action);
    input.press('toggleDebug', 'F3');
    input.setActive(true);
    input.setVirtual('cycleQuality', true);
    input.press('toggleMute', 'KeyM');
    expect(seen).toEqual(['toggleDebug', 'cycleQuality', 'toggleMute']);
    expect(input.wasPressed('toggleMute')).toBe(false); // or the sound system would switch it back
    expect(input.isDown('cycleQuality')).toBe(false);
  });
});

describe('InputCore look', () => {
  it('accumulates movement and clears it when consumed', () => {
    const input = playing();
    input.addMouseMove(10, -4);
    input.addMouseMove(5, -1);
    expect(look(input)).toEqual({ dx: 15, dy: -5 });
    expect(look(input)).toEqual({ dx: 0, dy: 0 });
  });

  it('ignores the mouse without pointer lock but accepts virtual movement', () => {
    const input = playing();
    input.pointerLocked = false;
    input.addMouseMove(10, 10);
    expect(look(input)).toEqual({ dx: 0, dy: 0 });
    input.addVirtualLook(10, 10);
    expect(look(input)).toEqual({ dx: 10, dy: 10 });
  });

  it('drops outliers', () => {
    const input = playing();
    input.addMouseMove(650, 0);
    input.addMouseMove(0, -900);
    input.addMouseMove(Number.NaN, 0);
    input.addMouseMove(3, 3);
    expect(look(input)).toEqual({ dx: 3, dy: 3 });
  });
});

describe('mouseAction', () => {
  it('aims with Ctrl+click on a Mac and fires with it elsewhere', () => {
    expect(mouseAction(0, false, true)).toBe('fire');
    expect(mouseAction(0, true, true)).toBe('ads');
    expect(mouseAction(0, true, false)).toBe('fire');
    expect(mouseAction(2, false, true)).toBe('ads');
    expect(mouseAction(2, true, true)).toBe('ads');
  });

  it('needs no middle button', () => {
    expect(mouseAction(1, false, false)).toBeUndefined();
  });
});

describe('isLookOutlier', () => {
  it('allows fast flicks and rejects jumps', () => {
    expect(isLookOutlier(300, -250)).toBe(false);
    expect(isLookOutlier(400, 400)).toBe(false);
    expect(isLookOutlier(401, 0)).toBe(true);
    expect(isLookOutlier(0, -401)).toBe(true);
  });
});

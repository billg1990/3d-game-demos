/** The plain-number parts: envelopes, volume, noise, the ceiling curve, measurements. */
import { describe, expect, it } from 'vitest';
import { createRng } from '../sim';
import { type Automation, dbToGain, type EnvelopeShape, volumeToGain, writeEnvelope } from './envelope';
import { ceilingCurve } from './master';
import { measure } from './measure';
import { BANK_RATE, brownNoise, crackleNoise, forestImpulse, makeLoop, pinkNoise, riverLoop } from './noise';
import { saturationCurve } from './patch';

const mean = (data: Float32Array) => data.reduce((sum, value) => sum + value, 0) / data.length;
const rms = (data: Float32Array) => Math.sqrt(data.reduce((sum, v) => sum + v * v, 0) / data.length);

function sine(frequency: number, seconds: number, level = 1): Float32Array {
  return Float32Array.from(
    { length: Math.round(seconds * 44100) },
    (_, i) => level * Math.sin((2 * Math.PI * frequency * i) / 44100),
  );
}

/** Records what is written to a parameter instead of playing it. */
function envelope(shape: EnvelopeShape, start = 0) {
  const points: Array<{ curve: 'set' | 'linear' | 'exponential'; value: number; time: number }> = [];
  const note = (curve: (typeof points)[number]['curve']) => (value: number, time: number) => {
    points.push({ curve, value, time });
    return param as AudioParam;
  };
  const param: Automation = {
    setValueAtTime: note('set'),
    linearRampToValueAtTime: note('linear'),
    exponentialRampToValueAtTime: note('exponential'),
  };
  return { points, length: writeEnvelope(param, shape, start) };
}

describe('envelope', () => {
  it('starts and ends at zero, in order, and peaks at its level', () => {
    for (const shape of [
      { attack: 0, decay: 0.05, level: 0.8 },
      { attack: 0.03, hold: 0.1, decay: 2, level: 1.4 },
    ]) {
      const { points, length } = envelope(shape);
      expect(points[0]).toMatchObject({ time: 0, value: 0, curve: 'set' });
      expect(points.at(-1)?.value).toBe(0);
      for (let i = 1; i < points.length; i++) expect(points[i]!.time).toBeGreaterThan(points[i - 1]!.time);
      expect(Math.max(...points.map(({ value }) => value))).toBe(shape.level);
      expect(points.at(-1)!.time).toBeCloseTo(length, 12);
      expect(length).toBeGreaterThanOrEqual(shape.attack + shape.decay);
    }
  });

  it('never ramps exponentially from or to zero, which WebAudio forbids', () => {
    const { points } = envelope({ attack: 0.01, decay: 0.1, level: 0.5 });
    points.forEach(({ curve, value }, i) => {
      if (curve === 'exponential') expect(Math.min(value, points[i - 1]!.value)).toBeGreaterThan(0);
    });
  });
});

describe('volume and curves', () => {
  it('maps the slider to a gain', () => {
    expect(volumeToGain(1, false)).toBe(1);
    expect(volumeToGain(0.5, false)).toBeCloseTo(0.25);
    expect(volumeToGain(0, false)).toBe(0);
    expect(volumeToGain(1, true)).toBe(0);
    expect(volumeToGain(Number.NaN, false)).toBe(0);
  });

  it('the ceiling is never crossed and quiet signals pass unchanged', () => {
    const ceiling = dbToGain(-1);
    const curve = ceilingCurve(ceiling);
    const middle = (curve.length - 1) / 2;
    expect(curve[middle]).toBe(0);
    expect(curve[middle + 256]).toBeCloseTo((256 / middle) * 4, 5); // 0.5 in, 0.5 out
    for (let i = 0; i < curve.length; i++) {
      expect(Math.abs(curve[i]!)).toBeLessThanOrEqual(ceiling + 1e-6);
      if (i > 0) expect(curve[i]!).toBeGreaterThanOrEqual(curve[i - 1]!);
      expect(curve[i]).toBeCloseTo(-curve[curve.length - 1 - i]!, 6);
    }
  });

  it('saturation keeps full scale at full scale', () => {
    const curve = saturationCurve(1.5);
    expect(curve[1024]).toBe(0);
    expect(curve[1024 + 256]).toBeCloseTo(1, 5);
  });
});

describe('noise', () => {
  const rng = () => createRng(5);
  it('has no offset and a known peak', () => {
    for (const data of [pinkNoise(30000, rng()), brownNoise(30000, rng()), crackleNoise(30000, rng())]) {
      expect(Math.abs(mean(data))).toBeLessThan(1e-3);
      expect(rms(data)).toBeGreaterThan(0.02);
    }
  });

  it('is the same for the same seed', () => {
    expect(pinkNoise(500, rng())).toEqual(pinkNoise(500, rng()));
  });

  it('loops without a jump', () => {
    const loop = makeLoop(brownNoise(20000, rng()), 2000);
    expect(loop).toHaveLength(18000);
    let largestStep = 0;
    for (let i = 1; i < loop.length; i++) {
      largestStep = Math.max(largestStep, Math.abs(loop[i]! - loop[i - 1]!));
    }
    expect(Math.abs(loop[0]! - loop.at(-1)!)).toBeLessThanOrEqual(largestStep);
  });

  it('the river loop has the asked length and stays within full scale', () => {
    const river = riverLoop(1, rng());
    expect(river).toHaveLength(BANK_RATE);
    expect(river.reduce((peak, v) => Math.max(peak, Math.abs(v)), 0)).toBeCloseTo(0.9, 5);
  });

  it('the forest answers late, differently per ear, and falls silent', () => {
    const [left, right] = forestImpulse(44100, 0.9, rng());
    expect(left).toHaveLength(39690);
    expect(rms(left.subarray(0, 700))).toBeLessThan(0.05);
    expect(rms(left.subarray(800, 6000))).toBeGreaterThan(0.05);
    expect(rms(left.subarray(39000))).toBeLessThan(1e-3);
    expect(left).not.toEqual(right);
  });
});

describe('measure', () => {
  it('describes a sine correctly', () => {
    const result = measure([sine(1000, 1, 0.5)], 44100);
    expect(result.peakDb).toBeCloseTo(-6.02, 1);
    expect(result.rmsDb).toBeCloseTo(-9.03, 1);
    expect(result.centroidHz).toBeGreaterThan(980);
    expect(result.centroidHz).toBeLessThan(1020);
    expect(Math.abs(result.offset)).toBeLessThan(1e-4);
    expect(result.endsSilent).toBe(false);
  });

  it('weights like an ear: 1 kHz almost unchanged, rumble far quieter', () => {
    // BS.1770 gives +0.7 dB at 1 kHz.
    expect(measure([sine(1000, 0.5)], 44100).loudDb).toBeCloseTo(-3 + 0.7, 0);
    expect(measure([sine(25, 0.5)], 44100).loudDb).toBeLessThan(-10);
  });

  it('finds the loudest moment and the end', () => {
    const data = new Float32Array(44100);
    data.set(sine(500, 0.1), 22050);
    const result = measure([data], 44100);
    expect(result.loudestAt).toBeGreaterThan(0.5);
    expect(result.loudestAt).toBeLessThan(0.6);
    expect(result.decaySeconds).toBeCloseTo(0.6, 1);
    expect(result.endsSilent).toBe(true);
    expect(measure([new Float32Array(1000)], 44100).peakDb).toBe(-140);
  });
});

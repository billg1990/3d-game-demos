/**
 * The raw material: arrays of noise that the sounds filter and shape, the river loop and the
 * impulse response of the forest. Plain numbers, computed once while the game loads.
 */
import type { Rng } from '../core/contracts';

/** Sample rate of the prepared arrays. The browser converts when its output runs at another rate. */
export const BANK_RATE = 44100;

export type NoiseColour = 'white' | 'pink' | 'brown' | 'crackle';

/** Equal energy at all frequencies. */
export function whiteNoise(length: number, rng: Rng): Float32Array {
  const data = new Float32Array(length);
  for (let i = 0; i < length; i++) data[i] = rng.next() * 2 - 1;
  return data;
}

/** 3 dB less per octave: most natural noises (Paul Kellet's filter). */
export function pinkNoise(length: number, rng: Rng): Float32Array {
  const data = new Float32Array(length);
  let [a, b, c, d, e, f, g] = [0, 0, 0, 0, 0, 0, 0];
  for (let i = 0; i < length; i++) {
    const white = rng.next() * 2 - 1;
    a = 0.99886 * a + white * 0.0555179;
    b = 0.99332 * b + white * 0.0750759;
    c = 0.969 * c + white * 0.153852;
    d = 0.8665 * d + white * 0.3104856;
    e = 0.55 * e + white * 0.5329522;
    f = -0.7616 * f - white * 0.016898;
    data[i] = a + b + c + d + e + f + g + white * 0.5362;
    g = white * 0.115926;
  }
  return normalize(removeOffset(data), 1);
}

/** 6 dB less per octave: rumble. */
export function brownNoise(length: number, rng: Rng): Float32Array {
  const data = new Float32Array(length);
  let level = 0;
  for (let i = 0; i < length; i++) {
    level = level * 0.996 + (rng.next() * 2 - 1) * 0.06;
    data[i] = level;
  }
  return normalize(removeOffset(data), 1);
}

/** Separate tiny ticks at random moments: grit under a boot, breaking twigs, spray. */
export function crackleNoise(length: number, rng: Rng, ticksPerSecond = 220): Float32Array {
  const data = new Float32Array(length);
  const count = Math.round((length / BANK_RATE) * ticksPerSecond);
  for (let n = 0; n < count; n++) {
    const start = Math.floor(rng.next() * length);
    // Many small ticks and few large ones.
    const level = rng.next() ** 3 * (rng.next() < 0.5 ? -1 : 1);
    const life = rng.range(12, 60);
    const steps = Math.floor(life * 5);
    for (let i = 0; i < steps; i++) {
      const at = (start + i) % length;
      data[at] = data[at]! + level * Math.exp(-i / life) * (rng.next() * 2 - 1);
    }
  }
  // The ticks are so sparse that at a peak of 1 they would drown next to steady noise.
  return normalize(removeOffset(data), 2.5);
}

/** Blends the end into the beginning, so that the array can repeat without a click. */
export function makeLoop(data: Float32Array, fade: number): Float32Array {
  const length = data.length - fade;
  const loop = data.slice(0, length);
  for (let i = 0; i < fade; i++) {
    const t = (i + 0.5) / fade;
    // Equal-power blend: the two parts are unrelated noise.
    loop[i] = data[i]! * Math.sin((t * Math.PI) / 2) + data[length + i]! * Math.cos((t * Math.PI) / 2);
  }
  return loop;
}

/**
 * A few seconds of a small river that repeat seamlessly: soft rushing water plus many bubbles.
 * A bubble is a short ringing tone whose pitch rises a little; that is what makes water gurgle.
 */
export function riverLoop(seconds: number, rng: Rng): Float32Array {
  const length = Math.round(seconds * BANK_RATE);
  const fade = Math.round(0.5 * BANK_RATE);
  const rush = makeLoop(pinkNoise(length + fade, rng), fade);
  const data = new Float32Array(length);
  // Rush: pink noise without the rumble below about 450 Hz.
  const coefficient = Math.exp((-2 * Math.PI * 450) / BANK_RATE);
  let low = 0;
  for (let i = 0; i < length * 2; i++) {
    const at = i % length;
    low = low * coefficient + rush[at]! * (1 - coefficient);
    if (i >= length) data[at] = (rush[at]! - low) * 0.3;
  }
  const bubbles = Math.round(seconds * 130);
  for (let n = 0; n < bubbles; n++) {
    const start = Math.floor(rng.next() * length);
    const frequency = 380 * 2 ** (rng.next() * 2.6);
    const life = (rng.range(6, 16) / frequency) * BANK_RATE;
    const level = 0.24 * rng.next() ** 1.5 * Math.sqrt(500 / frequency);
    const rise = rng.range(0.05, 0.5) / (life * 5);
    const steps = Math.floor(life * 6);
    let phase = 0;
    for (let i = 0; i < steps; i++) {
      phase += (2 * Math.PI * frequency * (1 + rise * i)) / BANK_RATE;
      const shape = Math.min(i / 60, 1) * Math.exp(-i / life);
      const at = (start + i) % length;
      data[at] = data[at]! + level * shape * Math.sin(phase);
    }
  }
  return normalize(removeOffset(data), 0.9);
}

/**
 * What a forest clearing answers to a sharp sound: a few separate echoes from trunks and the tree
 * line, then a soft tail that loses its high tones first. One array per ear, unrelated noise.
 */
export function forestImpulse(sampleRate: number, seconds: number, rng: Rng): [Float32Array, Float32Array] {
  const length = Math.round(seconds * sampleRate);
  const channels: [Float32Array, Float32Array] = [new Float32Array(length), new Float32Array(length)];
  const echoes = [0.019, 0.031, 0.047, 0.071, 0.104, 0.149, 0.212].map((time) => ({
    time,
    side: rng.range(-0.8, 0.8),
    level: 0.75 * Math.exp(-time * 9),
  }));
  channels.forEach((data, ear) => {
    let smooth = 0;
    for (let i = 0; i < length; i++) {
      const time = i / sampleRate;
      const progress = time / seconds;
      // The tail builds up over the first 40 ms and is 60 dB down at the end.
      const level = 0.3 * Math.min(time / 0.04, 1) * Math.exp(-6.9 * progress) * (1 - progress);
      const cutoff = 4200 * Math.exp(-3.2 * progress) + 350;
      const k = 1 - Math.exp((-2 * Math.PI * cutoff) / sampleRate);
      smooth += k * (rng.next() * 2 - 1 - smooth);
      // Dividing by sqrt(k) keeps the loudness while the filter closes.
      data[i] = (smooth / Math.sqrt(k)) * level;
    }
    for (const { time, side, level } of echoes) {
      const start = Math.round((time + (ear === 0 ? side : -side) * 0.0004) * sampleRate);
      const loudness = level * (1 + (ear === 0 ? -side : side) * 0.5);
      // Bark and leaves scatter the echo: a 3 ms puff of noise, not a single spike.
      const width = Math.round(0.003 * sampleRate);
      for (let i = 0; i < width && start + i < length; i++) {
        data[start + i] = data[start + i]! + loudness * Math.exp((-4 * i) / width) * (rng.next() * 2 - 1);
      }
    }
    removeOffset(data);
  });
  return channels;
}

function removeOffset(data: Float32Array): Float32Array {
  let sum = 0;
  for (const value of data) sum += value;
  const mean = sum / Math.max(data.length, 1);
  for (let i = 0; i < data.length; i++) data[i] = data[i]! - mean;
  return data;
}

function normalize(data: Float32Array, peak: number): Float32Array {
  let highest = 0;
  for (const value of data) highest = Math.max(highest, Math.abs(value));
  if (highest === 0) return data;
  const scale = peak / highest;
  for (let i = 0; i < data.length; i++) data[i] = data[i]! * scale;
  return data;
}

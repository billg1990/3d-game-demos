/** What a bullet does to the world: wood, stone, soil, water, leaves and the steel targets. */
import type { Mode } from '../patch';
import type { SoundDef } from './types';

/**
 * Ringing modes of a free steel plate. The ratios are those of a free circular plate (roots of the
 * plate equation: 5.25, 9.08, 12.23, 20.5, 21.6, 33.1, 35.3, 38.5, 52.9 over the lowest); they are not whole
 * numbers, which is what makes steel sound like steel and not like a string.
 */
const PLATE_RATIOS = [1, 1.73, 2.33, 3.91, 4.11, 6.3, 6.72, 7.33, 10.08];

/** `hardness` 0..1 decides how much of the energy goes into the high modes. */
function plateModes(base: number, longest: number, hardness: number, damping = 0.55): Mode[] {
  return PLATE_RATIOS.map((ratio, i) => ({
    frequency: base * ratio,
    // High modes start weaker (less so for a hard hit) and die sooner.
    level: (0.55 + 0.2 * Math.sin(i * 2.4)) * ratio ** (-0.85 + 0.55 * hardness),
    decay: longest * ratio ** -damping,
  }));
}

export const IMPACT_SOUNDS = {
  'impact.wood': {
    category: 'impact',
    db: 1,
    echo: 0.2,
    render(p) {
      // A trunk is a heavily damped block: two or three dull tones that last 60 ms.
      p.ring([
        { frequency: 210, level: 0.8, decay: 0.09 },
        { frequency: 415, level: 0.55, decay: 0.06 },
        { frequency: 790, level: 0.25, decay: 0.035 },
      ]);
      p.noise({
        colour: 'pink',
        decay: 0.05,
        level: 1,
        filters: [{ type: 'lowpass', frequency: 2600, to: 500 }],
      });
      // Splinters.
      p.noise({
        colour: 'crackle',
        at: 0.012,
        attack: 0.004,
        decay: 0.16,
        level: 0.75,
        filters: [{ type: 'bandpass', frequency: 2400, q: 0.7 }],
      });
    },
  },
  'impact.rock': {
    category: 'impact',
    db: 0,
    echo: 0.3,
    render(p) {
      p.noise({
        colour: 'white',
        attack: 0.0005,
        decay: 0.03,
        level: 1,
        filters: [{ type: 'bandpass', frequency: 4200, to: 2800, q: 0.8 }],
      });
      p.ring([
        { frequency: 1850, level: 0.3, decay: 0.03 },
        { frequency: 2930, level: 0.22, decay: 0.025 },
      ]);
      p.noise({
        colour: 'crackle',
        at: 0.02,
        attack: 0.01,
        decay: 0.2,
        level: 0.5,
        filters: [{ type: 'highpass', frequency: 2200 }],
      });
    },
  },
  /** The bullet flies on, tumbling: a whine that falls and fades. */
  ricochet: {
    category: 'impact',
    db: -15,
    echo: 0.5,
    render(p) {
      const top = 2700 + p.variation.random() * 900;
      p.tone({ frequency: top, to: top * 0.36, attack: 0.02, hold: 0.06, decay: 0.55, level: 0.5 });
      p.tone({
        type: 'triangle',
        frequency: top * 1.013,
        to: top * 0.372,
        attack: 0.03,
        decay: 0.45,
        level: 0.3,
      });
      p.noise({
        colour: 'white',
        attack: 0.015,
        decay: 0.4,
        level: 0.6,
        filters: [{ type: 'bandpass', frequency: top * 1.4, to: top * 0.5, q: 7 }],
      });
    },
  },
  'impact.dirt': {
    category: 'impact',
    db: 1,
    echo: 0.12,
    render(p) {
      p.tone({ frequency: 135, to: 62, glide: 0.06, attack: 0.002, decay: 0.09, level: 0.8 });
      p.noise({
        colour: 'pink',
        attack: 0.002,
        decay: 0.1,
        level: 1,
        filters: [{ type: 'lowpass', frequency: 1500, to: 320 }],
      });
      // Crumbs falling back.
      p.noise({
        colour: 'crackle',
        at: 0.06,
        attack: 0.03,
        decay: 0.2,
        level: 0.22,
        filters: [{ type: 'bandpass', frequency: 1700, q: 0.6 }],
      });
    },
  },
  'impact.water': {
    category: 'impact',
    db: 0,
    echo: 0.15,
    render(p) {
      p.tone({ frequency: 300, to: 820, glide: 0.07, attack: 0.004, decay: 0.09, level: 0.65 });
      p.noise({
        colour: 'white',
        attack: 0.006,
        decay: 0.26,
        level: 0.7,
        filters: [{ type: 'bandpass', frequency: 2300, to: 1100, q: 0.5 }],
      });
      p.noise({
        colour: 'crackle',
        at: 0.09,
        attack: 0.05,
        decay: 0.3,
        level: 0.4,
        filters: [{ type: 'bandpass', frequency: 3200, q: 0.7 }],
      });
    },
  },
  'impact.foliage': {
    category: 'impact',
    db: -3,
    echo: 0.08,
    render(p) {
      p.noise({
        colour: 'white',
        attack: 0.008,
        decay: 0.22,
        level: 0.55,
        filters: [
          { type: 'bandpass', frequency: 3300, to: 2300, q: 0.6 },
          { type: 'lowpass', frequency: 6500 },
        ],
      });
      p.noise({
        colour: 'crackle',
        attack: 0.01,
        decay: 0.26,
        level: 0.6,
        filters: [
          { type: 'highpass', frequency: 1500 },
          { type: 'lowpass', frequency: 5000 },
        ],
      });
    },
  },
  /** Steel that is not a target's plate: the stands. */
  'impact.metal': {
    category: 'impact',
    db: -5,
    echo: 0.2,
    render(p) {
      p.ring(plateModes(1150, 0.16, 0.7));
      p.noise({
        colour: 'white',
        attack: 0.0005,
        decay: 0.015,
        level: 0.6,
        filters: [{ type: 'highpass', frequency: 2500 }],
      });
    },
  },
  /**
   * 50 cm of 12 mm steel on chains. The lowest mode of such a plate is about
   * 5.25 * thickness / (2 PI radius^2) * 1540 m/s = 250 Hz. A larger one rings lower; by the root of its
   * size only, because laptop speakers have little below 200 Hz.
   */
  'target.gong': {
    category: 'target',
    db: 4,
    echo: 0.35,
    render(p, { intensity, size = 1 }) {
      const strike = 0.35 + 0.65 * intensity;
      const modes = plateModes(250 / Math.sqrt(size), 2.4, intensity);
      p.ring(modes, { level: 0.36 * strike });
      // No plate is perfectly even: its lowest modes come in pairs that beat slowly.
      p.ring(
        modes.slice(0, 4).map((mode) => ({ ...mode, frequency: mode.frequency * 1.0045 })),
        { level: 0.22 * strike },
      );
      p.noise({
        colour: 'white',
        attack: 0.0005,
        decay: 0.022,
        level: 0.8 * strike,
        filters: [{ type: 'bandpass', frequency: 3400, q: 0.6 }],
      });
      p.noise({
        colour: 'pink',
        attack: 0.001,
        decay: 0.05,
        level: 0.5 * strike,
        filters: [{ type: 'lowpass', frequency: 700 }],
      });
    },
  },
  'target.plate': {
    category: 'target',
    db: 4,
    echo: 0.3,
    render(p, { intensity }) {
      const strike = 0.4 + 0.6 * intensity;
      // Standing on a hinge and leaning on its stop, it cannot ring for long.
      p.ring(plateModes(340, 0.42, intensity * 0.8, 0.4), { level: 0.45 * strike });
      p.noise({
        colour: 'white',
        attack: 0.0005,
        decay: 0.03,
        level: 0.8 * strike,
        filters: [{ type: 'bandpass', frequency: 2300, q: 0.7 }],
      });
      p.tone({ frequency: 190, to: 110, attack: 0.002, decay: 0.09, level: 0.5 * strike });
    },
  },
  'target.plate_fall': {
    category: 'target',
    db: -1,
    echo: 0.25,
    render(p) {
      p.tone({ frequency: 120, to: 70, glide: 0.06, attack: 0.002, decay: 0.12, level: 0.8 });
      p.noise({
        colour: 'pink',
        attack: 0.002,
        decay: 0.09,
        level: 0.8,
        filters: [{ type: 'lowpass', frequency: 1100 }],
      });
      p.ring(plateModes(340, 0.24, 0.3, 0.4), { level: 0.2 });
      p.ring(plateModes(340, 0.16, 0.3, 0.4), { at: 0.11, level: 0.07 });
    },
  },
  'target.spinner': {
    category: 'target',
    db: -3,
    echo: 0.3,
    render(p, { intensity }) {
      const strike = 0.45 + 0.55 * intensity;
      p.ring(
        [
          { frequency: 1480, level: 0.6, decay: 0.75 },
          { frequency: 1488, level: 0.3, decay: 0.7 },
          { frequency: 2870, level: 0.42, decay: 0.5 },
          { frequency: 4080, level: 0.3, decay: 0.36 },
          { frequency: 5630, level: 0.16, decay: 0.22 },
        ],
        { level: 0.6 * strike },
      );
      p.noise({
        colour: 'white',
        attack: 0.0005,
        decay: 0.014,
        level: 0.6 * strike,
        filters: [{ type: 'highpass', frequency: 2600 }],
      });
    },
  },
} satisfies Record<string, SoundDef>;

/** The player: footsteps on every kind of ground, jumping, landing. */
import type { Patch } from '../patch';
import type { SoundDef, SoundParams } from './types';

/** The two boots differ by a few percent, as they do on every real walker. */
const side = (foot: 0 | 1) => (foot === 0 ? 1 : 0.92);

/** The weight arriving: a low, very short tone plus soft noise. Laptop speakers play little of the
 *  tone, so the noise has to carry the step on its own. */
function thud(p: Patch, foot: 0 | 1, level: number, { frequency = 105, soft = 420, boom = 1 } = {}): void {
  const s = side(foot);
  p.tone({
    frequency: frequency * s,
    to: frequency * 0.6 * s,
    attack: 0.006,
    decay: 0.09,
    level: level * boom,
  });
  p.noise({
    colour: 'pink',
    attack: 0.005,
    decay: 0.075,
    level: level * (2.1 - boom),
    filters: [{ type: 'lowpass', frequency: soft * s }],
  });
}

const step = (
  db: number,
  render: (p: Patch, params: SoundParams, s: number) => void,
  echo = 0,
): SoundDef => ({
  category: 'footstep',
  db,
  echo,
  render: (p, params) => render(p, params, side(params.foot)),
});

export const BODY_SOUNDS = {
  'step.grass': step(-7, (p, { foot, intensity }, s) => {
    thud(p, foot, 0.22 + 0.12 * intensity, { frequency: 120, soft: 600 });
    // Blades brushing the boot: starts before the weight is down and ends after it.
    p.noise({
      colour: 'pink',
      attack: 0.03,
      decay: 0.16,
      level: 0.55,
      filters: [
        { type: 'highpass', frequency: 500 },
        { type: 'lowpass', frequency: 2100 * s, to: 1300 },
      ],
    });
    p.noise({
      colour: 'crackle',
      at: 0.015,
      attack: 0.02,
      decay: 0.12,
      level: 0.12,
      filters: [{ type: 'bandpass', frequency: 1900 * s, q: 0.7 }],
    });
  }),
  'step.dirt': step(-2, (p, { foot, intensity }, s) => {
    thud(p, foot, 0.26 + 0.14 * intensity, { frequency: 130, soft: 1700, boom: 0.55 });
    p.noise({
      colour: 'crackle',
      at: 0.008,
      attack: 0.012,
      decay: 0.13,
      level: 0.5,
      filters: [{ type: 'bandpass', frequency: 1700 * s, q: 0.6 }],
    });
  }),
  'step.rock': step(
    -5,
    (p, { intensity }, s) => {
      // A hard sole on stone: heel, then toe.
      const level = 0.7 + 0.3 * intensity;
      for (const [at, part] of [
        [0, 1],
        [0.045, 0.45],
      ] as const) {
        p.noise({
          colour: 'pink',
          at,
          attack: 0.001,
          decay: 0.035,
          level: level * part,
          filters: [{ type: 'bandpass', frequency: 1500 * s, q: 0.8 }],
        });
        p.tone({
          frequency: 330 * s,
          to: 210 * s,
          at,
          attack: 0.001,
          decay: 0.04,
          level: 0.5 * level * part,
        });
      }
      p.noise({
        colour: 'crackle',
        at: 0.02,
        attack: 0.01,
        decay: 0.09,
        level: 0.2,
        filters: [{ type: 'highpass', frequency: 2400 }],
      });
    },
    0.05,
  ),
  'step.sand': step(-6, (p, { foot, intensity }, s) => {
    thud(p, foot, 0.2 + 0.1 * intensity, { frequency: 105, soft: 450 });
    p.noise({
      colour: 'crackle',
      speed: 1.6,
      attack: 0.03,
      hold: 0.03,
      decay: 0.16,
      level: 0.75,
      filters: [
        { type: 'bandpass', frequency: 2300 * s, to: 1500 * s, q: 0.5 },
        { type: 'lowpass', frequency: 4200 },
      ],
    });
    p.noise({
      colour: 'pink',
      attack: 0.035,
      decay: 0.15,
      level: 0.35,
      filters: [{ type: 'bandpass', frequency: 1200 * s, q: 0.6 }],
    });
  }),
  'step.wood': step(
    -11,
    (p, { intensity }, s) => {
      // Planks over a hollow: two low tones that ring for a tenth of a second.
      const level = 0.75 + 0.25 * intensity;
      p.ring(
        [
          { frequency: 128 * s, level: 0.75, decay: 0.16 },
          { frequency: 231 * s, level: 0.5, decay: 0.12 },
          { frequency: 447 * s, level: 0.22, decay: 0.06 },
        ],
        { level, attack: 0.002 },
      );
      p.noise({
        colour: 'pink',
        attack: 0.0015,
        decay: 0.035,
        level: 0.7 * level,
        filters: [{ type: 'lowpass', frequency: 1800 }],
      });
    },
    0.08,
  ),
  'step.wade': step(-5, (p, { intensity }, s) => {
    const level = 0.7 + 0.3 * intensity;
    p.noise({
      colour: 'pink',
      attack: 0.05,
      hold: 0.04,
      decay: 0.26,
      level: 0.8 * level,
      filters: [{ type: 'bandpass', frequency: 700 * s, to: 1500 * s, q: 0.7 }],
    });
    p.noise({
      colour: 'crackle',
      at: 0.08,
      attack: 0.05,
      decay: 0.26,
      level: 0.35 * level,
      filters: [{ type: 'bandpass', frequency: 2600, q: 0.6 }],
    });
    // Water closing behind the leg.
    for (const [at, frequency] of [
      [0.1, 430],
      [0.17, 610],
    ] as const) {
      const f = frequency * (0.85 + 0.3 * p.variation.random());
      p.tone({ frequency: f, to: f * 1.7, at, attack: 0.008, decay: 0.07, level: 0.22 * level });
    }
  }),
  jump: {
    category: 'body',
    db: -9,
    echo: 0,
    render(p) {
      p.noise({
        colour: 'pink',
        attack: 0.05,
        decay: 0.2,
        level: 0.75,
        filters: [{ type: 'bandpass', frequency: 700, to: 1400, q: 0.6 }],
      });
      // Loose gear.
      p.noise({
        colour: 'crackle',
        at: 0.04,
        attack: 0.02,
        decay: 0.1,
        level: 0.3,
        filters: [{ type: 'bandpass', frequency: 3000, q: 1 }],
      });
    },
  },
  land: {
    category: 'body',
    db: -8,
    echo: 0.05,
    render(p, { intensity }) {
      const level = 0.4 + 0.6 * intensity;
      p.tone({ frequency: 104, to: 52, attack: 0.004, decay: 0.16, level: level * 0.8 });
      p.noise({
        colour: 'pink',
        attack: 0.003,
        decay: 0.12,
        level: level * 1.7,
        filters: [{ type: 'lowpass', frequency: 1500, to: 320 }],
      });
      p.noise({
        colour: 'crackle',
        at: 0.02,
        attack: 0.015,
        decay: 0.13,
        level: level * 0.3,
        filters: [{ type: 'bandpass', frequency: 1800, q: 0.6 }],
      });
    },
  },
  splash: {
    category: 'body',
    db: -5,
    echo: 0.08,
    render(p, { intensity }) {
      const level = 0.45 + 0.55 * intensity;
      p.noise({
        colour: 'white',
        attack: 0.02,
        hold: 0.03,
        decay: 0.42,
        level: 0.5 * level,
        filters: [{ type: 'bandpass', frequency: 1700, to: 900, q: 0.5 }],
      });
      p.noise({
        colour: 'crackle',
        at: 0.12,
        attack: 0.08,
        decay: 0.42,
        level: 0.4 * level,
        filters: [{ type: 'bandpass', frequency: 2800, q: 0.6 }],
      });
      p.tone({ frequency: 210, to: 520, at: 0.05, attack: 0.02, decay: 0.12, level: 0.3 * level });
    },
  },
  'ui.start': {
    category: 'ui',
    db: -22,
    echo: 0,
    render(p) {
      p.tone({ frequency: 880, attack: 0.004, decay: 0.05, level: 0.6 });
      p.tone({ frequency: 1320, at: 0.05, attack: 0.004, decay: 0.08, level: 0.5 });
    },
  },
} satisfies Record<string, SoundDef>;

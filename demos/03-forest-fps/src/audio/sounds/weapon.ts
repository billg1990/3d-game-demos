/** The rifle: firing, handling, reloading, spent casings. All sounds are made from noise and tones. */
import type { Patch } from '../patch';
import type { SoundDef } from './types';

/** Two hard parts meeting: a short noise tick, a few short metallic tones, an optional low knock. */
function clack(
  p: Patch,
  at: number,
  { pitch = 2600, level = 1, ring = 0.05, knock = 0 }: Partial<Record<'pitch' | 'level' | 'ring' | 'knock', number>>,
): void {
  p.noise({
    colour: 'white',
    at,
    decay: 0.016 + ring * 0.25,
    level: level * 0.8,
    filters: [{ type: 'bandpass', frequency: pitch * 1.15, q: 1.1 }],
  });
  p.ring(
    [
      { frequency: pitch, level: 0.3, decay: ring },
      { frequency: pitch * 1.47, level: 0.2, decay: ring * 0.8 },
      { frequency: pitch * 2.09, level: 0.13, decay: ring * 0.6 },
    ],
    { at, level },
  );
  if (knock > 0) {
    p.tone({ frequency: 290, to: 150, at, attack: 0.002, decay: 0.07, level: knock });
    p.noise({
      colour: 'pink',
      at,
      attack: 0.002,
      decay: 0.05,
      level: knock * 1.2,
      filters: [{ type: 'lowpass', frequency: 900 }],
    });
  }
}

/** One part sliding along another; the pitch of the scrape rises with the speed. */
function slide(
  p: Patch,
  at: number,
  length: number,
  { from = 1100, to = 2400, level = 0.4 }: Partial<Record<'from' | 'to' | 'level', number>> = {},
): void {
  p.noise({
    colour: 'pink',
    at,
    attack: length * 0.45,
    hold: length * 0.2,
    decay: length * 0.6,
    level,
    filters: [{ type: 'bandpass', frequency: from, to, q: 1.6 }],
  });
  p.noise({
    colour: 'crackle',
    at,
    attack: length * 0.3,
    hold: length * 0.3,
    decay: length * 0.5,
    level: level * 0.7,
    filters: [{ type: 'highpass', frequency: 1800 }],
  });
}

/** Sleeve and sling: a soft breath of noise. */
function cloth(p: Patch, at: number, length: number, level: number): void {
  p.noise({
    colour: 'pink',
    at,
    attack: length * 0.4,
    decay: length * 0.75,
    level,
    filters: [
      { type: 'bandpass', frequency: 750, to: 1500, q: 0.6 },
      { type: 'lowpass', frequency: 3800 },
    ],
  });
}

export const WEAPON_SOUNDS = {
  shot: {
    category: 'shot',
    db: -1,
    echo: 0.5,
    render(p) {
      // Everything of the blast goes through one saturating stage, which glues the layers together.
      const blast = p.drive(1.8);
      // Crack: 40 ms of bright noise. The low-pass closes quickly so that it does not hiss.
      p.noise({
        colour: 'white',
        attack: 0.0007,
        decay: 0.075,
        level: 0.85,
        filters: [
          { type: 'bandpass', frequency: 3000, to: 1900, q: 0.55 },
          { type: 'lowpass', frequency: 9000, to: 3500 },
        ],
        into: blast,
      });
      // Blast: the wide middle, which loses its top within a tenth of a second.
      p.noise({
        colour: 'pink',
        attack: 0.001,
        hold: 0.008,
        decay: 0.21,
        level: 1.3,
        filters: [{ type: 'lowpass', frequency: 3200, to: 260 }],
        into: blast,
      });
      // Body: the punch, a tone that drops from 165 to 58 Hz.
      p.tone({ frequency: 165, to: 58, glide: 0.08, attack: 0.0015, hold: 0.015, decay: 0.17, level: 0.95, into: blast });
      // Rumble that outlasts the rest.
      p.noise({
        colour: 'brown',
        attack: 0.006,
        decay: 0.36,
        level: 0.6,
        filters: [
          { type: 'highpass', frequency: 45 },
          { type: 'lowpass', frequency: 190 },
        ],
        into: blast,
      });
      // The bolt, 30 ms after the shot.
      clack(p, 0.03, { pitch: 3100, level: 0.12, ring: 0.045 });
    },
  },
  dryfire: {
    category: 'weapon',
    db: -10,
    echo: 0.03,
    render(p) {
      clack(p, 0, { pitch: 2300, level: 0.6, ring: 0.035, knock: 0.16 });
      clack(p, 0.022, { pitch: 3400, level: 0.18, ring: 0.02 });
    },
  },
  'reload.start': {
    category: 'weapon',
    db: -13,
    echo: 0.03,
    render(p) {
      cloth(p, 0, 0.26, 0.75);
      cloth(p, 0.14, 0.2, 0.4);
      clack(p, 0.11, { pitch: 1900, level: 0.05, ring: 0.03 });
    },
  },
  'reload.mag_out': {
    category: 'weapon',
    db: -9,
    echo: 0.05,
    render(p) {
      clack(p, 0, { pitch: 2500, level: 0.5, ring: 0.03, knock: 0.1 });
      slide(p, 0.02, 0.15, { from: 900, to: 2100, level: 0.6 });
      clack(p, 0.155, { pitch: 1450, level: 0.16, ring: 0.04, knock: 0.08 });
    },
  },
  'reload.mag_in': {
    category: 'weapon',
    db: -7,
    echo: 0.07,
    render(p) {
      slide(p, 0, 0.045, { from: 1700, to: 1100, level: 0.45 });
      clack(p, 0.04, { pitch: 1750, level: 0.7, ring: 0.06, knock: 0.55 });
      clack(p, 0.062, { pitch: 2900, level: 0.22, ring: 0.03 });
    },
  },
  'reload.charge': {
    category: 'weapon',
    db: -6,
    echo: 0.08,
    render(p) {
      // The event is the moment the handle is let go; the bolt is home 50 ms later.
      slide(p, 0, 0.05, { from: 1500, to: 3200, level: 0.5 });
      clack(p, 0.05, { pitch: 2200, level: 0.85, ring: 0.09, knock: 0.45 });
      clack(p, 0.072, { pitch: 3300, level: 0.2, ring: 0.05 });
    },
  },
  'reload.ready': {
    category: 'weapon',
    db: -17,
    echo: 0,
    render(p) {
      cloth(p, 0, 0.14, 0.6);
    },
  },
  draw: {
    category: 'weapon',
    db: -11,
    echo: 0.03,
    render(p) {
      cloth(p, 0, 0.34, 0.8);
      for (const [at, pitch, level] of [
        [0.12, 2700, 0.1],
        [0.19, 3300, 0.07],
        [0.33, 2100, 0.16],
      ] as const) {
        clack(p, at, { pitch, level, ring: 0.05 });
      }
    },
  },
  firemode: {
    category: 'weapon',
    db: -14,
    echo: 0.02,
    render(p) {
      clack(p, 0, { pitch: 3600, level: 0.5, ring: 0.02 });
      clack(p, 0.028, { pitch: 2700, level: 0.7, ring: 0.025, knock: 0.08 });
    },
  },
  /** Brass on rock or wood: a few bright bounces that come closer together. */
  'casing.hard': {
    category: 'casing',
    db: -19,
    echo: 0.08,
    render(p) {
      const brass = 4300 + p.variation.random() * 500;
      const bounces = [0, 0.085, 0.142, 0.18];
      bounces.forEach((at, i) => {
        const level = 0.62 ** i;
        const pitch = brass * (1 + (p.variation.random() - 0.5) * 0.05);
        p.ring(
          [
            { frequency: pitch, level: 0.5, decay: 0.12 },
            { frequency: pitch * 1.52, level: 0.35, decay: 0.09 },
            { frequency: pitch * 2.31, level: 0.18, decay: 0.05 },
          ],
          { at, level, attack: 0.0006 },
        );
      });
      p.noise({
        colour: 'white',
        decay: 0.008,
        level: 0.35,
        filters: [{ type: 'highpass', frequency: 3000 }],
      });
    },
  },
  'casing.soft': {
    category: 'casing',
    db: -24,
    echo: 0,
    render(p) {
      p.noise({
        colour: 'pink',
        attack: 0.002,
        decay: 0.045,
        level: 0.9,
        filters: [{ type: 'bandpass', frequency: 1300, q: 0.8 }],
      });
      p.tone({ frequency: 3900, attack: 0.001, decay: 0.03, level: 0.09 });
    },
  },
  'casing.water': {
    category: 'casing',
    db: -23,
    echo: 0,
    render(p) {
      p.tone({ frequency: 900, to: 1900, attack: 0.004, decay: 0.07, level: 0.7 });
      p.noise({
        colour: 'white',
        attack: 0.003,
        decay: 0.05,
        level: 0.25,
        filters: [{ type: 'bandpass', frequency: 2600, q: 0.8 }],
      });
    },
  },
} satisfies Record<string, SoundDef>;

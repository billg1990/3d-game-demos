/** The rifle: firing, handling, reloading, spent casings. All sounds are made from noise and tones. */
import type { Patch } from '../patch';
import type { SoundDef } from './types';

/** Two hard parts meeting: a short noise tick, a few short metallic tones, an optional low knock. */
function clack(
  p: Patch,
  at: number,
  {
    pitch = 2600,
    level = 1,
    ring = 0.05,
    knock = 0,
  }: Partial<Record<'pitch' | 'level' | 'ring' | 'knock', number>>,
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
    level: level * 0.4,
    filters: [
      { type: 'highpass', frequency: 1500 },
      { type: 'lowpass', frequency: 5000 },
    ],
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
    db: 1,
    echo: 0.45,
    render(p) {
      // Crack: bright noise, there at once and nearly gone after 30 ms. It bypasses the saturation
      // below, so it stands out as the peak. Its low-pass closes quickly so that it does not hiss.
      p.noise({
        colour: 'white',
        attack: 0.0006,
        decay: 0.075,
        level: 2.1,
        filters: [
          { type: 'bandpass', frequency: 2700, to: 1700, q: 0.5 },
          { type: 'lowpass', frequency: 9500, to: 3200 },
        ],
      });
      // The rest of the blast goes through one saturating stage, which glues the layers together.
      const blast = p.drive(1.5, p.gain(0.85, p.out));
      // Blast: the wide middle, which loses its top within a tenth of a second.
      p.noise({
        colour: 'pink',
        attack: 0.0008,
        hold: 0.012,
        decay: 0.36,
        level: 2.6,
        filters: [
          { type: 'highpass', frequency: 160 },
          { type: 'lowpass', frequency: 5200, to: 420 },
        ],
        into: blast,
      });
      // Body: the punch, a tone that drops from 170 to 60 Hz.
      p.tone({
        frequency: 170,
        to: 60,
        glide: 0.08,
        attack: 0.0015,
        hold: 0.02,
        decay: 0.17,
        level: 0.8,
        into: blast,
      });
      // Rumble that outlasts the rest.
      p.noise({
        colour: 'brown',
        attack: 0.006,
        decay: 0.34,
        level: 0.4,
        filters: [
          { type: 'highpass', frequency: 50 },
          { type: 'lowpass', frequency: 200 },
        ],
        into: blast,
      });
      // The bolt, 30 ms after the shot.
      clack(p, 0.03, { pitch: 3100, level: 0.16, ring: 0.045 });
    },
  },
  dryfire: {
    category: 'weapon',
    db: -5,
    echo: 0.03,
    render(p) {
      clack(p, 0, { pitch: 2300, level: 0.6, ring: 0.035, knock: 0.16 });
      clack(p, 0.022, { pitch: 3400, level: 0.18, ring: 0.02 });
    },
  },
  'reload.start': {
    category: 'weapon',
    db: -9,
    echo: 0.03,
    render(p) {
      cloth(p, 0, 0.26, 0.75);
      cloth(p, 0.14, 0.2, 0.4);
      clack(p, 0.11, { pitch: 1900, level: 0.05, ring: 0.03 });
    },
  },
  'reload.mag_out': {
    category: 'weapon',
    db: -2,
    echo: 0.05,
    render(p) {
      clack(p, 0, { pitch: 2500, level: 0.5, ring: 0.03, knock: 0.1 });
      slide(p, 0.02, 0.15, { from: 900, to: 2100, level: 0.6 });
      clack(p, 0.155, { pitch: 1450, level: 0.16, ring: 0.04, knock: 0.08 });
    },
  },
  'reload.mag_in': {
    category: 'weapon',
    db: -3,
    echo: 0.07,
    render(p) {
      slide(p, 0, 0.045, { from: 1700, to: 1100, level: 0.45 });
      clack(p, 0.04, { pitch: 1750, level: 0.7, ring: 0.06, knock: 0.55 });
      clack(p, 0.062, { pitch: 2900, level: 0.22, ring: 0.03 });
    },
  },
  'reload.charge': {
    category: 'weapon',
    db: -4,
    echo: 0.08,
    render(p) {
      // The event is the moment the handle is let go; the bolt is home 50 ms later.
      slide(p, 0, 0.05, { from: 1500, to: 3200, level: 0.5 });
      clack(p, 0.05, { pitch: 2200, level: 0.85, ring: 0.09, knock: 0.45 });
      clack(p, 0.072, { pitch: 3300, level: 0.2, ring: 0.05 });
    },
  },
  /* The finer moments of a reload, for rifles whose file names them. `intensity` is the force: 1 in a
   * reload, less when the rifle is only being looked at. */
  'reload.mag_touch': {
    category: 'weapon',
    db: -5,
    echo: 0.03,
    render(p, { intensity: f }) {
      // The new magazine meets the edge of the well and starts to slide in.
      clack(p, 0, { pitch: 1500, level: 0.35 * f, ring: 0.03, knock: 0.14 * f });
      slide(p, 0.015, 0.08, { from: 1000, to: 1700, level: 0.4 * f });
    },
  },
  'reload.seat': {
    category: 'weapon',
    db: -3,
    echo: 0.07,
    render(p, { intensity: f }) {
      clack(p, 0, { pitch: 1750, level: 0.7 * f, ring: 0.06, knock: 0.55 * f });
      clack(p, 0.022, { pitch: 2900, level: 0.22 * f, ring: 0.03 });
    },
  },
  'reload.handle_pull': {
    category: 'weapon',
    db: -5,
    echo: 0.04,
    render(p, { intensity: f }) {
      clack(p, 0, { pitch: 2700, level: 0.14 * f, ring: 0.02 });
      slide(p, 0, 0.13, { from: 1000, to: 2300, level: 0.55 * f });
    },
  },
  'reload.handle_back': {
    category: 'weapon',
    db: -5,
    echo: 0.05,
    render(p, { intensity: f }) {
      clack(p, 0, { pitch: 1900, level: 0.6 * f, ring: 0.04, knock: 0.25 * f });
    },
  },
  'reload.release': {
    category: 'weapon',
    db: -5,
    echo: 0.03,
    render(p, { intensity: f }) {
      slide(p, 0, 0.05, { from: 1500, to: 3200, level: 0.5 * f });
    },
  },
  'reload.bolt_home': {
    category: 'weapon',
    db: -4,
    echo: 0.08,
    render(p, { intensity: f }) {
      clack(p, 0, { pitch: 2200, level: 0.85 * f, ring: 0.09, knock: 0.45 * f });
      clack(p, 0.022, { pitch: 3300, level: 0.2 * f, ring: 0.05 });
    },
  },
  'reload.ready': {
    category: 'weapon',
    db: -12,
    echo: 0,
    render(p) {
      cloth(p, 0, 0.14, 0.6);
    },
  },
  draw: {
    category: 'weapon',
    db: -9,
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
  /** The stock comes to rest against the shoulder. */
  'draw.shoulder': {
    category: 'weapon',
    db: -9,
    echo: 0,
    render(p, { intensity: f }) {
      p.tone({ frequency: 190, to: 110, attack: 0.006, decay: 0.08, level: 0.35 * f });
      p.noise({
        colour: 'pink',
        attack: 0.006,
        decay: 0.08,
        level: 0.9 * f,
        filters: [{ type: 'lowpass', frequency: 1100 }],
      });
      clack(p, 0.012, { pitch: 1700, level: 0.08 * f, ring: 0.025 });
    },
  },
  /** One movement of the selector lever by hand, without the trigger group answering. */
  selector: {
    category: 'weapon',
    db: -9,
    echo: 0,
    render(p, { intensity: f }) {
      clack(p, 0, { pitch: 3300, level: 0.75 * f, ring: 0.022, knock: 0.06 * f });
    },
  },
  firemode: {
    category: 'weapon',
    db: -9,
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
    db: -16,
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
  /** An empty magazine falls: a dull box of thin sheet, two bounces. */
  'magazine.drop': {
    category: 'casing',
    db: -9,
    echo: 0.04,
    render(p, { intensity: f }) {
      for (const [at, part] of [
        [0, 1],
        [0.13, 0.4],
      ] as const) {
        clack(p, at, { pitch: 950, level: 0.45 * f * part, ring: 0.05, knock: 0.35 * part });
        p.noise({
          colour: 'pink',
          at,
          attack: 0.003,
          decay: 0.07,
          level: 0.7 * part,
          filters: [{ type: 'lowpass', frequency: 700 + 900 * f }],
        });
      }
    },
  },
  'magazine.water': {
    category: 'casing',
    db: -12,
    echo: 0,
    render(p) {
      p.tone({ frequency: 260, to: 620, attack: 0.008, decay: 0.14, level: 0.5 });
      p.noise({
        colour: 'white',
        attack: 0.006,
        decay: 0.2,
        level: 0.5,
        filters: [{ type: 'bandpass', frequency: 1500, to: 900, q: 0.5 }],
      });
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

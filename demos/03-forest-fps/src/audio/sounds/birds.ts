/** Three invented songbirds. A chirp is a pure, fast-gliding tone; the pattern makes the species. */
import type { SoundDef } from './types';

const bird = (render: SoundDef['render']): SoundDef => ({ category: 'bird', db: -24, echo: 0.6, render });

export const BIRD_SOUNDS = {
  /** Two clear falling notes, a little like a tit. */
  'bird.call': bird((p) => {
    const pairs = 2 + Math.floor(p.variation.random() * 2);
    for (let i = 0; i < pairs; i++) {
      const at = i * 0.34;
      p.tone({ frequency: 4350, to: 4200, at, attack: 0.012, hold: 0.05, decay: 0.09, level: 0.5 });
      p.tone({
        frequency: 3480,
        to: 3380,
        at: at + 0.15,
        attack: 0.012,
        hold: 0.06,
        decay: 0.1,
        level: 0.45,
      });
    }
  }),
  /** A quick run of dropping chirps. */
  'bird.run': bird((p) => {
    const notes = 4 + Math.floor(p.variation.random() * 4);
    for (let i = 0; i < notes; i++) {
      const top = 5200 * (1 - 0.035 * i) * (0.98 + 0.04 * p.variation.random());
      p.tone({
        frequency: top,
        to: top * 0.62,
        at: i * 0.098,
        attack: 0.006,
        hold: 0.012,
        decay: 0.05,
        level: 0.4 * (0.7 + 0.3 * Math.sin((Math.PI * (i + 1)) / (notes + 1))),
      });
    }
  }),
  /** One soft rising whistle and a short answer. */
  'bird.whistle': bird((p) => {
    p.tone({ frequency: 2350, to: 2900, attack: 0.05, hold: 0.12, decay: 0.16, level: 0.42 });
    p.tone({ frequency: 3300, to: 2650, at: 0.42, attack: 0.02, hold: 0.04, decay: 0.12, level: 0.36 });
  }),
} satisfies Record<string, SoundDef>;

import { describe, expect, it } from 'vitest';
import { Cues } from './cues';

const STEP = 1 / 60;

function record() {
  const heard: string[] = [];
  let step = 0;
  const cues = new Cues(
    {
      reload: [
        { name: 'mag_out', time: 0.4 },
        { name: 'something_new', time: 1.4167 },
        { name: 'mag_in', time: 1.4167 },
      ],
      fire: [
        { name: 'shot', time: 0 },
        { name: 'eject', time: 0.0333 },
      ],
      idle: [],
    },
    (clip, name) => heard.push(`${step} ${clip} ${name}`),
  );
  const run = (steps: number) => {
    for (let i = 0; i < steps; i += 1) {
      step += 1;
      cues.step(step * STEP, STEP);
    }
  };
  return { cues, heard, run, now: () => step * STEP };
}

describe('clip cues', () => {
  it('come once, in order, on the nearest step, whatever they are called', () => {
    const { cues, heard, run } = record();
    run(10);
    expect(heard).toEqual([]);
    cues.start('reload', 10 * STEP);
    run(200);
    expect(heard).toEqual(['34 reload mag_out', '95 reload something_new', '95 reload mag_in']);
  });

  it('stop when the clip is cut, and start over when it is started again', () => {
    const { cues, heard, run, now } = record();
    cues.start('reload', 0);
    run(30);
    cues.cut('reload');
    run(100);
    expect(heard).toEqual(['24 reload mag_out']);
    heard.length = 0;
    for (let shot = 0; shot < 3; shot += 1) {
      cues.start('fire', now());
      run(1); // cut short by the next shot before the casing leaves
    }
    run(5);
    expect(heard.filter((text) => text.endsWith('shot'))).toHaveLength(3);
    expect(heard.filter((text) => text.endsWith('eject'))).toHaveLength(1);
  });

  it('knows the names of a clip, and ignores clips it does not know', () => {
    const { cues } = record();
    expect(cues.namesOf('fire')).toEqual(['shot', 'eject']);
    expect(cues.namesOf('dance')).toEqual([]);
    cues.start('dance', 0);
    cues.cut('dance');
  });
});

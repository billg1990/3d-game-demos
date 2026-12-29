/** How many sounds of a kind may play at once. When a kind is full, its oldest sound makes room. */

export type VoiceCategory =
  'shot' | 'impact' | 'target' | 'casing' | 'weapon' | 'footstep' | 'body' | 'bird' | 'ui';

export const VOICE_LIMITS: Readonly<Record<VoiceCategory, number>> = {
  shot: 6,
  impact: 6,
  target: 6,
  casing: 4,
  weapon: 5,
  footstep: 4,
  body: 3,
  bird: 2,
  ui: 1,
};

export class VoicePool<Voice> {
  private readonly playing = new Map<VoiceCategory, Voice[]>();

  constructor(private readonly limits: Readonly<Record<VoiceCategory, number>> = VOICE_LIMITS) {}

  /** Adds a voice and returns the one that has to stop for it, or null. */
  add(category: VoiceCategory, voice: Voice): Voice | null {
    let voices = this.playing.get(category);
    if (!voices) this.playing.set(category, (voices = []));
    const stolen = voices.length >= this.limits[category] ? voices.shift() : undefined;
    voices.push(voice);
    return stolen ?? null;
  }

  /** Forgets a voice that ended by itself. Unknown (stolen) voices are ignored. */
  remove(category: VoiceCategory, voice: Voice): void {
    const voices = this.playing.get(category);
    const at = voices?.indexOf(voice) ?? -1;
    if (at >= 0) voices!.splice(at, 1);
  }

  count(category: VoiceCategory): number {
    return this.playing.get(category)?.length ?? 0;
  }

  /** Voices per category, only the categories that have been used. */
  counts(): Partial<Record<VoiceCategory, number>> {
    return Object.fromEntries([...this.playing].map(([category, voices]) => [category, voices.length]));
  }

  total(): number {
    let sum = 0;
    for (const voices of this.playing.values()) sum += voices.length;
    return sum;
  }

  all(): Voice[] {
    return [...this.playing.values()].flat();
  }
}

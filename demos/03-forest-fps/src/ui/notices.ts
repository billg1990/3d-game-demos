/** Short messages at the top of the picture, one at a time. Pure: the caller brings the clock. */

export const NOTICE_SECONDS = 2.5;

interface Notice {
  readonly key: string;
  text: string;
  readonly seconds: number;
}

export class NoticeQueue {
  private readonly waiting: Notice[] = [];
  private shown: Notice | null = null;
  private until = 0;

  /** Queues a message. A newer message with the same key takes the place of the older one, so
   *  pressing a key three times does not leave three messages waiting. */
  push(key: string, text: string, now: number, seconds = NOTICE_SECONDS): void {
    const queued = this.waiting.find((notice) => notice.key === key);
    if (this.shown?.key === key && now < this.until) this.show({ key, text, seconds }, now);
    else if (queued) queued.text = text;
    else this.waiting.push({ key, text, seconds });
  }

  /** Takes a message back that is no longer true. */
  remove(key: string): void {
    const index = this.waiting.findIndex((notice) => notice.key === key);
    if (index >= 0) this.waiting.splice(index, 1);
    if (this.shown?.key === key) this.shown = null;
  }

  /** The text to show at time `now`, or null. */
  current(now: number): string | null {
    if (this.shown && now >= this.until) this.shown = null;
    if (!this.shown) {
      const next = this.waiting.shift();
      if (next) this.show(next, now);
    }
    return this.shown?.text ?? null;
  }

  private show(notice: Notice, now: number): void {
    this.shown = notice;
    this.until = now + notice.seconds;
  }
}

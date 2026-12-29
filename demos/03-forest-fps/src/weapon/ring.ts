/**
 * Bookkeeping for a fixed number of slots that are used in turn: a new entry takes the oldest slot
 * when all are in use. Nothing is ever allocated after the start.
 */
export class Ring {
  private head = 0;
  private filled = 0;
  private limit: number;

  /** `size` slots exist; `limit` of them are in use (it can change with the quality setting). */
  constructor(
    readonly size: number,
    limit = size,
  ) {
    this.limit = this.valid(limit);
  }

  /** Slots written so far, up to the limit. Slots 0 .. count - 1 hold entries. */
  get count(): number {
    return this.filled;
  }

  get capacity(): number {
    return this.limit;
  }

  /** The slot for a new entry. */
  next(): number {
    const slot = this.head;
    this.head = (this.head + 1) % this.limit;
    this.filled = Math.min(this.filled + 1, this.limit);
    return slot;
  }

  /** How many more entries fit before this slot is written again. */
  remaining(slot: number): number {
    return (slot - this.head + this.limit) % this.limit;
  }

  clear(): void {
    this.head = 0;
    this.filled = 0;
  }

  /** Empties the ring when the number of usable slots changes. Returns whether it did. */
  setLimit(limit: number): boolean {
    const next = this.valid(limit);
    if (next === this.limit) return false;
    this.limit = next;
    this.clear();
    return true;
  }

  private valid(limit: number): number {
    return Math.min(Math.max(Math.floor(limit) || 1, 1), this.size);
  }
}

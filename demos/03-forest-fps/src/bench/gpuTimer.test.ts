import { describe, expect, it } from 'vitest';
import { GpuTimer, MOST_PENDING, type TimerGl } from './gpuTimer';

const TIME_ELAPSED = 0x88bf;
const DISJOINT = 0x8fbb;

interface FakeQuery {
  begun: boolean;
  ended: boolean;
  /** Nanoseconds, or null while the chip is still working. */
  answer: number | null;
  deleted: boolean;
}

/** A graphics chip that follows the extension's rules and complains when the timer breaks one. */
function fakeGl({ extension = true } = {}) {
  const queries: FakeQuery[] = [];
  let active: FakeQuery | null = null;
  const state = { disjoint: false, failIn: '' };
  const call = (name: string) => {
    if (state.failIn === name) throw new Error(`${name} failed`);
  };
  const gl = {
    QUERY_RESULT: 1,
    QUERY_RESULT_AVAILABLE: 2,
    getExtension: () => (extension ? { TIME_ELAPSED_EXT: TIME_ELAPSED, GPU_DISJOINT_EXT: DISJOINT } : null),
    createQuery: () => {
      call('createQuery');
      const query: FakeQuery = { begun: false, ended: false, answer: null, deleted: false };
      queries.push(query);
      return query;
    },
    beginQuery: (target: number, query: FakeQuery) => {
      call('beginQuery');
      if (target !== TIME_ELAPSED || active || query.deleted) throw new Error('rule broken: beginQuery');
      Object.assign(query, { begun: true, ended: false, answer: null });
      active = query;
    },
    endQuery: () => {
      if (!active) throw new Error('rule broken: endQuery without beginQuery');
      active.ended = true;
      active = null;
      call('endQuery');
    },
    deleteQuery: (query: FakeQuery) => {
      if (query.deleted) throw new Error('rule broken: deleted twice');
      query.deleted = true;
    },
    getParameter: () => {
      call('getParameter');
      const { disjoint } = state;
      state.disjoint = false; // reading resets it
      return disjoint;
    },
    getQueryParameter: (query: FakeQuery, what: number) => {
      call('getQueryParameter');
      if (!query.ended || query.deleted) throw new Error('rule broken: asked for a query that has not ended');
      if (what === 2) return query.answer !== null;
      if (query.answer === null) throw new Error('rule broken: waited for an answer');
      return query.answer;
    },
  };
  return { gl: gl as unknown as TimerGl, queries, state, isActive: () => active !== null };
}

function frame(timer: GpuTimer): void {
  timer.begin();
  timer.end();
}

describe('GpuTimer', () => {
  it('collects answers when they arrive, in order, and uses the queries again', () => {
    const { gl, queries } = fakeGl();
    const timer = new GpuTimer(gl);
    frame(timer);
    frame(timer);
    queries[1]!.answer = 7e6; // the later one first: it has to wait for its turn
    frame(timer);
    queries[0]!.answer = 5e6;
    frame(timer);
    for (let i = 0; i < 20; i += 1) {
      for (const query of queries) if (query.ended) query.answer ??= 6e6;
      frame(timer);
    }
    expect(timer.take().slice(0, 3)).toEqual([5, 7, 6]);
    expect(queries.length).toBeLessThanOrEqual(5);
  });

  it('asks no more than a dozen unanswered questions', () => {
    const { gl, queries, isActive } = fakeGl();
    const timer = new GpuTimer(gl);
    for (let i = 0; i < 50; i += 1) frame(timer);
    expect(queries).toHaveLength(MOST_PENDING);
    expect(isActive()).toBe(false);
    timer.dispose();
    expect(queries.every((query) => query.deleted)).toBe(true);
  });

  it('drops everything under way when the measurement was disturbed', () => {
    const { gl, queries, state } = fakeGl();
    const timer = new GpuTimer(gl);
    frame(timer);
    frame(timer);
    queries[0]!.answer = 5e6;
    state.disjoint = true;
    frame(timer);
    expect(queries.filter((query) => query.deleted)).toHaveLength(3);
    frame(timer);
    queries.at(-1)!.answer = 9e6;
    frame(timer);
    expect(timer.take()).toEqual([9]);
  });

  it('a new collection does not get late answers of the old one', () => {
    const { gl, queries } = fakeGl();
    const timer = new GpuTimer(gl);
    frame(timer);
    expect(timer.take()).toEqual([]);
    expect(queries[0]!.deleted).toBe(true);
    frame(timer);
    queries[1]!.answer = 4e6;
    frame(timer);
    expect(timer.take()).toEqual([4]);
  });

  it.each(['createQuery', 'beginQuery', 'endQuery', 'getParameter', 'getQueryParameter'])(
    'a failure in %s switches it off, cleans up and is not noticed outside',
    (name) => {
      const { gl, queries, state, isActive } = fakeGl();
      const timer = new GpuTimer(gl);
      frame(timer);
      queries[0]!.answer = 5e6;
      frame(timer);
      expect(timer.take()).toEqual([5]);
      state.failIn = name;
      frame(timer); // uses the free query
      frame(timer); // needs a new one
      state.failIn = '';
      expect(isActive()).toBe(false);
      expect(queries.every((query) => query.deleted)).toBe(true);
      const made = queries.length;
      for (let i = 0; i < 5; i += 1) frame(timer);
      expect(queries).toHaveLength(made); // it stays off
      expect(timer.take()).toEqual([]);
      timer.dispose();
    },
  );

  it('does nothing where the browser has no timer', () => {
    const { gl, queries } = fakeGl({ extension: false });
    const timer = new GpuTimer(gl);
    for (let i = 0; i < 5; i += 1) frame(timer);
    expect(timer.take()).toEqual([]);
    expect(queries).toHaveLength(0);
    timer.dispose();
  });
});

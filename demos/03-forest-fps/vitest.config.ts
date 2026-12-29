import { defineConfig } from 'vitest/config';

// Unit tests cover pure logic only and run in Node (no DOM, no WebGL).
export default defineConfig({
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
    maxWorkers: 2,
  },
});

import { defineConfig } from 'vitest/config'
import path from 'path'

// NOTE: In some environments (notably newer Node versions on macOS),
// the default worker pool (tinypool threads) can hit a stack overflow on shutdown.
// Using a single fork keeps tests stable without affecting runtime code.
export default defineConfig({
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    pool: 'threads',
    poolOptions: {
      threads: { singleThread: true },
    },
    fileParallelism: false,
  },
})


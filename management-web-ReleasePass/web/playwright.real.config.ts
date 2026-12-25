import { randomUUID } from 'node:crypto'
import { defineConfig } from '@playwright/test'

process.env.RELEASEPASS_TEST_RUN ??= randomUUID().replaceAll('-', '')

export default defineConfig({
  testDir: './e2e-real',
  outputDir: './test-results/real',
  globalTeardown: './e2e-real/teardown.ts',
  workers: 1,
  timeout: 180_000,
  expect: { timeout: 15_000 },
  use: {
    baseURL: 'http://127.0.0.1:4174',
    channel: process.env.PLAYWRIGHT_BROWSER_CHANNEL || undefined,
  },
  webServer: [
    {
      command: 'uv run --directory ../backend --no-sync python ../web/e2e-real/backend.py serve',
      url: 'http://127.0.0.1:8000/health',
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: 'npm run dev -- --mode real --port 4174 --strictPort',
      url: 'http://127.0.0.1:4174',
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
})

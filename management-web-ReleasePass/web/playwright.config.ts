import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  outputDir: './test-results/mock',
  use: {
    baseURL: 'http://127.0.0.1:4173',
    channel: process.env.PLAYWRIGHT_BROWSER_CHANNEL || undefined,
  },
  webServer: {
    command: 'npm run dev:mock -- --port 4173 --strictPort',
    env: { VITE_BRIDGE_ORIGIN: 'http://127.0.0.1:4173' },
    url: 'http://127.0.0.1:4173',
    reuseExistingServer: false,
  },
})

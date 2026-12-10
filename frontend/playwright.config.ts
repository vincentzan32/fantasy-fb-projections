import { defineConfig } from '@playwright/test'

/**
 * End-to-end tests: a real browser driving the real app (Vite frontend + FastAPI + Postgres
 * with projections loaded). Start both servers first (see README), then `npm run e2e`.
 * Uses the installed Microsoft Edge, so no browser download is needed; set
 * E2E_CHANNEL=chrome (or empty for bundled Chromium) elsewhere.
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  reporter: [['list']],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:5173',
    channel: process.env.E2E_CHANNEL ?? 'msedge',
    viewport: { width: 1280, height: 900 },
    trace: 'retain-on-failure',
  },
})

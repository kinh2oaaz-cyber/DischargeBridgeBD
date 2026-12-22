import { defineConfig, devices } from '@playwright/test'

/**
 * Browser E2E. Both dev servers must be running:
 *   backend  : uv run python -m uvicorn app.main:app --port 8000
 *   frontend : npm run dev
 * Run with: npm run test:e2e
 */
export default defineConfig({
  testDir: './e2e',
  // Generous: the app talks to a remote Supabase pooler, so each API call can
  // take seconds. Locally this is much faster.
  timeout: 180_000,
  expect: { timeout: 30_000 },
  fullyParallel: false,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://localhost:5173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})

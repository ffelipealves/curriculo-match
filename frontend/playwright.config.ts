import fs from 'node:fs';
import { defineConfig } from '@playwright/test';

const PORT = Number(process.env.E2E_PORT || 8765);
const BASE_URL = `http://127.0.0.1:${PORT}`;

function detectChromeChannel(): 'chrome' | undefined {
  if (process.env.E2E_CHROME_CHANNEL === 'none') return undefined;
  if (process.env.E2E_CHROME_CHANNEL === 'chrome') return 'chrome';
  if (
    fs.existsSync('/opt/google/chrome/google-chrome') ||
    fs.existsSync('/usr/bin/google-chrome')
  ) {
    return 'chrome';
  }
  return undefined;
}

export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  expect: {
    timeout: 8_000,
  },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: BASE_URL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    channel: detectChromeChannel(),
  },
  webServer: {
    command: `../.venv/bin/python ../tests/e2e_server.py --port ${PORT}`,
    url: `${BASE_URL}/api/runs`,
    reuseExistingServer: false,
    timeout: 20_000,
  },
});

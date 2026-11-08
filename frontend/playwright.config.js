import { defineConfig } from '@playwright/test'

const backendPort = process.env.E2E_BACKEND_PORT || '8711'
const frontendPort = process.env.E2E_FRONTEND_PORT || '5199'

// Port 5199, not vite's default 5173, so an e2e run never collides with (or
// silently reuses) a dev server the developer already has open. Requests go
// through the vite proxy, so they are same-origin and CORS never applies.
export default defineConfig({
  testDir: './e2e',
  timeout: 120_000,
  use: { baseURL: `http://localhost:${frontendPort}` },
  webServer: [
    { command: 'uv run --directory ../backend --frozen python ../scripts/e2e_backend.py',
      env: { E2E_PORT: backendPort, OLLAMA_URL: 'http://127.0.0.1:1', VOICEVOX_URL: 'http://127.0.0.1:1',
        PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' },
      url: `http://127.0.0.1:${backendPort}/api/conversation/tasks`,
      reuseExistingServer: false, timeout: 120_000 },
    { command: `bun run dev -- --host localhost --port ${frontendPort} --strictPort`,
      env: { E2E_BACKEND_URL: `http://127.0.0.1:${backendPort}` },
      url: `http://localhost:${frontendPort}`,
      reuseExistingServer: false, timeout: 60_000 },
  ],
})

import { defineConfig } from 'vite'
import { svelte } from '@sveltejs/vite-plugin-svelte'

export default defineConfig({
  plugins: [svelte()],
  server: { proxy: { '/api': process.env.E2E_BACKEND_URL ?? 'http://localhost:8710' } },
})

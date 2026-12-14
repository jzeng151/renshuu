# Renshuu frontend

Follow the [setup guide](../README.md#native-setup-windows-or-linux) and run `bun run dev` from the repository root. Vite proxies `/api` to the local backend.

The Svelte components use TypeScript for props and state. Shared request functions and types live in `src/lib/api.ts`.

From this directory:

- `bun run build` builds the production client.
- `bunx --bun --package svelte-check svelte-check --tsconfig ./jsconfig.json` checks Svelte, TypeScript and JavaScript.
- `bun run e2e` runs Playwright against a disposable, seeded database. Install Chromium first with `bunx playwright install chromium`.

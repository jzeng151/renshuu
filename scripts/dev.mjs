// Native development entrypoint: Bun + uv, with no Bash or Make prerequisite.
import { spawn } from 'node:child_process'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const windows = process.platform === 'win32'
const children = new Set()
let stopping = false

function launch(name, command, args, options = {}, required = true) {
  const child = spawn(command, args, {
    cwd: root,
    stdio: 'inherit',
    windowsHide: true,
    detached: !windows,
    ...options,
    env: { PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1', ...process.env, ...options.env },
  })
  children.add(child)
  child.on('error', (error) => {
    console.error(`${name}: ${error.message}`)
    children.delete(child)
    if (required) void shutdown(1)
  })
  child.on('exit', (code, signal) => {
    children.delete(child)
    if (!stopping) {
      console.error(`${name} exited (${signal || code}).`)
      if (required) void shutdown(code || 1)
    }
  })
  return child
}

async function stopTree(child) {
  if (!child.pid) return
  if (windows) {
    // Limit taskkill to the process tree this launcher created. This also stops
    // uvicorn's reloader and Vite when their uv/Bun parent exits on Ctrl+C.
    await new Promise((done) => {
      const killer = spawn('taskkill', ['/PID', String(child.pid), '/T', '/F'], {
        windowsHide: true, stdio: 'ignore',
      })
      killer.once('exit', done)
      killer.once('error', done)
    })
  } else {
    try { process.kill(-child.pid, 'SIGTERM') } catch (error) {
      if (error.code !== 'ESRCH') console.error(error.message)
    }
  }
}

async function shutdown(code = 0) {
  if (stopping) return
  stopping = true
  await Promise.all([...children].map(stopTree))
  if (!windows && children.size) {
    // Allow graceful Python/HTTP shutdown, then stop any remaining owned tree.
    const deadline = Date.now() + 4000
    while (children.size && Date.now() < deadline) {
      await new Promise((done) => setTimeout(done, 100))
    }
    for (const child of children) {
      try { process.kill(-child.pid, 'SIGKILL') } catch {}
    }
  }
  process.exit(code)
}

process.on('SIGINT', () => void shutdown(130))
process.on('SIGTERM', () => void shutdown(143))
if (windows) process.on('SIGBREAK', () => void shutdown(130))

async function healthy(url) {
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(1500) })
    return response.ok
  } catch { return false }
}

async function optionalService(name, endpoint, path, executable, args, env = () => ({})) {
  const url = new URL(endpoint)
  const healthUrl = new URL(path, url)
  if (await healthy(healthUrl)) {
    console.log(`${name}: using service at ${url.origin}`)
    return
  }
  if (!executable || url.protocol !== 'http:' || !['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)) {
    console.warn(`${name}: unavailable at ${url.origin}; check bun run doctor.`)
    return
  }
  if (stopping) return
  const binary = resolve(root, executable)
  const child = launch(name, binary, args(url), {
    cwd: dirname(binary), env: { ...process.env, ...env(url) },
  }, false)
  const deadline = Date.now() + 45_000
  while (!stopping && child.exitCode === null && child.pid && Date.now() < deadline) {
    if (await healthy(healthUrl)) {
      console.log(`${name}: ready at ${url.origin}`)
      return
    }
    await new Promise((done) => setTimeout(done, 500))
  }
  if (!stopping) console.warn(`${name}: not ready; check its output above or bun run doctor.`)
}

try {
  const backendPort = process.env.BACKEND_PORT || '8710'
  const frontendPort = process.env.FRONTEND_PORT || '5173'
  for (const port of [backendPort, frontendPort]) {
    if (!/^\d+$/.test(port) || Number(port) < 1 || Number(port) > 65535) {
      throw new Error(`Invalid development port: ${port}`)
    }
  }
  await Promise.all([
    optionalService('Ollama', process.env.OLLAMA_URL || 'http://127.0.0.1:11434', '/api/tags',
      process.env.OLLAMA_EXECUTABLE, () => ['serve'],
      (url) => ({ OLLAMA_HOST: `${url.hostname === '[::1]' ? '[::1]' : '127.0.0.1'}:${url.port || '80'}` })),
    optionalService('VOICEVOX', process.env.VOICEVOX_URL || 'http://127.0.0.1:50021', '/version',
      process.env.VOICEVOX_EXECUTABLE,
      (url) => ['--host', url.hostname === '[::1]' ? '::1' : '127.0.0.1', '--port', url.port || '80'], () => ({})),
  ])
  if (!stopping) {
    launch('backend', process.env.UV_EXECUTABLE || 'uv', [
      'run', '--directory', 'backend', '--frozen', 'uvicorn', 'app.main:app',
      '--host', '127.0.0.1', '--port', backendPort, '--reload',
    ])
    launch('frontend', process.execPath, [
      'run', '--cwd', 'frontend', 'dev', '--host', 'localhost', '--port', frontendPort, '--strictPort',
    ], { env: { ...process.env, E2E_BACKEND_URL: `http://127.0.0.1:${backendPort}` } })
    console.log(`Renshuu: http://localhost:${frontendPort} (Ctrl+C stops this launcher's processes)`)
  }
} catch (error) {
  console.error(error.message)
  await shutdown(1)
}

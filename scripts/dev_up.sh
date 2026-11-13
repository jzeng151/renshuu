#!/usr/bin/env bash
# Start the full development stack: Ollama, VOICEVOX, the FastAPI backend and
# the Vite frontend.
#
#   scripts/dev_up.sh            native (default; Windows Git Bash, Linux, macOS)
#   scripts/dev_up.sh --docker   VOICEVOX + backend in Docker, frontend native
#
# Native mode runs scripts/dev.mjs (the same launcher as `bun run dev`). Bun
# loads .env.local, starts Ollama/VOICEVOX from OLLAMA_EXECUTABLE /
# VOICEVOX_EXECUTABLE when they are not already running, then starts the
# backend (port 8710) and frontend (port 5173). Ctrl+C stops what it started.
set -euo pipefail
cd "$(dirname "$0")/.."

mode=native
case "${1:-}" in
  "") ;;
  --docker) mode=docker ;;
  -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
  *) echo "unknown option: $1 (use --docker or --help)" >&2; exit 2 ;;
esac

need() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "$1 is required but not on PATH. $2" >&2
    exit 1
  }
}
need bun "Install it from https://bun.sh/docs/installation"

if [ ! -d frontend/node_modules ]; then
  echo "frontend: installing dependencies"
  bun install --cwd frontend --frozen-lockfile
fi

if [ "$mode" = native ]; then
  need uv "Install it from https://docs.astral.sh/uv/getting-started/installation/"
  if [ ! -f data/app.db ]; then
    echo "data/app.db not found; building it with bun run ingest"
    bun run ingest
  fi
  exec bun scripts/dev.mjs
fi

# --- Docker mode ------------------------------------------------------------
need docker "Install Docker, or run without --docker."
if ! docker info >/dev/null 2>&1; then
  echo "Docker is installed but its engine is not running. Start Docker Desktop" >&2
  echo "(or the docker service), or run scripts/dev_up.sh without --docker." >&2
  exit 1
fi

# Reuse the existing native Linux cache and create it as this user before
# Docker bind-mounts it. Compose callers can override either value.
export RENSHUU_CONTAINER_USER="${RENSHUU_CONTAINER_USER:-$(id -u):$(id -g)}"
export HF_CACHE_DIR="${HF_CACHE_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/huggingface}"
mkdir -p "$HF_CACHE_DIR"

COMPOSE=(docker compose -f docker-compose.yml)
if docker run --rm --gpus all busybox true >/dev/null 2>&1; then
  COMPOSE+=(-f docker-compose.gpu.yml)
  echo "gpu: available; backend ASR gets CUDA"
else
  echo "gpu: NOT reachable from docker; ASR in the backend container runs on CPU."
  echo "     Linux: install/configure NVIDIA Container Toolkit for your distribution."
  echo "     Docker Desktop: enable its supported GPU backend, or use native mode."
fi

"${COMPOSE[@]}" up -d --build --remove-orphans

wait_for() {
  for _ in $(seq 1 60); do
    if curl -fsS --max-time 2 "$2" >/dev/null 2>&1; then
      echo "$1: up"
      return 0
    fi
    sleep 1
  done
  echo "$1: NOT responding at $2 (see: docker compose logs $1)"
  return 1
}
wait_for voicevox http://localhost:50021/version
# Docker Desktop needs Settings > Resources > Network > Enable host networking
# for the backend's network_mode: host; see README.md.
wait_for backend http://localhost:8710/api/conversation/tasks

if curl -fsS --max-time 2 http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "ollama: up (native service)"
else
  echo "ollama: NOT running; conversations will use canned fallback lines."
  echo "        start it with ollama serve (or your operating system's Ollama service)."
fi

echo "frontend: http://localhost:5173 (Ctrl+C stops it; containers keep running: docker compose down)"
cd frontend && exec bun run dev

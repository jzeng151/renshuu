#!/usr/bin/env bash
# Bash/Docker convenience launcher. Native Windows: use `bun run dev`;
# see README.md for speech service setup and optional Docker Desktop settings.
# Start the full dev stack: voicevox + backend containers plus the native
# Ollama service check, then the vite frontend in the foreground. Ctrl-C
# stops the frontend; containers keep running (stop: docker compose down).
set -euo pipefail
cd "$(dirname "$0")/.."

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
  echo "     Docker Desktop: enable its supported GPU backend, or use native bun run dev."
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
wait_for backend http://localhost:8710/api/conversation/tasks

if curl -fsS --max-time 2 http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "ollama: up (native service)"
else
  echo "ollama: NOT running; conversations will use canned fallback lines."
  echo "        start it with ollama serve (or your operating system's Ollama service)."
fi

echo "frontend: http://localhost:5173"
cd frontend && exec bun run dev

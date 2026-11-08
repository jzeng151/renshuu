#!/usr/bin/env bash
# Bash/Docker provisioning helper. Native Windows setup is in README.md.
set -uo pipefail
MODEL="${OLLAMA_MODEL:-qwen3:32b}"

echo "== VOICEVOX =="
if curl -fsS --max-time 2 http://localhost:50021/version >/dev/null 2>&1; then
  echo "voicevox: already running"
else
  docker compose up -d voicevox && echo "voicevox: started (first run downloads ~1.5GB image)"
fi

echo "== Ollama =="
if command -v ollama >/dev/null 2>&1; then
  if curl -fsS --max-time 2 http://localhost:11434/api/tags >/dev/null 2>&1; then
    echo "ollama: running"
    if ollama list 2>/dev/null | grep -q "${MODEL%%:*}"; then
      echo "model $MODEL: present"
    else
      echo "pulling $MODEL (one-time; download size depends on the model)..."
      ollama pull "$MODEL"
    fi
    echo "warming up $MODEL (loads weights into VRAM, keep_alive 60m)..."
    curl -fsS --max-time 300 http://localhost:11434/api/generate \
      -d "{\"model\": \"$MODEL\", \"prompt\": \"こんにちは\", \"stream\": false, \"keep_alive\": \"60m\"}" >/dev/null \
      && echo "warmup ok" || echo "warmup failed; first conversation turn may be slow"
  else
    echo "ollama installed but not running. Start it with ollama serve or your OS service."
    echo "skipping model check until the daemon is running"
  fi
else
  echo "ollama NOT installed. Install it from https://ollama.com/download for your OS,"
  echo "start ollama serve (or the installed service), then re-run this script."
fi

echo "== ASR weights =="
echo "${ASR_MODEL:-large-v3} downloads from Hugging Face on first transcription."
echo "The default large-v3 model is a multi-gigabyte download."
echo "done"

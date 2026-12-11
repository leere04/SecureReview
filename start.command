#!/bin/bash
set -eu
cd "$(dirname "$0")"
port=8012
if curl -fsS --max-time 2 "http://127.0.0.1:$port/" 2>/dev/null | grep -q 'SecureReview · v12'; then
  open "http://127.0.0.1:$port/"
  exit 0
fi
if ! command -v ollama >/dev/null; then
  export PATH="/Applications/Ollama.app/Contents/Resources:/opt/homebrew/bin:/usr/local/bin:$PATH"
fi
if ! command -v ollama >/dev/null; then
  echo "먼저 Ollama 맥용 앱을 설치하고 열어 주세요. https://ollama.com/download/mac"
  exit 1
fi
if ! curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  ollama serve > /dev/null 2>&1 &
  model_pid=$!
  trap 'kill "$model_pid" 2>/dev/null || true' EXIT
  for i in {1..30}; do
    if curl -fsS --max-time 1 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then break; fi
    sleep 1
  done
fi
if ! ollama show qwen2.5:3b >/dev/null 2>&1; then ollama pull qwen2.5:3b; fi
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
.venv/bin/python -m pip install -r requirements.txt || exit 1
echo "SecureReview v12 주소: http://127.0.0.1:$port"
( for i in {1..20}; do
    if curl -fsS --max-time 1 "http://127.0.0.1:$port/" 2>/dev/null | grep -q 'SecureReview · v12'; then
      open "http://127.0.0.1:$port/"; break
    fi
    sleep 1
  done ) &
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port "$port"

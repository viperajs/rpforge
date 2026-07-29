#!/usr/bin/env bash
set -euo pipefail

MODEL_NAME="fivem-bot"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODELFILE="$SCRIPT_DIR/Modelfile"

if [ ! -f "$MODELFILE" ]; then
  echo "ERROR: Modelfile not found at $MODELFILE"
  exit 1
fi

if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama is not installed."
  echo
  echo "Install it:"
  echo "  macOS:   brew install ollama        (or download https://ollama.com/download)"
  echo "  Linux:   curl -fsSL https://ollama.com/install.sh | sh"
  echo "  Windows: download installer from https://ollama.com/download"
  echo
  echo "After installing, re-run this script."
  exit 1
fi

if ! curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "Ollama server is not responding on http://localhost:11434"
  echo "Start it in another terminal with:  ollama serve"
  echo "(On macOS the Ollama.app also starts it automatically.)"
  exit 1
fi

BASE_MODEL="$(grep -E '^[[:space:]]*FROM[[:space:]]+' "$MODELFILE" | grep -v '^[[:space:]]*#' | head -1 | awk '{print $2}')"

if [ -z "${BASE_MODEL:-}" ]; then
  echo "ERROR: Could not find a FROM line in Modelfile."
  exit 1
fi

echo "Base model: $BASE_MODEL"
echo "Pulling base model (skipped if already present)..."
ollama pull "$BASE_MODEL"

echo
echo "Creating custom model: $MODEL_NAME"
ollama create "$MODEL_NAME" -f "$MODELFILE"

echo
echo "Done. Start chatting:"
echo "  ./chat.sh"
echo "or:"
echo "  ollama run $MODEL_NAME"
echo
echo "Example prompt:"
echo "  Write a QBCore command /givecar that spawns a vehicle by model name for the caller."

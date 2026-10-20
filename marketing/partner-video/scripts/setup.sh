#!/usr/bin/env bash
# One-time setup: Node packages, a Python venv with Kokoro, and the Kokoro
# weights (Apache 2.0) from the kokoro-onnx GitHub release. ~360 MB, kept in
# .models/ (gitignored). Add --piper to also install the Piper fallback.
set -euo pipefail
cd "$(dirname "$0")/.."

npm install
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q kokoro-onnx soundfile numpy

mkdir -p .models
base=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  [ -s ".models/$f" ] || { echo "downloading $f"; curl -fSL -o ".models/$f" "$base/$f"; }
done

if [ "${1:-}" = "--piper" ]; then
  .venv/bin/pip install -q piper-tts
  mkdir -p .models/piper
  hf=https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/medium
  for f in en_US-ryan-medium.onnx en_US-ryan-medium.onnx.json; do
    [ -s ".models/piper/$f" ] || { echo "downloading $f"; curl -fSL -o ".models/piper/$f" "$hf/$f"; }
  done
fi
echo "setup done — now: npm run build"

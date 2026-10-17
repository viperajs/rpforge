#!/usr/bin/env bash
# Всичко, което story/ иска локално, в story/bin/ (не се commit-ва):
#   bin/venv    Python с kokoro-onnx — гласът зад кадър
#   bin/models  Kokoro v1.0 (ONNX) + гласовете, от GitHub releases на kokoro-onnx
#   bin/fonts   Montserrat Black като TTF — libass не чете woff2
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
B="$DIR/bin"; mkdir -p "$B/models" "$B/fonts"

[ -x "$B/venv/bin/python" ] || python3 -m venv "$B/venv"
"$B/venv/bin/pip" install -q kokoro-onnx soundfile

REL=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  [ -s "$B/models/$f" ] || curl -sS -L -o "$B/models/$f" "$REL/$f"
done

if [ ! -s "$B/fonts/Montserrat-Black.ttf" ]; then
  # Със стар User-Agent Google Fonts връща TTF вместо woff2.
  URL=$(curl -sS -A "Wget/1.12" "https://fonts.googleapis.com/css2?family=Montserrat:wght@900" \
        | grep -oE 'https://[^)]+\.ttf' | head -1)
  curl -sS -o "$B/fonts/Montserrat-Black.ttf" "$URL"
fi
echo "готово: $B"

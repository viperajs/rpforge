#!/usr/bin/env bash
# Взима истински ffmpeg (H.264 + AAC) в tools/video/bin/.
#
# ЗАЩО СЪЩЕСТВУВА: единственият ffmpeg в тази среда е този на Playwright, който
# е компилиран с --disable-everything и може само VP8/webm + crop/scale/pad.
# Няма H.264, няма mp4, няма звук, няма drawtext. Негоден за монтаж.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$DIR/bin"

# Шрифтовете на сайта (Outfit, Inter, JetBrains Mono) за frames.js — локално,
# за да не зависи рендерът от мрежата по време на кадрите.
fetch_fonts() {
  local F="$DIR/bin/fonts"; [ -f "$F/local.css" ] && return 0
  mkdir -p "$F"
  local UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
  for spec in "Outfit:wght@700;800;900" "Inter:wght@400;500;600;700" "JetBrains+Mono:wght@400;600"; do
    curl -sS -A "$UA" "https://fonts.googleapis.com/css2?family=$spec&display=block"
  done > "$F/fonts.css"
  python3 - "$F" <<'PY'
import re, subprocess, sys
F = sys.argv[1]; css = open(F + '/fonts.css').read(); out = []
for sub, b in re.findall(r'/\* (\S+) \*/\s*@font-face \{(.*?)\}', css, re.S):
    if sub != 'latin': continue
    fam = re.search(r"font-family: '([^']+)'", b).group(1)
    w = re.search(r'font-weight: (\d+)', b).group(1)
    fn = f"{fam.replace(' ', '')}-{w}.woff2"
    subprocess.run(['curl', '-sS', '-o', f'{F}/{fn}', re.search(r'url\((\S+?)\)', b).group(1)], check=True)
    out.append(f"@font-face{{font-family:'{fam}';font-weight:{w};font-display:block;src:url('{fn}') format('woff2')}}")
open(F + '/local.css', 'w').write('\n'.join(out) + '\n')
PY
  echo "шрифтове: $F"
}
# --voice: локален TTS за voice.py (Kokoro-82M, ~350 MB). Не е нужен за сцени
# без глас. Моделът се закърпва да връща продължителността на всяка фонема —
# от нея voice.py знае кога се чува всяка дума, т.е. кога да покаже субтитъра.
fetch_voice() {
  local T="$DIR/bin/tts" REL="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
  [ -f "$T/kokoro-timed.onnx" ] && { echo "TTS вече е тук: $T"; return 0; }
  mkdir -p "$T"
  [ -x "$T/venv/bin/python" ] || python3 -m venv "$T/venv"
  "$T/venv/bin/pip" install -q kokoro-onnx==0.6.1 onnx==1.23.2
  [ -f "$T/kokoro.onnx" ] || curl -sSL -o "$T/kokoro.onnx" "$REL/kokoro-v1.0.onnx"
  [ -f "$T/voices.bin" ] || curl -sSL -o "$T/voices.bin" "$REL/voices-v1.0.bin"
  ( cd "$T" && sha256sum -c - <<'SUM'
7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5  kokoro.onnx
bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d  voices.bin
SUM
  )
  # Продължителностите вече се смятат в графа (/encoder/Gather — кръглени,
  # поне 1 кадър от 25 ms на фонема); изваждаме ги като изход „duration“,
  # името, което kokoro-onnx търси.
  "$T/venv/bin/python" - "$T" <<'PY'
import sys, onnx
T = sys.argv[1]
m = onnx.load(f'{T}/kokoro.onnx')
m.graph.node.append(onnx.helper.make_node('Identity', ['/encoder/Gather_output_0'], ['duration'], name='duration_out'))
m.graph.output.append(onnx.helper.make_tensor_value_info('duration', onnx.TensorProto.INT64, None))
onnx.save(m, f'{T}/kokoro-timed.onnx')
PY
  rm -f "$T/kokoro.onnx"
  echo "TTS: $T"
}
[ "${1:-}" = "--voice" ] && fetch_voice
fetch_fonts
if [ -x "$DIR/bin/ffmpeg" ]; then echo "ffmpeg вече е тук: $DIR/bin/ffmpeg"; exit 0; fi
TMP="$(mktemp -d)"
( cd "$TMP" && npm i ffmpeg-static --no-audit --no-fund --silent >/dev/null 2>&1 )
BIN="$(cd "$TMP" && node -e "console.log(require('ffmpeg-static'))")"
cp "$BIN" "$DIR/bin/ffmpeg" && chmod +x "$DIR/bin/ffmpeg"
rm -rf "$TMP"
"$DIR/bin/ffmpeg" -version | head -1

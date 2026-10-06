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
fetch_fonts

# Narration (voice.py): Kokoro TTS model + its runtime. Only with --voice — the
# model is ~350 MB and silent scenes don't need it. GitHub release, not
# HuggingFace: HF is blocked by this environment's network policy.
fetch_voice() {
  local K="$DIR/bin/kokoro"; mkdir -p "$K"
  local U="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
  for f in kokoro-v1.0.onnx voices-v1.0.bin; do
    [ -s "$K/$f" ] || curl -sSL -o "$K/$f" "$U/$f"
  done
  python3 -c "import kokoro_onnx, soundfile" 2>/dev/null || pip3 install -q kokoro-onnx soundfile
  echo "глас: $K"
}
[ "${1:-}" = "--voice" ] && fetch_voice
if [ -x "$DIR/bin/ffmpeg" ]; then echo "ffmpeg вече е тук: $DIR/bin/ffmpeg"; exit 0; fi
TMP="$(mktemp -d)"
( cd "$TMP" && npm i ffmpeg-static --no-audit --no-fund --silent >/dev/null 2>&1 )
BIN="$(cd "$TMP" && node -e "console.log(require('ffmpeg-static'))")"
cp "$BIN" "$DIR/bin/ffmpeg" && chmod +x "$DIR/bin/ffmpeg"
rm -rf "$TMP"
"$DIR/bin/ffmpeg" -version | head -1

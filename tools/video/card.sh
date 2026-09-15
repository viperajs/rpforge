#!/usr/bin/env bash
# card.sh <изход.mp4> <секунди> <wide|tall> <заглавие> [подзаглавие] [надзаглавие]
# Рендерира една титулна карта в стила на RP Forge.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FF="$DIR/bin/ffmpeg"
OUT="$1"; SECS="$2"; RATIO="$3"; TITLE="$4"; SUB="${5:-}"; KICKER="${6:-}"

if [ "$RATIO" = "tall" ]; then W=1080; H=1920; TS=74; SS=42; KS=34; else W=1920; H=1080; TS=86; SS=46; KS=36; fi
FONT="/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
FONTR="/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"

# Екранирането на drawtext е капризно: двоеточие и апостроф чупят филтъра.
esc() { printf '%s' "$1" | sed "s/\\\\/\\\\\\\\/g; s/:/\\\\:/g; s/'/\\\\\\\\\\\\'/g; s/%/\\\\%/g"; }
T=$(esc "$TITLE"); S=$(esc "$SUB"); K=$(esc "$KICKER")

# Тъмен фон с лек вертикален градиент + тънка акцентна линия.
FILTER="color=c=0x0B0E14:s=${W}x${H}:d=${SECS}[bg];"
FILTER+="[bg]drawbox=x=0:y=0:w=${W}:h=${H}:color=0x121826@0.55:t=fill[bg2];"
CY=$((H/2))
if [ -n "$KICKER" ]; then
  FILTER+="[bg2]drawtext=fontfile=${FONTR}:text='${K}':fontcolor=0x5EE6A8:fontsize=${KS}:x=(w-text_w)/2:y=${CY}-$((TS+90))[k];"
  LAST="k"
else LAST="bg2"; fi
FILTER+="[${LAST}]drawtext=fontfile=${FONT}:text='${T}':fontcolor=white:fontsize=${TS}:x=(w-text_w)/2:y=${CY}-$((TS/2))[t];"
LAST="t"
if [ -n "$SUB" ]; then
  FILTER+="[${LAST}]drawtext=fontfile=${FONTR}:text='${S}':fontcolor=0x9AA4B2:fontsize=${SS}:x=(w-text_w)/2:y=${CY}+$((TS/2+34))[s];"
  LAST="s"
fi
FILTER+="[${LAST}]drawbox=x=(iw-160)/2:y=${CY}+$((TS/2+120)):w=160:h=4:color=0x5EE6A8:t=fill[v]"

"$FF" -y -hide_banner -loglevel error -f lavfi -i "color=c=black:s=${W}x${H}:d=${SECS}" \
  -filter_complex "$FILTER" -map "[v]" \
  -t "$SECS" -r 30 -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p "$OUT"
echo "карта: $OUT (${SECS}s, ${W}x${H})"

#!/usr/bin/env bash
# Render both formats from src/timeline.json, then bring the audio to -14 LUFS
# (what YouTube, TikTok and Instagram normalise to) without touching the picture.
#   npm run render                 both
#   npm run render -- vertical     just one
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p out

# Remotion downloads its own Chrome; where that is blocked, use a local
# headless Chromium (REMOTION_BROWSER, or Playwright's if it is installed).
browser=()
if [ -n "${REMOTION_BROWSER:-}" ]; then
  browser=(--browser-executable="$REMOTION_BROWSER")
else
  for b in /opt/pw-browsers/chromium_headless_shell-*/chrome-linux/headless_shell \
           "$HOME"/.cache/ms-playwright/chromium_headless_shell-*/chrome-linux/headless_shell; do
    [ -x "$b" ] && { browser=(--browser-executable="$b"); break; }
  done
fi

formats=("${@:-vertical horizontal}")
for fmt in ${formats[@]}; do
  tmp="out/partner-$fmt.tmp.mp4"
  final="out/partner-$fmt.mp4"
  echo "── rendering $fmt"
  npx remotion render src/index.ts "partner-$fmt" "$tmp" \
    --codec=h264 --audio-codec=aac --audio-bitrate=192k --crf=18 \
    --pixel-format=yuv420p --color-space=bt709 "${browser[@]}" --log=warn

  # two-pass loudnorm, linear (one gain for the whole clip, no pumping)
  stats=$(ffmpeg -hide_banner -nostats -i "$tmp" -af loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json -f null - 2>&1 \
    | sed -n '/^{/,/^}/p')
  get() { echo "$stats" | python3 -c "import json,sys; print(json.load(sys.stdin)['$1'])"; }
  ffmpeg -hide_banner -loglevel error -y -i "$tmp" -c:v copy \
    -af "loudnorm=I=-14:TP=-1.5:LRA=11:linear=true:measured_I=$(get input_i):measured_TP=$(get input_tp):measured_LRA=$(get input_lra):measured_thresh=$(get input_thresh):offset=$(get target_offset),aresample=48000" \
    -c:a aac -b:a 192k -movflags +faststart "$final"
  rm -f "$tmp"
  echo "   $final  $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$final")s"
done

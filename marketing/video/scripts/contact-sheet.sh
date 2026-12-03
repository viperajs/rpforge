#!/usr/bin/env bash
# One frame per second of a finished cut, tiled with its time, for review:
#   scripts/contact-sheet.sh 9x16 16x9
# reads out/rpforge-unaware-explainer-<cut>.mp4, writes
# out/rpforge-unaware-explainer-<cut>-contact.jpg. Needs an ffmpeg with drawtext.
set -euo pipefail
cd "$(dirname "$0")/.."
for cut in "$@"; do
  in="out/rpforge-unaware-explainer-${cut}.mp4"
  out="out/rpforge-unaware-explainer-${cut}-contact.jpg"
  if [ "$cut" = "9x16" ]; then size="216:384"; grid="10x8"; else size="384:216"; grid="6x13"; fi
  ffmpeg -hide_banner -loglevel error -y -i "$in" -vf \
    "fps=1,scale=${size}:flags=lanczos,drawtext=text='%{eif\:t\:d} s':x=6:y=6:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=4,tile=${grid}:padding=4:margin=4:color=0x111111" \
    -frames:v 1 -q:v 3 "$out"
  echo "$out"
done

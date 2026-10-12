#!/usr/bin/env bash
# Downloads the film's music and SFX from Mixkit (free for commercial use,
# https://mixkit.co/license/). They are not committed: Mixkit's licence allows
# them inside a video, not redistribution as standalone files.
#
#   tools/fetch_audio.sh        -> inputs/music.mp3, assets/sfx/*.wav (48 kHz stereo)
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p assets/sfx inputs
# Music: "Savana" (House, 120 BPM) — https://mixkit.co/free-stock-music/house/
[ -s inputs/music.mp3 ] || curl -sfL -o inputs/music.mp3 https://assets.mixkit.co/music/186/186.mp3
# name=Mixkit sound-effect id (title)
SFX="toast-ping=2357 click=1113 iris-close=1439 iris-snap=1430 typing=1397 pop=3005 progress=3120
paper-a=1530 paper-b=2380 reflow=166 zoom-hit=772 denied=950 glass-tap=2936 droplet=3000 glass-slide=1527
adjust=2857 tick=1125 free-impact=2903 lift=2608 bubble=2925 expand=1492 line=1461 cards=3115 paint=2627
morph=2358 paid=2867 flood=2902 wordmark=2364 underline=175 squeeze=1465 contract=1468"
tmp=$(mktemp -d)
for pair in $SFX; do
  name=${pair%%=*}; id=${pair##*=}
  [ -s "assets/sfx/$name.wav" ] && continue
  curl -sfL -o "$tmp/$id.wav" "https://assets.mixkit.co/active_storage/sfx/$id/$id.wav"
  # 48 kHz stereo 16-bit (tools/audio.py trims the silent tail).
  ffmpeg -v error -y -i "$tmp/$id.wav" -ar 48000 -ac 2 -c:a pcm_s16le "assets/sfx/$name.wav"
  echo "sfx: $name <- mixkit $id"
done
rm -rf "$tmp"

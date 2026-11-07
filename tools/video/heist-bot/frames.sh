#!/usr/bin/env bash
# Вади кадрите от записите на обира, които сцената ползва, като JPG в
# tools/video/bin/heist-frames/c<N>/<номер на кадъра при 30 fps>.jpg.
# Номерът е round(секунда * 30), така сцената избира кадър само по времето.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$DIR/../../../promo/footage/heist"
OUT="$DIR/../bin/heist-frames"
FF="${FF:-ffmpeg}"
grab() { # <клип> <файл> <начало> <край>
  local c=$1 f=$2 a=$3 b=$4 n
  n=$(python3 -c "print(round($a*30))")
  mkdir -p "$OUT/$c"
  [ -f "$OUT/$c/$(printf %06d "$n").jpg" ] && return 0
  "$FF" -v error -y -ss "$a" -to "$b" -i "$SRC/$f" -qscale:v 3 -start_number "$n" "$OUT/$c/%06d.jpg"
}
# 15 s and 30 s cuts together
grab c1 1_start.mp4             12.0 18.0
grab c2 2_lockpick_thermite.mp4  0.0  7.0
grab c2 2_lockpick_thermite.mp4 17.6 20.6
grab c2 2_lockpick_thermite.mp4 23.6 28.4
grab c3 3_bag_the_cash.mp4       3.8 13.0
grab c4 4_dropoff_payout.mp4     7.8 16.2
grab c4 4_dropoff_payout.mp4    25.2 27.4
echo "кадри: $(find "$OUT" -name '*.jpg' | wc -l) в $OUT"

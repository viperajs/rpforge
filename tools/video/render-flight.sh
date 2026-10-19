#!/usr/bin/env bash
# render-flight.sh <out.mp4> [samples]
#
# Рендерира scenes/flight.html (RPForge „Beyond the road“, 1080x1920, 24 fps)
# на две половини едновременно — разделени на среза студио → море — синтезира
# саундтрака и ги слепва. SwiftShader вече ползва всички ядра за един кадър,
# но screenshot + PNG + кодирането са еднонишкови, така че две копия се
# застъпват и печелят ~25%.
#
# samples: колко под-кадъра на кадър (по подразбиране — каквото е в shots.js,
# 8–10). 2 стига за преглед на движението.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FF="$DIR/bin/ffmpeg"
[ -x "$FF" ] || { echo "няма ffmpeg — пусни $DIR/setup.sh"; exit 1; }
OUT="$(realpath -m "$1")"; Q=()
[ -n "${2:-}" ] && Q=(--query "samples=$2")
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
CUT=14.6
cd "$DIR"
node frames.js scenes/flight.html "$TMP/a.mp4" --to "$CUT" --no-audio "${Q[@]}" > "$TMP/a.log" 2>&1 &
A=$!
node frames.js scenes/flight.html "$TMP/b.mp4" --from "$CUT" --no-audio "${Q[@]}" > "$TMP/b.log" 2>&1 &
B=$!
node flight-audio.mjs "$TMP/score.wav"
wait $A || { tail -5 "$TMP/a.log"; exit 1; }
wait $B || { tail -5 "$TMP/b.log"; exit 1; }
printf "file '%s'\nfile '%s'\n" "$TMP/a.mp4" "$TMP/b.mp4" > "$TMP/list.txt"
"$FF" -y -hide_banner -loglevel error -f concat -safe 0 -i "$TMP/list.txt" -c copy "$TMP/v.mp4"
"$FF" -y -hide_banner -loglevel error -i "$TMP/v.mp4" -i "$TMP/score.wav" \
  -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k -shortest -movflags +faststart "$OUT"
echo "готово: $OUT ($(du -h "$OUT" | cut -f1))"

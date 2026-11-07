#!/usr/bin/env bash
# Сглобява promo/rpforge-heist-bot.mp4 от нулата:
#   1. кадрите от записите на обира  (frames.sh)
#   2. данните за сцената от гласа   (data.py → scenes/heist-bot-data.js)
#   3. звука                         (mix.sh)
#   4. кадър по кадър + mp4          (../frames.js)
# Първо: ../setup.sh (шрифтовете; ffmpeg може и системният — FF=ffmpeg).
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
V="$DIR/.."
OUT="${1:-$V/../../promo/rpforge-heist-bot.mp4}"
[ -x "$V/bin/ffmpeg" ] || { mkdir -p "$V/bin"; ln -sf "$(command -v ffmpeg)" "$V/bin/ffmpeg"; }
"$DIR/frames.sh"
python3 "$DIR/data.py" "$DIR/audio/vo_dry.wav" "$DIR/audio/music.mp3" "$DIR/audio/vo_lines.json" "$V/scenes/heist-bot-data.js"
"$DIR/mix.sh" "$V/bin/heist-bot-mix.wav"
node "$V/frames.js" "$V/scenes/heist-bot.html" "$OUT" --audio "$V/bin/heist-bot-mix.wav" --jpeg

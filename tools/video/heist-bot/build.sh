#!/usr/bin/env bash
# Сглобява клип от нулата:  build.sh [15|30]
#   15 → promo/rpforge-heist-bot.mp4      (scenes/heist-bot.html,    heist-bot/audio/)
#   30 → promo/rpforge-heist-bot-30s.mp4  (scenes/heist-bot-30.html, heist-bot/audio-30/)
#   1. кадрите от записите на обира  (frames.sh)
#   2. данните за сцената от гласа   (data.py → scenes/heist-bot[-30]-data.js)
#   3. звука                         (mix.py, по <audio>/mix.json)
#   4. кадър по кадър + mp4          (../frames.js)
# Първо: ../setup.sh (шрифтовете; ffmpeg може и системният).
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
V="$DIR/.."
CUT="${1:-15}"
case "$CUT" in
  15) A="$DIR/audio";    SCENE=heist-bot;    OUT="$V/../../promo/rpforge-heist-bot.mp4" ;;
  30) A="$DIR/audio-30"; SCENE=heist-bot-30; OUT="$V/../../promo/rpforge-heist-bot-30s.mp4" ;;
  *) echo "употреба: build.sh [15|30]"; exit 1 ;;
esac
[ -x "$V/bin/ffmpeg" ] || { mkdir -p "$V/bin"; ln -sf "$(command -v ffmpeg)" "$V/bin/ffmpeg"; }
"$DIR/frames.sh"
python3 "$DIR/data.py" "$A/vo_dry.wav" "$A/music.mp3" "$A/vo_lines.json" "$V/scenes/$SCENE-data.js"
python3 "$DIR/mix.py" "$A" "$V/bin/$SCENE-mix.wav"
node "$V/frames.js" "$V/scenes/$SCENE.html" "$OUT" --audio "$V/bin/$SCENE-mix.wav" --jpeg

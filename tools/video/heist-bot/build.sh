#!/usr/bin/env bash
# Сглобява клип от нулата:  build.sh [15|30|bricks]
#   15 → promo/rpforge-heist-bot.mp4      (scenes/heist-bot.html,    heist-bot/audio/)
#   30 → promo/rpforge-heist-bot-30s.mp4  (scenes/heist-bot-30.html, heist-bot/audio-30/)
#   bricks → promo/rpforge-heist-bot-bricks.mp4 (scenes/heist-bot-bricks.html: the 30 s cut in toy
#            bricks — its voice and music from audio-30/, its sounds from heist-bot/audio-bricks/)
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
  bricks) A="$DIR/audio-30"; SCENE=heist-bot-bricks; OUT="$V/../../promo/rpforge-heist-bot-bricks.mp4" ;;
  *) echo "употреба: build.sh [15|30|bricks]"; exit 1 ;;
esac
# the brick cut speaks the 30 s cut's lines (scenes/heist-bot-30-data.js) with sounds of its own
DATA="$SCENE"; MIX="$A"
[ "$CUT" = bricks ] && { DATA=heist-bot-30; MIX="$DIR/audio-bricks"; }
[ -x "$V/bin/ffmpeg" ] || { mkdir -p "$V/bin"; ln -sf "$(command -v ffmpeg)" "$V/bin/ffmpeg"; }
"$DIR/frames.sh"
python3 "$DIR/data.py" "$A/vo_dry.wav" "$A/music.mp3" "$A/vo_lines.json" "$V/scenes/$DATA-data.js"
python3 "$DIR/mix.py" "$MIX" "$V/bin/$SCENE-mix.wav"
node "$V/frames.js" "$V/scenes/$SCENE.html" "$OUT" --audio "$V/bin/$SCENE-mix.wav" --jpeg

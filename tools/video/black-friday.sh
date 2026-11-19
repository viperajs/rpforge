#!/usr/bin/env bash
# black-friday.sh [out.mp4]
#
# Builds the Black Friday short (scenes/black-friday.html). The scene shows two
# pieces of footage, and frames.js renders a page frame by frame, so the footage
# is first turned into numbered frames the scene reads by time:
#   forge/  promo/higgsfield/forge-anvil.mp4 — the AI-generated hammer-on-anvil clip
#   heist/  the centre of the real in-game heist footage, from 3.0 s for 10 s
# The frames go under bin/ (not committed); the scene's FORGE_LAST / HEIST_FROM /
# HEIST_LAST must agree with what is extracted here.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$DIR/../.." && pwd)"
FF="$DIR/bin/ffmpeg"
[ -x "$FF" ] || { echo "no ffmpeg — run $DIR/setup.sh"; exit 1; }
OUT="${1:-$ROOT/promo/shorts-v2/black-friday-short.mp4}"
F="$DIR/bin/frames/black-friday"

rm -rf "$F"; mkdir -p "$F/forge" "$F/heist"
"$FF" -y -hide_banner -loglevel error -i "$ROOT/promo/higgsfield/forge-anvil.mp4" -q:v 2 "$F/forge/%04d.jpg"
"$FF" -y -hide_banner -loglevel error -ss 3 -t 10 -i "$ROOT/frontend-react/public/showcase/heist-ingame.mp4" \
  -vf "crop=810:720:235:0" -q:v 2 "$F/heist/%04d.jpg"
echo "frames: forge $(ls "$F/forge" | wc -l), heist $(ls "$F/heist" | wc -l)"

node "$DIR/frames.js" "$DIR/scenes/black-friday.html" "$OUT"

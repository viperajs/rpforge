#!/usr/bin/env bash
# Взима истински ffmpeg (H.264 + AAC) в tools/video/bin/.
#
# ЗАЩО СЪЩЕСТВУВА: единственият ffmpeg в тази среда е този на Playwright, който
# е компилиран с --disable-everything и може само VP8/webm + crop/scale/pad.
# Няма H.264, няма mp4, няма звук, няма drawtext. Негоден за монтаж.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$DIR/bin"
if [ -x "$DIR/bin/ffmpeg" ]; then echo "ffmpeg вече е тук: $DIR/bin/ffmpeg"; exit 0; fi
TMP="$(mktemp -d)"
( cd "$TMP" && npm i ffmpeg-static --no-audit --no-fund --silent >/dev/null 2>&1 )
BIN="$(cd "$TMP" && node -e "console.log(require('ffmpeg-static'))")"
cp "$BIN" "$DIR/bin/ffmpeg" && chmod +x "$DIR/bin/ffmpeg"
rm -rf "$TMP"
"$DIR/bin/ffmpeg" -version | head -1

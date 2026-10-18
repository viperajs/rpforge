#!/usr/bin/env bash
# mix.sh — stems → master mix and music-only, both at -14 LUFS / ≤ -1 dBTP.
#   out/mix.wav, out/music-only.wav
set -euo pipefail
cd "$(dirname "$0")"
node audio.js >/dev/null
# +1.5 dB on the sfx bus; effects still sit under the music (≈6 LU integrated, never above it over any 400 ms).
ffmpeg -hide_banner -loglevel error -y -i out/music.wav -i out/sfx.wav \
  -filter_complex "[1]volume=1.19[s];[0][s]amix=inputs=2:normalize=0" -c:a pcm_f32le out/premix.wav
norm() { # <in> <out>: one linear gain to -14 LUFS, then a 4x-oversampled look-ahead limiter at -2.9 dBFS.
  # (loudnorm's own "linear" mode falls back to dynamic AGC when the peaks can't fit, which flattened
  # the build and squashed the drop in round 3 — so the gain is computed and applied plainly here.)
  local I G
  I=$(ffmpeg -hide_banner -nostats -i "$1" -af ebur128 -f null - 2>&1 | grep -A2 'Integrated loudness' | grep ' I:' | tail -1 | awk '{print $2}')
  G=$(python3 -c "print(-14.0 - ($I) + 0.5)")
  ffmpeg -hide_banner -loglevel error -y -i "$1" -af "volume=${G}dB,aresample=192000,alimiter=limit=0.72:attack=2:release=80:level=false,aresample=48000" -c:a pcm_s24le "$2"
}
norm out/premix.wav out/mix.wav
norm out/music.wav out/music-only.wav
for f in out/mix.wav out/music-only.wav; do
  echo "$f: $(ffmpeg -hide_banner -nostats -i $f -af ebur128=peak=true -f null - 2>&1 | grep -A14 Summary | grep -E ' I:|Peak:' | tr -s ' ' | tr '\n' ' ')"
done

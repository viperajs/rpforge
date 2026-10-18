#!/usr/bin/env bash
# mix.sh — stems → master mix and music-only, both at -14 LUFS / ≤ -1 dBTP.
#   out/mix.wav, out/music-only.wav
set -euo pipefail
cd "$(dirname "$0")"
node audio.js >/dev/null
# Effects sit just above the music: +1.5 dB on the sfx bus.
ffmpeg -hide_banner -loglevel error -y -i out/music.wav -i out/sfx.wav \
  -filter_complex "[1]volume=1.19[s];[0][s]amix=inputs=2:normalize=0" -c:a pcm_f32le out/premix.wav
norm() { # <in> <out>: two-pass linear loudnorm to -14 LUFS, TP -1.5
  local J; J=$(ffmpeg -hide_banner -nostats -i "$1" -af loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json -f null - 2>&1 | sed -n '/^{/,/^}/p')
  local mi mt ml mth off
  mi=$(echo "$J" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["input_i"],d["input_tp"],d["input_lra"],d["input_thresh"],d["target_offset"])')
  read -r mi mt ml mth off <<< "$mi"
  ffmpeg -hide_banner -loglevel error -y -i "$1" -af "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=$mi:measured_TP=$mt:measured_LRA=$ml:measured_thresh=$mth:offset=$off:linear=true,aresample=48000" -c:a pcm_s24le "$2"
}
norm out/premix.wav out/mix.wav
norm out/music.wav out/music-only.wav
for f in out/mix.wav out/music-only.wav; do
  echo "$f: $(ffmpeg -hide_banner -nostats -i $f -af ebur128=peak=true -f null - 2>&1 | grep -A14 Summary | grep -E ' I:|Peak:' | tr -s ' ' | tr '\n' ' ')"
done

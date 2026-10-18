#!/usr/bin/env bash
# mux.sh <video.mp4> <out.mp4> — puts out/mix.wav under a rendered picture, exact length.
set -euo pipefail
cd "$(dirname "$0")"
ffmpeg -hide_banner -loglevel error -y -i "$1" -i out/mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k -t 15 -movflags +faststart "$2"
ffprobe -v error -show_entries stream=codec_type,width,height,r_frame_rate,nb_frames,duration -of compact "$2"

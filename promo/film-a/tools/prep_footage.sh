#!/usr/bin/env bash
# Re-encodes a FiveM recording into the film's footage slot: a 9:16 crop,
# 1080x1920, 60 fps, ALL-INTRA (-g 1) so every seek lands on a real frame.
# VP9/WebM: the Chromium that Playwright drives has no H.264 decoder.
#
#   tools/prep_footage.sh <recording> <start-seconds> [crop-center-x 0..1] [source-fps]
#
# The film uses 1.5 s from <start>: 0.5 s under beat 30 and 1 s under beats 1-2.
# [source-fps] (e.g. 24) drops duplicated frames, retimes the unique ones to that
# rate and motion-interpolates to 60 fps — for 24/30 fps sources, whose judder
# reads as single-frame pops. A 60 fps capture needs nothing.
set -euo pipefail
in=$1; start=$2; cx=${3:-0.5}; srcfps=${4:-}
interp=""
[ -n "$srcfps" ] && interp="mpdecimate,setpts=N/(${srcfps}*TB),minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,"

out="$(dirname "$0")/../inputs/footage.webm"
ffmpeg -v error -y -ss "$start" -t 2.4 -i "$in" -an \
  -vf "crop=ih*9/16:ih:(iw-ih*9/16)*${cx}:0,${interp}scale=1080:1920:flags=lanczos,fps=60,format=yuv420p" \
  -c:v libvpx-vp9 -crf 18 -b:v 0 -g 1 -keyint_min 1 -row-mt 1 -deadline good -cpu-used 2 "$out"
ffprobe -v error -show_entries stream=width,height,r_frame_rate,nb_frames -of csv=p=0 "$out"

#!/usr/bin/env bash
# assemble.sh <work dir> <out.mp4> [music file]
#
# Builds the Short from <work>/c1.mp4 … c4.mp4 (the generated 3D clips; their
# own audio is dropped), <work>/nar.wav + nar.json (tts.py) and
# <work>/captions.ass (captions.py):
#   - each clip trimmed to its narration beat and scaled to 1080x1920 @30
#   - captions burned in; the RP Forge logo + rpforge.co while the line that
#     names it plays
#   - narration over a music bed ducked under the voice, -14 LUFS / -1.5 dBTP
#
# Beats: clip 1 runs until line 3 starts, clip 2 until line 6, clip 3 until
# line 10, clip 4 to the end; the logo shows on line 12. Change BEATS/LOGO_LINE
# for a script with a different shape.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
W="$1"; OUT="$2"; MUSIC="${3:-}"
FONTS="${FONTS:-$DIR/bin/fonts}"
LOGO="$DIR/../../../frontend-react/public/icon-512.png"
BEATS="${BEATS:-2 5 9}"; LOGO_LINE="${LOGO_LINE:-11}"

read -r B1 B2 B3 B4 RP0 RP1 <<<"$(python3 - "$W/nar.json" "$BEATS" "$LOGO_LINE" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
s = [l["start"] for l in d["lines"]]
b = [s[int(i)] for i in sys.argv[2].split()]
k = int(sys.argv[3])
print(*b, d["duration"], s[k], d["lines"][k]["end"])
PY
)"
D1=$B1; D2=$(python3 -c "print(round($B2-$B1,3))"); D3=$(python3 -c "print(round($B3-$B2,3))"); D4=$(python3 -c "print(round($B4-$B3,3))")
echo "beats: c1 ${D1}s  c2 ${D2}s  c3 ${D3}s  c4 ${D4}s  logo ${RP0}-${RP1}"

V="[0:v]trim=0:${D1},setpts=PTS-STARTPTS[v1];[1:v]trim=0:${D2},setpts=PTS-STARTPTS[v2];"
V+="[2:v]trim=0:${D3},setpts=PTS-STARTPTS[v3];[3:v]trim=0:${D4},setpts=PTS-STARTPTS[v4];"
V+="[v1][v2][v3][v4]concat=n=4:v=1:a=0,scale=1080:1920:flags=lanczos,fps=30,setsar=1,"
V+="subtitles=$W/captions.ass:fontsdir=$FONTS[cap];"
V+="[5:v]scale=190:190,format=rgba,fade=in:st=${RP0}:d=0.25:alpha=1,fade=out:st=$(python3 -c "print($RP1-0.2)"):d=0.25:alpha=1[logo];"
V+="[cap][logo]overlay=(W-w)/2:250:enable='between(t,${RP0},${RP1}+0.1)',"
V+="drawtext=fontfile=$FONTS/Montserrat-Black.ttf:text='rpforge.co':fontsize=58:fontcolor=white:borderw=6:bordercolor=black:"
V+="x=(w-text_w)/2:y=460:alpha='if(lt(t,${RP0}),0,if(lt(t,${RP0}+0.25),(t-${RP0})/0.25,if(lt(t,${RP1}-0.2),1,if(lt(t,${RP1}+0.05),(${RP1}+0.05-t)/0.25,0))))'[v]"

if [ -n "$MUSIC" ]; then
  A="[4:a]aresample=48000,asplit=2[nar][key];[6:a]aresample=48000,volume=0.22,afade=t=out:st=$(python3 -c "print($B4-1.2)"):d=1.2[bed];"
  A+="[bed][key]sidechaincompress=threshold=0.04:ratio=6:attack=20:release=350[duck];"
  A+="[nar][duck]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=9[a]"
  MIN=(-i "$MUSIC")
else
  A="[4:a]aresample=48000,loudnorm=I=-14:TP=-1.5:LRA=9[a]"
  MIN=()
fi

ffmpeg -y -hide_banner -loglevel error \
  -i "$W/c1.mp4" -i "$W/c2.mp4" -i "$W/c3.mp4" -i "$W/c4.mp4" -i "$W/nar.wav" -loop 1 -i "$LOGO" "${MIN[@]}" \
  -filter_complex "$V;$A" -map "[v]" -map "[a]" -t "$B4" \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 -movflags +faststart "$OUT"

# One-pass loudnorm lands 1-2 LU short, and YouTube only ever turns a Short
# down, never up: measure and make up the difference under a -1.5 dB limiter.
I=$(ffmpeg -hide_banner -i "$OUT" -vn -af ebur128 -f null - 2>&1 | awk '$1=="I:"{v=$2} END{print v}')
G=$(python3 -c "print(round(-14 - $I, 2))")
ffmpeg -y -hide_banner -loglevel error -i "$OUT" -map 0:v -map 0:a -c:v copy \
  -af "volume=${G}dB,alimiter=limit=0.84:level=disabled" -c:a aac -b:a 192k -ar 48000 -movflags +faststart "$OUT.tmp.mp4"
mv "$OUT.tmp.mp4" "$OUT"
echo "done: $OUT ($(du -h "$OUT" | cut -f1), loudness $I LUFS + ${G} dB)"

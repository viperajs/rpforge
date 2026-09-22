#!/usr/bin/env bash
# slides.sh <out.mp4> <wide|tall> <секунди на кадър> <картинка> [картинка...]
#
# Прави клип от неподвижни картинки: бавен Ken Burns зум на всяка + плавен
# преход (xfade) между тях, fade in/out в двата края.
#
# ЗАЩО ОТДЕЛНО ОТ build.sh: build.sh лепи сегментите през concat, а concat не
# умее преходи — рязка смяна между два рекламни банера изглежда евтино.
# Тук всичко е едно filter_complex, затова xfade работи.
#
# Мащабираме до 2x преди zoompan нарочно: zoompan интерполира в изходния
# размер и на 1x зърни — трепти видимо при бавен зум.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FF="$DIR/bin/ffmpeg"
[ -x "$FF" ] || { echo "няма ffmpeg — пусни $DIR/setup.sh"; exit 1; }

OUT="$1"; RATIO="$2"; PER="$3"; shift 3
[ $# -ge 1 ] || { echo "трябва поне една картинка"; exit 1; }
if [ "$RATIO" = "tall" ]; then W=1080; H=1920; else W=1920; H=1080; fi

FPS=30
XF=0.8                                  # времетраене на прехода
FRAMES=$(awk "BEGIN{printf \"%d\", $PER*$FPS}")
N=$#
TOTAL=$(awk "BEGIN{printf \"%.3f\", $N*$PER-($N-1)*$XF}")

args=(-y -hide_banner -loglevel error)
for IMG in "$@"; do args+=(-loop 1 -t "$PER" -i "$IMG"); done

FC=""
i=0
for _ in "$@"; do
  # Нечетните кадри се приближават, четните се отдалечават — редуването пази
  # окото будно, докато еднопосочният зум приспива.
  if [ $((i % 2)) -eq 0 ]; then
    Z="z='min(zoom+0.00035,1.12)'"
  else
    Z="z='if(eq(on,0),1.12,max(zoom-0.00035,1.0))'"
  fi
  FC+="[$i:v]scale=$((W*2)):$((H*2)):force_original_aspect_ratio=decrease,"
  FC+="pad=$((W*2)):$((H*2)):(ow-iw)/2:(oh-ih)/2:color=0x0B0E14,"
  FC+="zoompan=$Z:d=$FRAMES:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=${W}x${H}:fps=$FPS,"
  FC+="setsar=1,format=yuv420p[v$i];"
  i=$((i+1))
done

LAST="[v0]"
off=0
for (( j=1; j<N; j++ )); do
  off=$(awk "BEGIN{printf \"%.3f\", $off+$PER-$XF}")
  FC+="${LAST}[v$j]xfade=transition=fade:duration=$XF:offset=$off[x$j];"
  LAST="[x$j]"
done

FADE=$(awk "BEGIN{printf \"%.3f\", $TOTAL-0.6}")
FC+="${LAST}fade=t=in:st=0:d=0.5,fade=t=out:st=$FADE:d=0.6[out]"

"$FF" "${args[@]}" -filter_complex "$FC" -map "[out]" \
  -an -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -movflags +faststart \
  -r $FPS -t "$TOTAL" "$OUT"
echo "$OUT ($TOTAL сек, ${W}x${H})"

#!/usr/bin/env bash
# build.sh <out.mp4> <wide|tall> <сегмент> [сегмент...]
#
# Сегментът е едно от:
#   card:<секунди>:<заглавие>|<подзаглавие>|<надзаглавие>
#   clip:<файл.mp4>[:<начало>:<времетраене>]
#
# Всичко се нормализира до еднакъв размер/fps/pix_fmt, иначе concat се чупи
# тихо — първият поток определя формата и следващите се мачкат.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FF="$DIR/bin/ffmpeg"
[ -x "$FF" ] || { echo "няма ffmpeg — пусни $DIR/setup.sh"; exit 1; }

OUT="$1"; RATIO="$2"; shift 2
if [ "$RATIO" = "tall" ]; then W=1080; H=1920; else W=1920; H=1080; fi
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
LIST="$TMP/list.txt"; : > "$LIST"; i=0

norm() { # <вход> <изход> [ss] [t]
  local IN="$1" O="$2" SS="${3:-}" T="${4:-}"
  local args=(-y -hide_banner -loglevel error)
  [ -n "$SS" ] && args+=(-ss "$SS")
  args+=(-i "$IN")
  [ -n "$T" ] && args+=(-t "$T")
  "$FF" "${args[@]}" \
    -vf "scale=${W}:${H}:force_original_aspect_ratio=decrease,pad=${W}:${H}:(ow-iw)/2:(oh-ih)/2:color=0x0B0E14,fps=30,setsar=1" \
    -an -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p "$O"
}

for SEG in "$@"; do
  i=$((i+1)); PART="$TMP/p$(printf '%03d' $i).mp4"
  case "$SEG" in
    card:*)
      REST="${SEG#card:}"; SECS="${REST%%:*}"; TEXT="${REST#*:}"
      IFS='|' read -r T S K <<< "$TEXT" || true
      node "$DIR/card.js" "$TMP/c$i.png" "$RATIO" "$T" "${S:-}" "${K:-}" >/dev/null
      "$FF" -y -hide_banner -loglevel error -loop 1 -i "$TMP/c$i.png" -t "$SECS" \
        -vf "scale=${W}:${H},fps=30,setsar=1" -an -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p "$PART"
      ;;
    clip:*)
      REST="${SEG#clip:}"; F="${REST%%:*}"; R2="${REST#*:}"
      if [ "$R2" != "$REST" ]; then SS="${R2%%:*}"; T2="${R2#*:}"; else SS=""; T2=""; fi
      [ -f "$F" ] || { echo "липсва кадър: $F"; exit 1; }
      norm "$F" "$PART" "$SS" "$T2"
      ;;
    *) echo "непознат сегмент: $SEG"; exit 1 ;;
  esac
  echo "file '$PART'" >> "$LIST"
done

"$FF" -y -hide_banner -loglevel error -f concat -safe 0 -i "$LIST" -c copy "$OUT"
DUR=$("$FF" -hide_banner -i "$OUT" 2>&1 | grep Duration | sed 's/.*Duration: \([^,]*\).*/\1/' || true)
echo "готово: $OUT  ${W}x${H}  $DUR  ($(du -h "$OUT" | cut -f1))"

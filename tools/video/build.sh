#!/usr/bin/env bash
# build.sh <out.mp4> <wide|tall> <сегмент> [сегмент...]
#
# Сегментът е едно от:
#   card:<секунди>:<заглавие>|<подзаглавие>|<надзаглавие>
#   clip:<файл.mp4>[:<начало>:<времетраене>[:<ШxВ+X+Y>]]
#     Последното поле изрязва правоъгълник от източника и го увеличава върху
#     размазан фон — нужно е при 16:9 източник във вертикален кадър.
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

norm() { # <вход> <изход> [ss] [t] [crop]
  # crop е "ШxВ+X+Y" — изрязва този правоъгълник от източника, увеличава го до
  # ширината на кадъра и го слага върху размазан фон от същия кадър.
  #
  # ЗАЩО: NUI записите са 1920x1080. Само pad-нати в 9:16 панелът излиза
  # мъничък между две черни ивици — негледаемо на телефон. Кропът го изважда
  # едър, а размазаният фон запълва остатъка вместо чернота.
  local IN="$1" O="$2" SS="${3:-}" T="${4:-}" CROP="${5:-}"
  local args=(-y -hide_banner -loglevel error)
  [ -n "$SS" ] && args+=(-ss "$SS")
  args+=(-i "$IN")
  [ -n "$T" ] && args+=(-t "$T")

  local VF
  if [ -n "$CROP" ]; then
    local CW CH CX CY
    CW="${CROP%%x*}"; local R="${CROP#*x}"
    CH="${R%%+*}"; R="${R#*+}"; CX="${R%%+*}"; CY="${R#*+}"
    VF="[0:v]scale=${W}:${H}:force_original_aspect_ratio=increase,crop=${W}:${H},gblur=sigma=28,eq=brightness=-0.16[bgv];"
    VF+="[0:v]crop=${CW}:${CH}:${CX}:${CY},scale=${W}:-2:flags=lanczos[fg];"
    VF+="[bgv][fg]overlay=(W-w)/2:(H-h)/2,fps=30,setsar=1[v]"
    "$FF" "${args[@]}" -filter_complex "$VF" -map "[v]" \
      -an -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p "$O"
  else
    "$FF" "${args[@]}" \
      -vf "scale=${W}:${H}:force_original_aspect_ratio=decrease,pad=${W}:${H}:(ow-iw)/2:(oh-ih)/2:color=0x0B0E14,fps=30,setsar=1" \
      -an -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p "$O"
  fi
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
      # clip:<файл>[:<начало>:<времетраене>[:<ШxВ+X+Y>]]
      IFS=':' read -r _ F SS T2 CROP <<< "$SEG" || true
      [ -f "$F" ] || { echo "липсва кадър: $F"; exit 1; }
      norm "$F" "$PART" "${SS:-}" "${T2:-}" "${CROP:-}"
      ;;
    *) echo "непознат сегмент: $SEG"; exit 1 ;;
  esac
  echo "file '$PART'" >> "$LIST"
done

"$FF" -y -hide_banner -loglevel error -f concat -safe 0 -i "$LIST" -c copy "$OUT"
DUR=$("$FF" -hide_banner -i "$OUT" 2>&1 | grep Duration | sed 's/.*Duration: \([^,]*\).*/\1/' || true)
echo "готово: $OUT  ${W}x${H}  $DUR  ($(du -h "$OUT" | cut -f1))"

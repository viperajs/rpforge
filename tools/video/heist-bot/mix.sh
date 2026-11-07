#!/usr/bin/env bash
# Смесва звука на клипа: глас + музика (свива се под гласа) + звуци.
# Изход: $1 (WAV, 48 kHz стерео, -14 LUFS).
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
A="$DIR/audio"; OUT="$1"; TMP="$(mktemp -d)"
FF="${FF:-ffmpeg}"
# Гласът: един полутон и половина по-ниско (формантите остават), EQ, компресия.
"$FF" -v error -y -i "$A/vo_dry.wav" -af "aresample=48000,rubberband=pitch=0.917:formant=preserved:pitchq=quality,highpass=f=75,\
equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3200:t=q:w=1.2:g=3,equalizer=f=9000:t=h:w=1:g=2,\
acompressor=threshold=-20dB:ratio=3.5:attack=4:release=60:makeup=4,alimiter=limit=0.89" -ac 2 "$TMP/vo.wav"
# Синтезирани звуци (whoosh, glitch, клавиши...) — същият синтезатор като другите сцени.
node -e "
const { synth } = require('$DIR/../sfx.js');
const cues = [
  { t: 0.04, k: 'riser', d: .5 }, { t: 0.55, k: 'thump' },
  { t: 1.16, k: 'whoosh' }, { t: 1.22, k: 'glitch' }, { t: 1.98, k: 'stamp' }, { t: 2.26, k: 'whoosh' },
  ...Array.from({ length: 30 }, (_, i) => ({ t: 2.5 + i * .044, k: 'key' })),
  { t: 3.92, k: 'pop' },
  ...Array.from({ length: 7 }, (_, i) => ({ t: 4.02 + i * .085, k: 'blip', n: i })),
  { t: 4.5, k: 'riser', d: .6 },
  { t: 5.80, k: 'whoosh' }, { t: 6.48, k: 'whoosh' }, { t: 7.36, k: 'whoosh' },
  { t: 8.84, k: 'whoosh' }, { t: 8.86, k: 'glitch' },
  { t: 8.90, k: 'pop' }, { t: 9.37, k: 'pop' }, { t: 9.53, k: 'pop' },
  { t: 9.98, k: 'blip', n: 4 }, { t: 10.47, k: 'blip', n: 5 }, { t: 11.04, k: 'blip', n: 6 },
  { t: 11.52, k: 'whoosh' }, { t: 11.70, k: 'pop' },
  { t: 13.72, k: 'chime' },
];
require('fs').writeFileSync('$TMP/synth.wav', synth(cues, 15));
"
"$FF" -v error -y \
  -i "$A/music.mp3" -i "$TMP/vo.wav" -i "$TMP/synth.wav" \
  -i "$A/sfx_lock.mp3" -i "$A/sfx_thermite.mp3" -i "$A/sfx_cash.mp3" \
  -filter_complex "
[0:a]aresample=48000,volume=0.7[mus];
[1:a]asplit=2[vo][vosc];
[mus][vosc]sidechaincompress=threshold=0.05:ratio=3:attack=10:release=300:makeup=1[duck];
[2:a]aresample=48000,volume=0.55[syn];
[3:a]aresample=48000,adelay=5080|5080,volume=0.9[lock];
[4:a]aresample=48000,atrim=0:1.1,afade=t=out:st=0.7:d=0.4,adelay=5840|5840,volume=0.55[therm];
[5:a]aresample=48000,atrim=0:1.8,afade=t=out:st=1.0:d=0.8,adelay=8290|8290,volume=0.8[cash];
[duck][vo][syn][lock][therm][cash]amix=inputs=6:normalize=0:duration=first,
atrim=0:15[out]" \
  -map "[out]" -ac 2 -ar 48000 -c:a pcm_f32le "$TMP/pre.wav"
# Статично усилване до -14 LUFS + лимитер. Не loudnorm: динамичният му режим
# изравнява тихото начало с дропа и дропът губи удара си.
I=$("$FF" -hide_banner -i "$TMP/pre.wav" -af ebur128 -f null - 2>&1 | awk '/Summary/{s=1} s&&/I:/{print $2; exit}')
G=$(python3 -c "print(round(-14 - ($I), 2))")
"$FF" -v error -y -i "$TMP/pre.wav" -af "volume=${G}dB,alimiter=limit=0.89:level=false" -ac 2 -ar 48000 -c:a pcm_s16le "$OUT"
echo "усилване: ${G} dB (беше ${I} LUFS)"
rm -rf "$TMP"
echo "звук: $OUT"

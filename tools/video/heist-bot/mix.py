#!/usr/bin/env python3
"""Mixes one cut's soundtrack: voice + music (ducked under the voice) + sounds.

Usage: mix.py <audio dir> <out.wav>

<audio dir> holds mix.json (and by default music.mp3 and vo_dry.wav):
  duration      seconds of the cut
  music, voice  other files to use, relative to the audio dir (a restyled cut reuses another's)
  music_volume  music level before ducking
  synth         cues for ../sfx.js (whoosh, pop, riser...) — same synthesiser as the other scenes
  samples       [{file, at, vol, trim?, fade?}] — files relative to the audio dir

Out: 48 kHz stereo 16-bit WAV at -14 LUFS (static gain + limiter; not loudnorm,
whose dynamic mode flattens the quiet intro into the drop and kills the drop).
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FF = os.environ.get('FF', 'ffmpeg')
# The voice: a semitone and a half lower (formants kept), EQ, compression.
VOICE_FX = ('aresample=48000,rubberband=pitch=0.917:formant=preserved:pitchq=quality,highpass=f=75,'
            'equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3200:t=q:w=1.2:g=3,equalizer=f=9000:t=h:w=1:g=2,'
            'acompressor=threshold=-20dB:ratio=3.5:attack=4:release=60:makeup=4,alimiter=limit=0.89')


def ff(*args):
    subprocess.run([FF, '-v', 'error', '-y', *args], check=True)


def main():
    adir, out = sys.argv[1:3]
    cfg = json.load(open(os.path.join(adir, 'mix.json')))
    dur = cfg['duration']
    with tempfile.TemporaryDirectory() as tmp:
        vo = os.path.join(tmp, 'vo.wav')
        ff('-i', os.path.join(adir, cfg.get('voice', 'vo_dry.wav')), '-af', VOICE_FX, '-ac', '2', vo)
        synth = os.path.join(tmp, 'synth.wav')
        subprocess.run(['node', '-e', f'''
const {{ synth }} = require({json.dumps(os.path.join(HERE, '..', 'sfx.js'))});
require('fs').writeFileSync({json.dumps(synth)}, synth({json.dumps(cfg['synth'])}, {dur}));'''], check=True)
        inputs = ['-i', os.path.join(adir, cfg.get('music', 'music.mp3')), '-i', vo, '-i', synth]
        graph = [f"[0:a]aresample=48000,volume={cfg['music_volume']}[mus]",
                 '[1:a]asplit=2[vo][vosc]',
                 '[mus][vosc]sidechaincompress=threshold=0.05:ratio=3:attack=10:release=300:makeup=1[duck]',
                 f"[2:a]aresample=48000,volume={cfg.get('synth_volume', 0.55)}[syn]"]
        mix = ['[duck]', '[vo]', '[syn]']
        for i, s in enumerate(cfg['samples']):
            inputs += ['-i', os.path.join(adir, s['file'])]
            ms = round(s['at'] * 1000)
            chain = 'aresample=48000'
            if 'trim' in s:
                chain += f",atrim=0:{s['trim']}"
            if 'fade' in s:
                chain += f",afade=t=out:st={s['trim'] - s['fade']}:d={s['fade']}"
            graph.append(f"[{3 + i}:a]{chain},adelay={ms}|{ms},volume={s['vol']}[s{i}]")
            mix.append(f'[s{i}]')
        graph.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=first,atrim=0:{dur}[out]")
        pre = os.path.join(tmp, 'pre.wav')
        ff(*inputs, '-filter_complex', ';'.join(graph), '-map', '[out]', '-ac', '2', '-ar', '48000', '-c:a', 'pcm_f32le', pre)
        meas = subprocess.run([FF, '-hide_banner', '-i', pre, '-af', 'ebur128', '-f', 'null', '-'],
                              capture_output=True, text=True).stderr
        lufs = float(re.findall(r'I:\s+(-?[\d.]+) LUFS', meas.split('Summary')[-1])[0])
        gain = round(-14 - lufs, 2)
        ff('-i', pre, '-af', f'volume={gain}dB,alimiter=limit=0.89:level=false', '-ac', '2', '-ar', '48000',
           '-c:a', 'pcm_s16le', out)
    print(f'звук: {out}  (усилване {gain} dB, беше {lufs} LUFS)')


if __name__ == '__main__':
    main()

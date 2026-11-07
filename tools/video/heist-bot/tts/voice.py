#!/usr/bin/env python3
"""Synthesises the voice lines with Kokoro (open model, runs locally) and lays
them on the music's hits -> <out dir>/vo_dry.wav + <out dir>/vo_lines.json.

The lines file holds the text, the voice, and "starts": where each line begins,
cut to that cut's music (tts/lines.json → audio/, tts/lines-30.json → audio-30/).

Only needed to change the words. Setup (once, ~350 MB, not committed):
  python3 -m venv /tmp/kvenv && /tmp/kvenv/bin/pip install kokoro-onnx soundfile
  curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
  curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
Usage: /tmp/kvenv/bin/python tts/voice.py <dir with the two model files> <lines.json> <out dir>

To use another voice (an ElevenLabs take, a recording), replace <out dir>/vo_dry.wav
with a 24 kHz mono WAV whose lines start at "starts", keep vo_lines.json's words,
and rerun ../build.sh.
"""
import json
import os
import sys

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

SR = 24000


def tighten(x, maxgap, keep):
    """Shortens pauses inside a line longer than maxgap seconds to keep seconds."""
    hop = int(.005 * SR)
    n = len(x) // hop
    rms = np.array([np.sqrt((x[i * hop:(i + 1) * hop] ** 2).mean()) for i in range(n)])
    quiet = rms < 0.036 * np.abs(x).max()
    out, i = [], 0
    while i < n:
        j = i
        while j < n and quiet[j] == quiet[i]:
            j += 1
        if quiet[i] and 0 < i and j < n and (j - i) * hop > maxgap * SR:
            k = int(keep * SR)
            out += [x[i * hop:i * hop + k // 2], x[j * hop - k // 2:j * hop]]
        else:
            out.append(x[i * hop:j * hop])
        i = j
    out.append(x[n * hop:])
    return np.concatenate(out)


def words_of(text, x, t0):
    """Word start/end times: split at the quietest point near each word's share of the line."""
    words = text.replace('...', ' ').split()
    hop = int(.01 * SR)
    env = np.array([np.sqrt((x[k:k + hop] ** 2).mean()) for k in range(0, len(x) - hop, hop)])
    sm = np.convolve(env, np.ones(3) / 3, 'same')
    cuts = []
    if len(words) > 1:
        lens = np.array([len(w) + 1.5 for w in words])
        for c in np.cumsum(lens)[:-1] / lens.sum() * len(sm):
            lo, hi = int(max(1, c - 8)), int(min(len(sm) - 1, c + 8))
            cuts.append(lo + int(np.argmin(sm[lo:hi])))
    b = [0] + cuts + [len(sm)]
    return [{'w': w, 't0': round(t0 + b[k] * .01, 3), 't1': round(t0 + b[k + 1] * .01, 3)} for k, w in enumerate(words)]


def main():
    models, lines_path, out = sys.argv[1:4]
    k = Kokoro(os.path.join(models, 'kokoro-v1.0.onnx'), os.path.join(models, 'voices-v1.0.bin'))
    spec = json.load(open(lines_path))
    buf = np.zeros(int(spec['duration'] * SR))
    info = []
    assert len(spec['starts']) == len(spec['lines']), 'one start per line'
    for i, (line, t0) in enumerate(zip(spec['lines'], spec['starts'])):
        x, sr = k.create(line['text'], voice=spec['voice'], speed=line.get('speed', spec['speed']), lang='en-us')
        assert sr == SR
        a = np.abs(x)
        nz = np.where(a > 0.01 * a.max())[0]
        x = x[max(0, nz[0] - int(.01 * SR)):nz[-1] + int(.04 * SR)]
        x = tighten(x, .16 if i == 2 else .09, .22 if i == 2 else .07)
        s = int(t0 * SR)
        buf[s:s + len(x)] += x[:len(buf) - s]
        info.append({'text': line['text'], 't0': t0, 't1': round(t0 + len(x) / SR, 3), 'words': words_of(line['text'], x, t0)})
        print(f'{t0:6.2f}-{info[-1]["t1"]:6.2f}  {line["text"]}')
    for a, b in zip(info, info[1:]):
        if a['t1'] > b['t0']:
            sys.exit(f'lines overlap: "{a["text"]}" ends after "{b["text"]}" starts — speed it up or move its start')
    os.makedirs(out, exist_ok=True)
    sf.write(os.path.join(out, 'vo_dry.wav'), buf / np.abs(buf).max() * .89, SR)
    json.dump(info, open(os.path.join(out, 'vo_lines.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()

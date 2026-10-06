#!/usr/bin/env python3
"""
Narration for a scene — renders each voice-over line with Kokoro (open-weights
neural TTS, Apache-2.0, runs offline on the CPU).

    python3 voice.py <out_dir> <voice> <speed> <line> [line...]

Writes <out_dir>/line<i>.wav (mono, 24 kHz, leading/trailing silence trimmed)
and prints the durations as JSON — frames.js calls this for a scene that
defines window.VO, then checks every line still fits its slot.

The model lives in bin/kokoro/ (gitignored, ~350 MB): `setup.sh --voice`.

Why Kokoro: the earlier narration (promo/HOW-TO-ADD-SOUND.md) came from a paid
online TTS that isn't reachable from here, and Microsoft's Edge voices and
HuggingFace are both blocked by this environment's network policy. Kokoro's
weights are a GitHub release download, and the result is the same on every run.
"""
import json
import os
import sys

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bin', 'kokoro')


def trim(s, sr, th=0.01):
    """Cut the silence the model pads around a line, keeping a short tail
    so the last consonant isn't clipped."""
    idx = np.where(np.abs(s) > th)[0]
    if not len(idx):
        return s
    return s[max(0, idx[0] - int(.012 * sr)): idx[-1] + int(.06 * sr)]


def main():
    out, voice, speed, *lines = sys.argv[1:]
    k = Kokoro(os.path.join(DIR, 'kokoro-v1.0.onnx'), os.path.join(DIR, 'voices-v1.0.bin'))
    os.makedirs(out, exist_ok=True)
    durs = []
    for i, text in enumerate(lines):
        s, sr = k.create(text, voice=voice, speed=float(speed), lang='en-us')
        s = trim(s, sr)
        sf.write(os.path.join(out, f'line{i}.wav'), s, sr)
        durs.append(round(len(s) / sr, 3))
    print(json.dumps(durs))


if __name__ == '__main__':
    main()

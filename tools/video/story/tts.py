"""Narration for a Short: one Kokoro take per line, joined with set pauses.

usage: tts.py <models_dir> <lines.json> <out.wav> <timings.json> [voice] [speed]

lines.json: [{"text": "...", "pause": 0.15}, ...] - pause = silence after the line.
timings.json gets each line's start/end in seconds, so captions and cuts can
be placed on the real speech instead of a guess.
"""
import json
import sys

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

models, lines_path, out_wav, out_json = sys.argv[1:5]
voice = sys.argv[5] if len(sys.argv) > 5 else "am_michael"
speed = float(sys.argv[6]) if len(sys.argv) > 6 else 1.0

kokoro = Kokoro(f"{models}/kokoro-v1.0.onnx", f"{models}/voices-v1.0.bin")
lines = json.load(open(lines_path))
parts, timings, t = [], [], 0.0
sr = 24000


def trim(x, thr=0.004):
    """Cut Kokoro's leading/trailing near-silence so pauses are exactly ours."""
    idx = np.where(np.abs(x) > thr)[0]
    if not len(idx):
        return x
    a, b = max(0, idx[0] - int(0.02 * sr)), min(len(x), idx[-1] + int(0.05 * sr))
    return x[a:b]


for ln in lines:
    samples, sr = kokoro.create(ln["text"], voice=voice, speed=speed, lang="en-us")
    samples = trim(np.asarray(samples, dtype=np.float32))
    dur = len(samples) / sr
    timings.append({"text": ln["text"], "start": round(t, 3), "end": round(t + dur, 3)})
    parts.append(samples)
    gap = float(ln.get("pause", 0.15))
    parts.append(np.zeros(int(gap * sr), dtype=np.float32))
    t += dur + gap

audio = np.concatenate(parts)
peak = float(np.max(np.abs(audio))) or 1.0
sf.write(out_wav, audio / peak * 0.89, sr)  # -1 dBFS peak
json.dump({"voice": voice, "speed": speed, "duration": round(t, 3), "lines": timings},
          open(out_json, "w"), indent=1)
print(f"{out_wav}: {t:.2f}s, {len(lines)} lines, voice {voice} x{speed}")

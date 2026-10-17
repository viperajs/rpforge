"""A quiet, curious music bed for explainer Shorts, synthesised (no samples, no claims).

usage: music.py <out.wav> <seconds> [bpm]

Am - F - C - G, one chord a bar: a soft detuned pad, a plucked arpeggio in
eighths, a sine sub on the root and a light tick on the off-beats.
Deterministic: same arguments, same file.
"""
import sys

import numpy as np
import soundfile as sf

out, secs = sys.argv[1], float(sys.argv[2])
bpm = float(sys.argv[3]) if len(sys.argv) > 3 else 92
SR = 48000
n = int(secs * SR)
t = np.arange(n) / SR
beat = 60 / bpm
bar = 4 * beat
rng = np.random.default_rng(7)

CHORDS = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]  # Am F C G (MIDI)
hz = lambda m: 440 * 2 ** ((m - 69) / 12)


def onepole(x, cut):
    a = np.exp(-2 * np.pi * cut / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):  # simple low-pass; fine for a 40 s bed
        acc = (1 - a) * v + a * acc
        y[i] = acc
    return y


pad = np.zeros(n)
sub = np.zeros(n)
for k in range(int(np.ceil(secs / bar))):
    a, b = int(k * bar * SR), min(n, int((k + 1) * bar * SR))
    if a >= n:
        break
    tt = t[a:b] - k * bar
    env = np.minimum(1, tt / 0.6) * np.minimum(1, (bar - tt) / 0.5 + 0.15)
    ch = CHORDS[k % 4]
    for m in ch:
        for det in (-0.08, 0.08):
            f = hz(m) * 2 ** (det / 12)
            pad[a:b] += env * (2 * ((f * tt) % 1) - 1) * 0.05  # detuned saw
    sub[a:b] += np.sin(2 * np.pi * hz(ch[0] - 12) * tt) * 0.16 * np.minimum(1, tt / 0.05) * np.exp(-tt / 2.5)
pad = onepole(pad, 900)

pluck = np.zeros(n)
step = beat / 2
for j in range(int(secs / step)):
    s0 = int(j * step * SR)
    ch = CHORDS[int(j * step / bar) % 4]
    m = (ch + tuple(c + 12 for c in ch))[[0, 1, 2, 4, 3, 5, 4, 2][j % 8]] + 12
    L = int(SR / hz(m))
    buf = rng.uniform(-1, 1, L)
    seg = np.zeros(min(int(0.45 * SR), n - s0))
    for i in range(len(seg)):  # Karplus-Strong
        seg[i] = buf[i % L]
        buf[i % L] = 0.5 * (buf[i % L] + buf[(i + 1) % L]) * 0.996
    pluck[s0:s0 + len(seg)] += seg * 0.07

tick = np.zeros(n)
for j in range(int(secs / beat)):
    s0 = int((j + 0.5) * beat * SR)
    L = min(int(0.04 * SR), n - s0)
    if L > 0:
        tick[s0:s0 + L] += rng.uniform(-1, 1, L) * np.exp(-np.arange(L) / (0.006 * SR)) * 0.03

mix = pad + sub + pluck + tick
fade = np.minimum(1, t / 1.5) * np.minimum(1, (secs - t) / 1.5)
mix = mix * fade
mix = mix / np.max(np.abs(mix)) * 0.7
sf.write(out, np.stack([mix, mix], 1), SR)
print(f"{out}: {secs}s @ {bpm} bpm")

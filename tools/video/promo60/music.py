"""Synthesised score for the 60 s promo (numpy, no samples — no copyright claims).

A minor, 100 BPM, cut to the edit:
   0.00–15.65  tension: sub drone, ticking hats, heartbeat, pulse bass under the montage
  15.65–18.00  riser into a hard stop
  18.00–45.60  groove: four-on-the-floor, offbeat bass Am–F–C–G, plucked arpeggio, claps
  45.60–51.20  breakdown: warm pads C–G–Am–F, no drums
  51.20–60.00  end card: pads + soft pulse, fade
usage: music.py out.wav
"""
import sys
import numpy as np

SR = 48000
DUR = 60.0
BPM = 100.0
BEAT = 60.0 / BPM
N = int(SR * DUR)
rng = np.random.default_rng(7)

L = np.zeros(N); R = np.zeros(N)


def note_hz(n):  # MIDI → Hz
    return 440.0 * 2 ** ((n - 69) / 12)


def place(sig, t, gain=1.0, pan=0.0):
    i = int(t * SR)
    if i >= N:
        return
    j = min(N, i + len(sig))
    s = sig[: j - i] * gain
    L[i:j] += s * (1 - pan) ** 0.5 if pan > 0 else s
    R[i:j] += s * (1 + pan) ** 0.5 if pan < 0 else s


def env_adsr(n, a, d, s, r, sustain_len):
    a_n, d_n, r_n = int(a * SR), int(d * SR), int(r * SR)
    sus_n = max(0, int(sustain_len * SR) - a_n - d_n)
    e = np.concatenate([np.linspace(0, 1, max(a_n, 1)), np.linspace(1, s, max(d_n, 1)),
                        np.full(sus_n, s), np.linspace(s, 0, max(r_n, 1))])
    return e[:n] if len(e) >= n else np.pad(e, (0, n - len(e)))


def onepole_lp(x, fc):
    a = np.exp(-2 * np.pi * fc / SR)
    y = np.empty_like(x); acc = 0.0
    for k in range(len(x)):  # fine for short notes
        acc = (1 - a) * x[k] + a * acc
        y[k] = acc
    return y


def lp_fast(x, fc):
    # FFT low-pass (for long buffers)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / np.sqrt(1 + (f / fc) ** 4)
    return np.fft.irfft(X, len(x))


def hp_fast(x, fc):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= (f / fc) ** 2 / np.sqrt(1 + (f / fc) ** 4)
    return np.fft.irfft(X, len(x))


def saw(freq, n, detune=0.0):
    t = np.arange(n) / SR
    ph = (freq * (1 + detune)) * t
    return 2 * (ph - np.floor(ph + 0.5))


# ---------------- instruments ----------------
def kick(gain=1.0):
    n = int(0.42 * SR); t = np.arange(n) / SR
    f = 46 + 110 * np.exp(-t * 28)
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t * 7.5)
    click = rng.standard_normal(n) * np.exp(-t * 300) * 0.25
    return (body + click) * gain


def clap(gain=1.0):
    n = int(0.3 * SR); t = np.arange(n) / SR
    x = rng.standard_normal(n)
    x = hp_fast(lp_fast(x, 2600), 900)
    e = np.exp(-t * 22) + 0.6 * (np.exp(-np.maximum(t - .012, 0) * 60) * (t > .012)) + 0.5 * (np.exp(-np.maximum(t - .024, 0) * 60) * (t > .024))
    return x * e * gain * 0.9


def hat(gain=1.0, decay=55):
    n = int(0.09 * SR); t = np.arange(n) / SR
    x = hp_fast(rng.standard_normal(n), 7000)
    return x * np.exp(-t * decay) * gain * 0.5


def bass(midi, length, gain=1.0):
    n = int((length + 0.08) * SR)
    x = saw(note_hz(midi), n) + 0.5 * saw(note_hz(midi), n, 0.004)
    x = onepole_lp(x, 380)
    x += 0.6 * np.sin(2 * np.pi * note_hz(midi) * np.arange(n) / SR)
    return x * env_adsr(n, 0.005, 0.12, 0.65, 0.07, length) * gain * 0.55


def pluck(midi, gain=1.0):
    n = int(0.5 * SR); t = np.arange(n) / SR
    f = note_hz(midi)
    x = np.sign(np.sin(2 * np.pi * f * t)) * 0.5 + saw(f, n, 0.003) * 0.5
    x = onepole_lp(x, 2400)
    return x * np.exp(-t * 9) * gain * 0.22


def pad(midis, length, gain=1.0, cutoff=1400):
    n = int((length + 1.2) * SR)
    x = np.zeros(n)
    for m in midis:
        f = note_hz(m)
        for d in (-0.006, 0.0, 0.0065):
            x += saw(f, n, d)
    x = lp_fast(x / (3 * len(midis)), cutoff)
    return x * env_adsr(n, 0.6, 0.4, 0.85, 1.1, length) * gain * 0.55


def riser(length, gain=1.0):
    n = int(length * SR); t = np.arange(n) / SR
    p = t / length
    noise = hp_fast(rng.standard_normal(n), 400) * p ** 2
    f = 180 + 1400 * p ** 2
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * p ** 3 * 0.4
    return (noise * 0.35 + tone) * gain


def drone(length, gain=1.0):
    n = int(length * SR); t = np.arange(n) / SR
    x = np.sin(2 * np.pi * 55 * t) + 0.5 * np.sin(2 * np.pi * 82.41 * t) + 0.25 * np.sin(2 * np.pi * 110.3 * t)
    x += 0.25 * lp_fast(rng.standard_normal(n), 220)
    e = np.minimum(1, t / 1.5) * np.minimum(1, (length - t) / 0.4)
    return x * e * gain * 0.4


def reverb(x, seconds=2.2, mix=0.28):
    n = int(seconds * SR)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 3.0 / seconds * 2.3)
    ir = lp_fast(ir, 5000)
    ir /= np.sqrt(np.sum(ir ** 2))
    wet = np.fft.irfft(np.fft.rfft(x, len(x) + n) * np.fft.rfft(ir, len(x) + n))[: len(x)]
    return x * (1 - mix) + wet * mix * 0.9


# ---------------- arrangement ----------------
A1, A2 = 33, 45
CH = {  # chord roots (bass midi) and pad voicings
    "Am": (33, [57, 60, 64]), "F": (29, [57, 60, 65]), "C": (36, [55, 60, 64]), "G": (31, [55, 59, 62]),
}
PROG = ["Am", "F", "C", "G"]

pads = np.zeros(N); plucks = np.zeros(N)


def add_to(buf, sig, t, gain=1.0):
    i = int(t * SR)
    if i >= N:
        return
    j = min(N, i + len(sig))
    buf[i:j] += sig[: j - i] * gain


# tension 0–15.65
place(drone(15.9, 0.9), 0.0)
for k in range(int(15.6 / (BEAT / 2))):  # ticking 8ths, quiet
    t = k * BEAT / 2
    if t > 2.6:
        place(hat(0.35 if k % 2 else 0.55, 70), t, pan=0.25 if k % 2 else -0.25)
for t in np.arange(3.0, 15.6, 1.2):  # heartbeat
    place(kick(0.55), t); place(kick(0.35), t + 0.22)
for k, t in enumerate(np.arange(7.95, 15.5, BEAT / 2)):  # pulse bass under the montage
    place(bass(A1, BEAT / 2 * 0.8, 0.8), t)
place(riser(2.3, 0.9), 15.65)

# groove 18.0–45.6
t0 = 18.0
bar = 4 * BEAT
for b in range(int((45.6 - t0) / bar) + 1):
    tb = t0 + b * bar
    if tb >= 45.6:
        break
    chord = PROG[b // 2 % 4]
    root, voicing = CH[chord]
    if b % 2 == 0:
        add_to(pads, pad(voicing, 2 * bar, 0.55, 1100), tb)
    for q in range(4):
        tq = tb + q * BEAT
        if tq >= 45.6:
            break
        place(kick(0.95), tq)
        if q in (1, 3):
            place(clap(0.55), tq)
        place(hat(0.45), tq + BEAT / 2, pan=0.3)
        place(hat(0.22), tq + BEAT / 4, pan=-0.3); place(hat(0.22), tq + 3 * BEAT / 4, pan=-0.3)
        place(bass(root, BEAT / 2 * 0.85, 0.9), tq + BEAT / 2)
        # arpeggio 16ths through the voicing (one octave up)
        for s in range(4):
            m = voicing[(q * 4 + s) % 3] + 12
            add_to(plucks, pluck(m, 0.9 if s == 0 else 0.6), tq + s * BEAT / 4)

# breakdown 45.6–51.2: warm pads, no drums
for i, (name, at, ln) in enumerate([("C", 45.6, 1.4), ("G", 47.0, 1.4), ("Am", 48.4, 1.4), ("F", 49.8, 1.6)]):
    root, voicing = CH[name]
    add_to(pads, pad([v + 12 for v in voicing] + voicing, ln + 0.3, 0.7, 1800), at)
    place(bass(root, ln, 0.45), at)
place(riser(1.2, 0.6), 50.0)

# end card 51.2–60
add_to(pads, pad([57, 60, 64, 69], 7.6, 0.85, 1600), 51.2)
place(bass(A1, 7.0, 0.6), 51.2)
for t in np.arange(51.2, 58.4, BEAT):
    place(kick(0.5), t)
    place(hat(0.25), t + BEAT / 2, pan=0.25)

pads = reverb(pads, 2.8, 0.35)
plucks = reverb(plucks, 1.6, 0.3)
# ping-pong delay on plucks
d = int(BEAT * 0.75 * SR)
pl_L = plucks.copy(); pl_R = plucks.copy()
pl_R[d:] += plucks[:-d] * 0.35; pl_L[2 * d:] += plucks[:-2 * d] * 0.2
L += pads + pl_L * 0.9
R += pads + pl_R * 0.9

# hard stop before the drop at 18.0 and master
gap = (np.arange(N) / SR >= 17.86) & (np.arange(N) / SR < 18.0)
L[gap] *= 0.05; R[gap] *= 0.05
fade = np.clip((DUR - np.arange(N) / SR) / 1.6, 0, 1)
L *= fade; R *= fade
peak = max(np.max(np.abs(L)), np.max(np.abs(R)))
L = np.tanh(L / peak * 1.3) * 0.89; R = np.tanh(R / peak * 1.3) * 0.89
out = np.stack([L, R], axis=1)
pcm = (out * 32767).astype(np.int16)
import wave
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
print("music", sys.argv[1])

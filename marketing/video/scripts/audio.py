#!/usr/bin/env python3
"""The explainer's soundtrack: an original score and sound effects made here
from oscillators and noise (no samples, no third-party audio of any kind), the
voice-over placed chapter by chapter, the music ducked under the voice, and the
mix mastered to -14 LUFS integrated with its true peak at or under -1 dBTP.

    node scripts/export-timeline.mts          # build/timeline.json: segments, cues, marks
    python3 scripts/audio.py                  # build/mix.wav and build/mix-report.json
    python3 scripts/audio.py --mux 9x16 16x9  # + out/rpforge-unaware-explainer-<cut>.mp4

Needs numpy, scipy and ffmpeg. Deterministic: the same timeline gives the same
mix. The picture and every sound share one clock (src/lib/beats.ts), so a new
voice-over take re-times both.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import minimum_filter1d, uniform_filter1d
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

HERE = Path(__file__).resolve().parent.parent
SR = 48_000
TARGET_LUFS = -14.0
CEILING_DBTP = -1.5          # a margin under -1 dBTP for the AAC encode
rng = np.random.default_rng(20261203)


# ── building blocks ──────────────────────────────────────────────────────────

def n_of(seconds: float) -> int:
    return max(1, int(round(seconds * SR)))


def times(n: int) -> np.ndarray:
    return np.arange(n) / SR


def sos(kind: str, f, order: int = 2):
    return butter(order, f, kind, fs=SR, output='sos')


def lp(x, f, order=2):
    return sosfilt(sos('lowpass', min(f, SR / 2 - 100), order), x)


def hp(x, f, order=2):
    return sosfilt(sos('highpass', f, order), x)


def bp(x, lo, hi, order=2):
    return sosfilt(sos('bandpass', [lo, min(hi, SR / 2 - 100)], order), x)


def sweep_bp(x, f0, f1, q=1.4, steps=48):
    """Noise through a band-pass whose centre glides from f0 to f1 (log), block by block."""
    out = np.zeros_like(x)
    edges = np.linspace(0, len(x), steps + 1).astype(int)
    for i in range(steps):
        a, b = edges[i], edges[i + 1]
        if b <= a:
            continue
        fc = f0 * (f1 / f0) ** ((i + 0.5) / steps)
        lo, hi = fc / (1 + 1 / q), fc * (1 + 1 / q)
        pad = min(a, 2048)
        seg = bp(x[a - pad:b], max(lo, 30), min(hi, SR / 2 - 200))
        out[a:b] = seg[pad:]
    return out


def phase_of(freq, n):
    f = np.broadcast_to(np.asarray(freq, dtype=float), (n,))
    return 2 * np.pi * np.cumsum(f) / SR


def sine(freq, n):
    return np.sin(phase_of(freq, n))


def saw(freq, n, detune_cents=0.0):
    f = np.broadcast_to(np.asarray(freq, dtype=float), (n,)) * 2 ** (detune_cents / 1200)
    ph = np.cumsum(f) / SR + rng.uniform()
    return 2 * (ph % 1.0) - 1


def adsr(n, a=0.005, d=0.1, s=0.0, r=0.05, hold=None):
    """Attack, decay to sustain s, held until `hold` seconds, then released."""
    t = times(n)
    hold = (n / SR - r) if hold is None else hold
    e = np.where(t < a, t / max(a, 1e-5), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-5)))
    rel = np.clip(1 - (t - hold) / max(r, 1e-5), 0, 1)
    return e * np.where(t > hold, rel, 1.0)


def decay(n, tau, attack=0.002):
    t = times(n)
    return np.minimum(1, t / attack) * np.exp(-t / tau)


def norm_peak(x, peak=1.0):
    m = np.max(np.abs(x)) if len(x) else 0
    return x * (peak / m) if m > 0 else x


def midi(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


class Bus:
    """A stereo track; sounds are added at a time with a gain and a pan."""

    def __init__(self, seconds: float):
        self.x = np.zeros((n_of(seconds) + SR * 3, 2))

    def add(self, at: float, mono: np.ndarray, gain=1.0, pan=0.0, stereo: np.ndarray | None = None):
        i = n_of(at) if at > 0 else 0
        if stereo is None:
            l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
            stereo = np.stack([mono * l, mono * r], axis=1) * np.sqrt(2)
        j = min(len(self.x), i + len(stereo))
        if j > i:
            self.x[i:j] += stereo[: j - i] * gain


def reverb_ir(seconds=1.8, tau=0.42):
    n = n_of(seconds)
    t = times(n)
    ir = np.stack([rng.standard_normal(n), rng.standard_normal(n)], axis=1)
    ir *= np.exp(-t / tau)[:, None]
    ir = np.stack([lp(ir[:, 0], 5200), lp(ir[:, 1], 5200)], axis=1)
    ir[: n_of(0.012)] = 0          # pre-delay
    return ir / np.sqrt(np.sum(ir ** 2, axis=0, keepdims=True))


def reverb(x: np.ndarray, ir: np.ndarray, wet=0.3):
    wet_l = fftconvolve(x[:, 0], ir[:, 0])[: len(x)]
    wet_r = fftconvolve(x[:, 1], ir[:, 1])[: len(x)]
    return x + wet * np.stack([wet_l, wet_r], axis=1)


# ── sound effects ────────────────────────────────────────────────────────────
# One function per cue kind in src/lib/beats.ts cues(); each returns mono audio
# with a peak of about 1 (the mix sets levels) or a stereo array.

def sfx_whoosh(dur=0.5, f0=250, f1=3200, peak_at=0.6):
    n = n_of(dur)
    t = times(n) / dur
    env = np.where(t < peak_at, (t / peak_at) ** 2, ((1 - t) / (1 - peak_at)) ** 1.5)
    x = sweep_bp(rng.standard_normal(n), f0, f1, q=1.2) * env
    pan = np.linspace(-0.6, 0.6, n)
    l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    st = np.stack([x * l, x * r], axis=1) * np.sqrt(2)
    return norm_peak(st)


def sfx_whoosh_low(dur=0.8):
    return sfx_whoosh(dur, 90, 900, 0.55)


def sfx_suck(dur=0.55):
    n = n_of(dur)
    t = times(n) / dur
    x = sweep_bp(rng.standard_normal(n), 3500, 180, q=1.3) * t ** 2.2
    return norm_peak(x)


def sfx_swoosh(dur=0.28):
    return sfx_whoosh(dur, 500, 4500, 0.5)


def sfx_title(dur=0.5):
    n = n_of(dur)
    t = times(n)
    tom = sine(150 * np.exp(-t / 0.08) + 70, n) * decay(n, 0.12)
    air = hp(rng.standard_normal(n), 5000) * decay(n, 0.05) * 0.35
    shimmer = sine(midi(86), n) * decay(n, 0.35, 0.01) * 0.12
    return norm_peak(tom + air + shimmer)


def sfx_pop(dur=0.12):
    n = n_of(dur)
    t = times(n)
    body = sine(320 + 520 * np.exp(-t / 0.018), n) * decay(n, 0.035, 0.001)
    click = hp(rng.standard_normal(n), 2500) * decay(n, 0.004, 0.0005) * 0.4
    return norm_peak(body + click)


def sfx_blip_down(dur=0.22):
    n = n_of(dur)
    t = times(n)
    f = 880 * (330 / 880) ** (t / dur)
    x = np.sign(sine(f, n)) * 0.35 + sine(f, n) * 0.65
    return norm_peak(lp(x, 2400) * decay(n, 0.09, 0.003))


def sfx_thud(dur=0.4):
    n = n_of(dur)
    t = times(n)
    x = sine(42 + 60 * np.exp(-t / 0.04), n) * decay(n, 0.16) + lp(rng.standard_normal(n), 500) * decay(n, 0.04) * 0.4
    return norm_peak(x)


def sfx_error_tick(dur=0.07):
    n = n_of(dur)
    x = np.sign(sine(1150, n)) * 0.5 + sine(2300, n) * 0.3
    return norm_peak(lp(x, 4000) * adsr(n, 0.002, 0.03, 0.4, 0.01))


def sfx_impact(dur=1.4):
    n = n_of(dur)
    t = times(n)
    sub = sine(34 + 70 * np.exp(-t / 0.07), n) * decay(n, 0.55)
    crack = lp(rng.standard_normal(n), 2400) * decay(n, 0.08) * 0.6
    return norm_peak(sub + crack)


def sfx_clash(dur=0.9):
    n = n_of(dur)
    partials = [(523, 1.0, 0.35), (1187, 0.6, 0.25), (1789, 0.45, 0.2), (2491, 0.35, 0.15), (3307, 0.25, 0.1)]
    x = sum(a * sine(f, n) * decay(n, d) for f, a, d in partials)
    x += hp(rng.standard_normal(n), 3000) * decay(n, 0.06) * 0.8
    return norm_peak(x)


def sfx_riser(dur=1.0):
    n = n_of(dur)
    t = times(n) / dur
    noise = sweep_bp(rng.standard_normal(n), 220, 7000, q=1.6) * t ** 1.8
    tone = sine(180 * (4.2) ** t, n) * t ** 2 * 0.35
    return norm_peak(noise + tone)


def sfx_anvil(dur=1.3):
    n = n_of(dur)
    f0 = 820.0
    ratios = [(1.0, 1.0, 0.55), (2.32, 0.7, 0.4), (4.25, 0.5, 0.28), (6.63, 0.35, 0.18), (9.38, 0.2, 0.1)]
    ring = sum(a * sine(f0 * r, n) * decay(n, d, 0.0005) for r, a, d in ratios)
    thump = sine(95 + 80 * np.exp(-times(n) / 0.02), n) * decay(n, 0.09) * 0.9
    click = hp(rng.standard_normal(n), 4000) * decay(n, 0.006, 0.0003) * 0.9
    return norm_peak(ring + thump + click)


def sfx_sparkle(dur=0.9):
    n = n_of(dur)
    x = np.zeros(n)
    for _ in range(14):
        at = rng.uniform(0, dur * 0.75)
        f = rng.uniform(2600, 6200)
        m = n_of(0.18)
        i = n_of(at)
        j = min(n, i + m)
        x[i:j] += (sine(f, m) * decay(m, 0.04, 0.001))[: j - i] * rng.uniform(0.4, 1)
    return norm_peak(x)


def sfx_boom(dur=1.8):
    n = n_of(dur)
    t = times(n)
    x = sine(28 + 55 * np.exp(-t / 0.12), n) * decay(n, 0.7, 0.004)
    x += lp(rng.standard_normal(n), 900) * decay(n, 0.25) * 0.35
    return norm_peak(x)


def sfx_key(dur=0.03):
    n = n_of(dur)
    f = rng.uniform(1800, 2600)
    x = bp(rng.standard_normal(n), 1500, 6000) * decay(n, 0.006, 0.0003) + sine(f, n) * decay(n, 0.004) * 0.3
    return norm_peak(x)


def sfx_click(dur=0.05):
    n = n_of(dur)
    x = sine(1900, n) * decay(n, 0.008, 0.0005) + hp(rng.standard_normal(n), 3000) * decay(n, 0.003) * 0.5
    return norm_peak(x)


def bell(f, n, bright=1.0):
    parts = [(1.0, 1.0, 1.1), (2.0, 0.45, 0.6), (2.76, 0.3 * bright, 0.35), (5.4, 0.18 * bright, 0.18), (8.93, 0.08 * bright, 0.1)]
    return sum(a * sine(f * r, n) * decay(n, d, 0.002) for r, a, d in parts)


def sfx_chime(dur=1.4):
    n = n_of(dur)
    x = np.zeros(n)
    for k, m in enumerate((86, 90, 93)):          # D6 F#6 A6
        i = n_of(0.045 * k)
        x[i:] += bell(midi(m), n - i) * (0.9 - 0.15 * k)
    return norm_peak(x)


def sfx_file(dur=0.12):
    n = n_of(dur)
    t = times(n)
    paper = bp(rng.standard_normal(n), 2000, 7000) * decay(n, 0.02, 0.002) * 0.6
    tone = sine(700 + 500 * np.exp(-t / 0.02), n) * decay(n, 0.03) * 0.7
    return norm_peak(paper + tone)


def sfx_crack(dur=0.6):
    n = n_of(dur)
    t = times(n)
    imp = np.zeros(n)
    for _ in range(40):
        i = int(rng.uniform(0, 0.25) * SR)
        imp[i] += rng.uniform(-1, 1)
    crackle = hp(fftconvolve(imp, decay(n_of(0.01), 0.002))[:n], 1200)
    low = sine(60 + 80 * np.exp(-t / 0.03), n) * decay(n, 0.12) * 0.7
    return norm_peak(crackle * 1.5 + low)


def sfx_paste(dur=0.22):
    n = n_of(dur)
    x = np.zeros(n)
    for at in (0.0, 0.07):
        c = sfx_click()
        i = n_of(at)
        x[i: i + len(c)] += c[: n - i]
    p = sfx_pop()
    i = n_of(0.1)
    x[i: i + len(p)] += p[: n - i] * 0.8
    return norm_peak(x)


def sfx_tick(dur=0.04):
    n = n_of(dur)
    return norm_peak(sine(3100, n) * decay(n, 0.007, 0.0005) + hp(rng.standard_normal(n), 6000) * decay(n, 0.002) * 0.3)


def sfx_coin(dur=0.7):
    # Two rising bell tones a fifth apart (C6, G6): "no charge", not any game's coin.
    n = n_of(dur)
    x = bell(midi(84), n, 0.6) * 0.8
    i = n_of(0.07)
    x[i:] += bell(midi(91), n - i, 0.6)
    return norm_peak(x)


def sfx_morph(dur=0.8):
    n = n_of(dur)
    t = times(n) / dur
    f = 180 * 5 ** t
    mod = sine(f * 1.5, n) * (2 + 4 * t)
    x = np.sin(phase_of(f, n) + mod) * np.sin(np.pi * t) ** 0.8
    return norm_peak(x + sweep_bp(rng.standard_normal(n), 400, 5000) * np.sin(np.pi * t) * 0.3)


SFX = {
    'whoosh': sfx_whoosh, 'whoosh_low': sfx_whoosh_low, 'suck': sfx_suck, 'swoosh': sfx_swoosh, 'title': sfx_title,
    'pop': sfx_pop, 'blip_down': sfx_blip_down, 'thud': sfx_thud, 'error_tick': sfx_error_tick, 'impact': sfx_impact,
    'clash': sfx_clash, 'riser': sfx_riser, 'anvil': sfx_anvil, 'sparkle': sfx_sparkle, 'boom': sfx_boom,
    'key': sfx_key, 'click': sfx_click, 'chime': sfx_chime, 'file': sfx_file, 'crack': sfx_crack, 'paste': sfx_paste,
    'tick': sfx_tick, 'coin': sfx_coin, 'morph': sfx_morph,
}
# How loud each kind sits in the effects bus (dB), before the cue's own gain.
SFX_DB = {
    'key': -16, 'tick': -12, 'click': -9, 'pop': -9, 'file': -10, 'error_tick': -14, 'swoosh': -11, 'whoosh': -8,
    'whoosh_low': -7, 'suck': -7, 'title': -8, 'blip_down': -11, 'thud': -6, 'impact': -4, 'clash': -7, 'riser': -8,
    'anvil': -5, 'sparkle': -13, 'boom': -4, 'chime': -9, 'crack': -7, 'paste': -9, 'coin': -8, 'morph': -9,
}
SFX_PAN = {'key': 0.15, 'file': -0.2, 'tick': 0.25, 'pop': 0.1, 'error_tick': -0.15}


def effects(tl: dict, seconds: float) -> tuple[np.ndarray, np.ndarray]:
    """The cues as a dry bus and the part that goes to the room."""
    dry, room = Bus(seconds), Bus(seconds)
    fps = tl['fps']
    for c in tl['cues']:
        kind = c['kind']
        make = SFX[kind]
        sound = make(c['dur']) if c.get('dur') else make()
        g = c.get('gain', 1.0) * 10 ** (SFX_DB[kind] / 20)
        at = c['frame'] / fps
        pan = SFX_PAN.get(kind, 0.0) * (1 if rng.uniform() > 0.5 else -1)
        if sound.ndim == 2:
            dry.add(at, None, g, stereo=sound)
        else:
            dry.add(at, sound, g, pan)
        if kind in ('anvil', 'chime', 'sparkle', 'coin', 'clash', 'title'):
            if sound.ndim == 1:
                room.add(at, sound, g, pan)
    return dry.x, room.x


# ── the score ────────────────────────────────────────────────────────────────
# D minor while the problem is told, D major once RP Forge is on screen:
# I–V–vi–IV (D, A, Bm, G) at 100 BPM under the product chapters, the drums
# thinned where the voice carries the scene, and the last chord on the final
# hammer blow.

BPM = 100
BEAT = 60 / BPM
BAR = 4 * BEAT
PROG = [  # root (bass midi), chord tones (midi, mid register)
    (38, [62, 66, 69]),      # D
    (33, [61, 64, 69]),      # A
    (35, [62, 66, 71]),      # Bm
    (31, [62, 67, 71]),      # G
]


def kick():
    n = n_of(0.45)
    t = times(n)
    x = sine(46 + 100 * np.exp(-t / 0.03), n) * decay(n, 0.2, 0.001)
    x[:240] += rng.standard_normal(240) * np.linspace(0.35, 0, 240)
    return x


def clap():
    n = n_of(0.32)
    t = times(n)
    e = sum(np.where(t >= o, np.exp(-np.maximum(t - o, 0) / 0.01), 0) for o in (0, 0.012, 0.024)) * 0.5
    e += np.where(t >= 0.024, np.exp(-np.maximum(t - 0.024, 0) / 0.1), 0) * 0.6
    return bp(rng.standard_normal(n), 900, 4200) * e


def hat(open_=False):
    n = n_of(0.3 if open_ else 0.06)
    return hp(rng.standard_normal(n), 7500) * decay(n, 0.12 if open_ else 0.025, 0.0008)


def bass_note(m, dur):
    n = n_of(dur)
    f = midi(m)
    x = lp(saw(f, n) * 0.6 + sine(f, n) * 0.8, 420) * adsr(n, 0.004, 0.18, 0.55, 0.05)
    return x


def pad_chord(notes, dur):
    n = n_of(dur)
    x = np.zeros(n)
    for m in notes:
        for cents in (-8, 0, 8):
            x += saw(midi(m), n, cents)
    x = lp(x / (3 * len(notes)), 1500, 2)
    return x * adsr(n, 0.35, 0.6, 0.85, 0.6)


def pluck(m, dur=0.5):
    n = n_of(dur)
    t = times(n)
    f = midi(m)
    x = sum((1 / k) * sine(f * k, n) * np.exp(-t * (5 + 3.5 * k)) for k in range(1, 7))
    return x * np.minimum(1, t / 0.002)


def drone(seconds, notes=(38, 45), cutoff=320):
    n = n_of(seconds)
    t = times(n)
    x = sum(saw(midi(m), n, c) for m in notes for c in (-6, 6))
    lfo = 0.75 + 0.25 * np.sin(2 * np.pi * 0.25 * t)
    return lp(x, cutoff) * lfo / (2 * len(notes))


def score(tl: dict, seconds: float) -> tuple[np.ndarray, np.ndarray]:
    fps = tl['fps']
    mk = {k: v / fps for k, v in tl['marks'].items()}
    chapters = {c['id']: c['from'] / fps for c in tl['chapters']}
    dry, room = Bus(seconds), Bus(seconds)

    # 1 · The problem: a low drone, a heartbeat, a clock, a motif that doesn't resolve.
    t_end = mk['problem_end']
    d = drone(t_end + 0.6)
    fade = np.clip((t_end + 0.3 - times(len(d))) / 0.3, 0, 1) * np.minimum(1, times(len(d)) / 1.5)
    dry.add(0, d * fade, 0.55)
    t = 0.5
    while t < t_end - 0.2:
        dry.add(t, kick(), 0.42)
        dry.add(t + 0.24, kick(), 0.26)
        t += BAR / 2
    t = 0.5
    while t < t_end - 0.1:
        dry.add(t, hat(), 0.09, 0.3)
        t += BEAT / 2
    motif = [62, 65, 64, 60]          # D F E C: it never lands
    t, i = 1.7, 0
    while t < mk['problem_clash'] - 0.3:
        p = pluck(motif[i % 4], 0.7)
        dry.add(t, p, 0.16, -0.3)
        room.add(t, p, 0.16, -0.3)
        t += BEAT * 1.5
        i += 1
    rise_n = n_of(mk['problem_end'] - mk['problem_clash'] + 0.4)
    rise = sweep_bp(rng.standard_normal(rise_n), 300, 5000) * np.linspace(0, 1, rise_n) ** 2
    dry.add(mk['problem_clash'] - 0.4, rise, 0.12)

    # 2 · The reveal: silence for the riser, then D major blooms on the hammer blow.
    swell = pad_chord([50, 57, 62, 66, 69], chapters['build'] - mk['reveal_hit'] + 0.8)
    dry.add(mk['reveal_hit'], swell, 0.34)
    room.add(mk['reveal_hit'], swell, 0.34)
    for k, m in enumerate((74, 78, 81, 86)):     # D5 F#5 A5 D6
        b = bell(midi(m), n_of(1.6))
        dry.add(mk['reveal_word'] - 0.25 + 0.11 * k, b, 0.08)
        room.add(mk['reveal_word'] - 0.25 + 0.11 * k, b, 0.08)

    # 3 · The product: the groove, from the first chapter to the last chord.
    start, last = chapters['build'], mk['end_hit']
    bar = 0
    t = start
    fix_drop = (mk['fix_broken'] - 0.1, mk['fix_broken'] + BAR)
    while t < last - 0.05:
        root, chord = PROG[bar % 4]
        in_end = t >= chapters['end'] - 0.05
        dropped = fix_drop[0] <= t < fix_drop[1]
        seg = min(BAR, last - t)
        pc = pad_chord(chord, seg + 0.5)
        dry.add(t, pc, 0.20, 0.0)
        room.add(t, pc, 0.20, 0.0)
        for s in range(8):                       # bass on the eighths, an octave leap on the "and" of 4
            at = t + s * BEAT / 2
            if at >= last - 0.05:
                break
            m = root + (12 if s == 7 else 0)
            dry.add(at, bass_note(m, BEAT / 2 * 0.92), 0.26 if not in_end else 0.18)
        arp = [chord[0], chord[1], chord[2], chord[1] + 12, chord[2], chord[1], chord[0] + 12, chord[2]]
        if bar >= 1:
            for s in range(16):                  # sixteenth plucks, ping-pong
                at = t + s * BEAT / 4
                if at >= last - 0.05:
                    break
                p = pluck(arp[s % 8] + 12, 0.45)
                pan = -0.45 if s % 2 else 0.45
                dry.add(at, p, 0.055 if s % 4 else 0.075, pan)
                room.add(at, p, 0.05, pan)
        if not in_end and not dropped:
            for b in range(4):
                at = t + b * BEAT
                if at >= last - 0.05:
                    break
                if b in (0, 2):
                    dry.add(at, kick(), 0.5)
                if b == 2 and bar % 2 == 1:
                    dry.add(at + BEAT * 0.75, kick(), 0.3)
                if b in (1, 3):
                    c = clap()
                    dry.add(at, c, 0.16)
                    room.add(at, c, 0.1)
                for h in range(2):
                    dry.add(at + h * BEAT / 2, hat(open_=(h == 1 and b == 3)), 0.07 if h == 0 else 0.05, 0.25)
        bar += 1
        t += BAR

    # 4 · The last blow: the whole chord, a low D, and its ring to the end.
    tail = seconds - last + 1.5
    final = pad_chord([38, 50, 57, 62, 66, 69, 74], tail)
    final *= np.clip((seconds - last - times(len(final))) / 1.6, 0, 1) ** 0.7 + 0.0
    dry.add(last, final, 0.42)
    room.add(last, final, 0.42)
    for k, m in enumerate((74, 78, 81, 86, 90)):
        b = bell(midi(m), n_of(2.6))
        dry.add(last + 0.05 * k, b, 0.09)
        room.add(last + 0.05 * k, b, 0.09)
    dry.add(last, sine(midi(26), n_of(2.5)) * decay(n_of(2.5), 0.9), 0.35)
    return dry.x, room.x


# ── voice-over ───────────────────────────────────────────────────────────────

def decode(path: Path) -> np.ndarray:
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).astype(np.float64)


def voice(tl: dict, seconds: float) -> np.ndarray:
    vo = decode(HERE / tl['voice']['file'])
    vo = compress(hp(vo, 75, 2))
    out = np.zeros(n_of(seconds) + SR * 3)
    for s in tl['segments']:
        a, b = n_of(s['audioFrom']), min(len(vo), n_of(s['audioTo']))
        piece = vo[a:b].copy()
        f = min(len(piece) // 2, n_of(0.012))
        piece[:f] *= np.linspace(0, 1, f)
        piece[-f:] *= np.linspace(1, 0, f)
        i = n_of(s['at'])
        out[i:i + len(piece)] += piece
    return out


def compress(x: np.ndarray, threshold_db=-26.0, ratio=3.0, attack=0.005, release=0.12, block=96) -> np.ndarray:
    """A plain feed-forward compressor on 2 ms blocks: the voice's peaks come down
    before the master, so the limiter there has little left to do."""
    lv = envelope_db(x, block)
    over = np.maximum(lv - threshold_db, 0)
    want = -over * (1 - 1 / ratio)
    g = np.empty_like(want)
    a, r = np.exp(-block / SR / attack), np.exp(-block / SR / release)
    cur = 0.0
    for i, v in enumerate(want):
        k = a if v < cur else r
        cur = v + (cur - v) * k
        g[i] = cur
    per = np.repeat(10 ** (g / 20), block)
    per = np.concatenate([per, np.full(len(x) - len(per), per[-1] if len(per) else 1.0)])
    return x * per


def envelope_db(x: np.ndarray, block=480) -> np.ndarray:
    """RMS level of each 10 ms block, in dB."""
    n = len(x) // block * block
    r = np.sqrt(np.mean(x[:n].reshape(-1, block) ** 2, axis=1) + 1e-12)
    return 20 * np.log10(r)


def duck_gain(vo: np.ndarray, depth_db=-10.0, block=480) -> np.ndarray:
    """Music gain under the voice: down `depth_db` while it speaks, 40 ms in, 450 ms out."""
    lv = envelope_db(vo, block)
    target = np.clip((lv + 50) / 14, 0, 1)            # 0 = silence, 1 = speech
    g = np.empty_like(target)
    att, rel = np.exp(-block / SR / 0.04), np.exp(-block / SR / 0.45)
    cur = 0.0
    for i, v in enumerate(target):
        k = att if v > cur else rel
        cur = v + (cur - v) * k
        g[i] = cur
    gain_db = depth_db * g
    per_sample = np.repeat(10 ** (gain_db / 20), block)
    per_sample = np.concatenate([per_sample, np.full(len(vo) - len(per_sample), per_sample[-1])])
    return per_sample


# ── master ───────────────────────────────────────────────────────────────────

def measure(path: Path) -> dict:
    """Integrated loudness, true peak and range by ffmpeg's EBU R128 meter."""
    err = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-af', 'ebur128=peak=true',
                          '-f', 'null', '-'], capture_output=True, text=True).stderr
    summary = err[err.rfind('Summary:'):]
    def num(label):
        m = re.search(label + r':\s+(-?[\d.]+|-inf)', summary)
        return float(m.group(1)) if m and m.group(1) != '-inf' else float('-inf')
    return {'integrated_lufs': num('I'), 'lra_lu': num('LRA'), 'true_peak_dbtp': num('Peak')}


def write_wav(path: Path, x: np.ndarray):
    pcm = np.clip(x, -1, 1).astype('<f4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-',
                    '-c:a', 'pcm_s24le', str(path)], input=pcm.tobytes(), check=True)


def limit(x: np.ndarray, ceiling_db: float) -> np.ndarray:
    """Look-ahead peak limiter on the 4x oversampled peak, so true peaks stay under the ceiling."""
    c = 10 ** (ceiling_db / 20)
    peak = np.zeros(len(x))
    step, pad = SR * 10, 256
    for a in range(0, len(x), step):            # in 10 s pieces: the oversampled signal is large
        lo, hi = max(0, a - pad), min(len(x), a + step + pad)
        over = np.max(np.abs(resample_poly(x[lo:hi], 4, 1, axis=0)), axis=1)
        over = over[: (hi - lo) * 4].reshape(-1, 4).max(axis=1)
        peak[a: min(len(x), a + step)] = over[a - lo: a - lo + min(step, len(x) - a)]
    need = np.minimum(1.0, c / np.maximum(peak, 1e-9))
    look = n_of(0.004)
    g = minimum_filter1d(need, size=2 * look + 1, mode='nearest')
    g = uniform_filter1d(g, size=look, mode='nearest')
    g = np.minimum(g, minimum_filter1d(need, size=look, mode='nearest'))
    return x * g[:, None]


def master(mix: np.ndarray, tmp: Path) -> tuple[np.ndarray, dict, dict]:
    """Gain to -14 LUFS and the limiter, repeated until both hold. Also says how
    much the limiter took off (the gain against the unlimited signal)."""
    y, gain_db = mix.copy(), 0.0
    for _ in range(5):
        write_wav(tmp, y)
        m = measure(tmp)
        off = TARGET_LUFS - m['integrated_lufs']
        if abs(off) < 0.15 and m['true_peak_dbtp'] <= CEILING_DBTP + 0.2:
            break
        gain_db += off
        y = limit(mix * 10 ** (gain_db / 20), CEILING_DBTP)
    write_wav(tmp, y)
    m = measure(tmp)
    ref = mix * 10 ** (gain_db / 20)
    loud = np.max(np.abs(ref), axis=1) > 10 ** (-30 / 20)
    gr = 20 * np.log10(np.maximum(np.max(np.abs(y), axis=1), 1e-9) / np.maximum(np.max(np.abs(ref), axis=1), 1e-9))
    stats = {'gain_db': round(gain_db, 2), 'max_reduction_db': round(float(-gr[loud].min()), 2),
             'share_over_1db': round(float(np.mean(gr[loud] < -1.0)), 4)}
    return y, m, stats


# ── main ─────────────────────────────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--mux', nargs='*', default=[], help='cuts to mux with build/<cut>-silent.mp4 (9x16, 16x9)')
    args = ap.parse_args()

    tl = json.loads((HERE / 'build/timeline.json').read_text())
    seconds = tl['total'] / tl['fps']
    n = n_of(seconds)

    vo = voice(tl, seconds)
    music_dry, music_room = score(tl, seconds)
    fx_dry, fx_room = effects(tl, seconds)
    ir = reverb_ir()

    # Levels before the master: the voice at -20 dBFS RMS while it speaks, the
    # score 5 dB under it and ducked a further 10 dB when it speaks, the effects
    # on their own table (SFX_DB) under a -6 dB bus.
    speech = envelope_db(vo) > -45
    vo_rms = np.sqrt(np.mean(vo[: len(speech) * 480].reshape(-1, 480)[speech] ** 2))
    vo *= 10 ** (-20 / 20) / vo_rms
    music = music_dry + 0.35 * np.stack([fftconvolve(music_room[:, i], ir[:, i])[: len(music_room)] for i in (0, 1)], axis=1)
    active = np.max(np.abs(music), axis=1) > 1e-4
    m_rms = np.sqrt(np.mean(music[active] ** 2))
    music *= 10 ** (-25 / 20) / m_rms
    duck = duck_gain(vo)
    music *= duck[: len(music), None]
    fx = fx_dry + 0.3 * np.stack([fftconvolve(fx_room[:, i], ir[:, i])[: len(fx_room)] for i in (0, 1)], axis=1)
    fx *= 10 ** (-6 / 20)
    fx *= (0.5 + 0.5 * duck[: len(fx)] ** 0.35)[:, None]      # effects give the voice room too, a little

    total = n_of(seconds)
    mix = np.zeros((total, 2))
    mix += np.stack([vo[:total], vo[:total]], axis=1)
    mix += music[:total]
    mix += fx[:total]
    # Two frames of fade at each end, so no click.
    f = n_of(2 / 30)
    mix[:f] *= np.linspace(0, 1, f)[:, None]
    mix[-f:] *= np.linspace(1, 0, f)[:, None]

    build = HERE / 'build'
    build.mkdir(exist_ok=True)
    out = build / 'mix.wav'
    y, m, limiter = master(mix, out)
    stems = {}
    for name, part in (('voice', np.stack([vo[:total]] * 2, axis=1)), ('music', music[:total]), ('effects', fx[:total])):
        p = build / f'stem-{name}.wav'
        write_wav(p, part)
        stems[name] = measure(p)
    report = {'mix': m, 'limiter': limiter, 'stems_before_master': stems, 'seconds': seconds, 'sample_rate': SR,
              'target': {'integrated_lufs': TARGET_LUFS, 'true_peak_ceiling_dbtp': -1.0},
              'voice': tl['voice']}
    (build / 'mix-report.json').write_text(json.dumps(report, indent=1))
    print(json.dumps(m), json.dumps(limiter))

    for cut in args.mux:
        silent = build / f'{cut}-silent.mp4'
        final = HERE / f'out/rpforge-unaware-explainer-{cut}.mp4'
        final.parent.mkdir(exist_ok=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(silent), '-i', str(out), '-map', '0:v:0', '-map', '1:a:0',
                        '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-shortest',
                        '-movflags', '+faststart', str(final)], check=True)
        print(cut, json.dumps(measure(final)))
    return 0


if __name__ == '__main__':
    sys.exit(main())

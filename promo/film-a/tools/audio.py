#!/usr/bin/env python3
"""Builds out/audio.wav for the film: the music edit + every SFX cue, -14 LUFS.

    python3 tools/audio.py            (after `node tools/render.cjs --cues`)

Music: Mixkit "Savana" (House, 120 BPM) — inputs/music.mp3. The film is
7.5 bars; the edit takes three pieces of the track, each cut on a downbeat:

    film 0-4 s    main section, starts on a kick (no riser)        src 48.035 s
    film 4-12 s   the drop after the breakdown: the second hit     src 192.035 s
                  lands on beat 9 (4.0 s)
    film 12-15 s  the quiet breakdown under the black close        src 128.035 s
    loop          the kick of piece 1 returns on the loop point

Source times are the measured kick transients (the track's kicks fall on
x.035 / x.535 s); each cut starts 2 ms before its transient so the kick stays
sharp, and joins get an 8 ms equal-power crossfade.

SFX: one downloaded Mixkit file per event (assets/sfx/*.wav, never
synthesized), each placed so its measured peak lands on the cue time. A sound
that starts before 0 s or rings past 15 s wraps around the loop point.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
SR, DUR = 48000, 15.0
N = int(SR * DUR)
MUSIC = ROOT / 'inputs' / 'music.mp3'
# (film start, source start, length) in seconds — see the docstring.
PIECES = [(0.0, 48.035, 4.0), (4.0, 192.035, 8.0), (12.0, 128.035, 3.0)]
PRE = 0.002
MUSIC_GAIN = 0.62
XF = int(0.008 * SR)


def decode(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '2', '-ar', str(SR), '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def music_track():
    x = decode(MUSIC)
    out = np.zeros((N, 2), np.float32)
    for k, (f0, s0, ln) in enumerate(PIECES):
        s = int(round((s0 - PRE) * SR))
        n = int(ln * SR)
        piece = x[s:s + n + XF].copy()
        a = int(f0 * SR)
        if k > 0:   # equal-power crossfade into the previous piece's tail
            fade = np.sin(np.linspace(0, np.pi / 2, XF))[:, None]
            piece[:XF] *= fade
            out[a:a + XF] *= np.cos(np.linspace(0, np.pi / 2, XF))[:, None]
        end = min(N, a + len(piece))
        out[a:end] += piece[:end - a]
        print(f'music: film {f0:5.2f}s <- src {s0:8.3f}s')
    # The loop point: the breakdown's last 6 ms fade so the kick at 0 s is clean.
    f = int(0.006 * SR)
    out[-f:] *= np.linspace(1, 0, f)[:, None]
    return out * MUSIC_GAIN


def peak_time(y):
    m = np.abs(y).max(1)
    env = np.sqrt(np.convolve(m ** 2, np.ones(240) / 240, 'same'))
    return int(np.argmax(env))


def trim_tail(y):
    """Cut after the last moment above -40 dB of the peak (+0.2 s), with an 80 ms fade."""
    m = np.abs(y).max(1)
    env = np.sqrt(np.convolve(m ** 2, np.ones(240) / 240, 'same'))
    last = len(env) - int(np.argmax(env[::-1] > 0.01 * env.max()))
    n = min(len(y), last + int(0.2 * SR))
    y = y[:n].copy()
    f = min(n, int(0.08 * SR))
    y[-f:] *= np.linspace(1, 0, f)[:, None]
    return y


def sfx_track(cues):
    out = np.zeros((N, 2), np.float32)
    cache = {}
    for c in cues:
        name = c['s']
        if name not in cache:
            y, sr = sf.read(ROOT / 'assets' / 'sfx' / f'{name}.wav', always_2d=True, dtype='float32')
            assert sr == SR, (name, sr)
            if y.shape[1] == 1:
                y = np.repeat(y, 2, 1)
            y = trim_tail(y)
            cache[name] = (y, peak_time(y))
        y, pk = cache[name]
        if c.get('len'):
            n = int(c['len'] * SR)
            y = y[:n].copy()
            f = min(n, int(0.15 * SR))
            y[-f:] *= np.linspace(1, 0, f)[:, None]
        start = int(round(c['t'] * SR)) - pk
        idx = (start + np.arange(len(y))) % N        # wrap around the loop point
        np.add.at(out, idx, y * c['g'])
    return out


def loudnorm(src, dst):
    first = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(src), '-af',
                            'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'],
                           capture_output=True, text=True).stderr
    m = json.loads(first[first.rindex('{'):first.rindex('}') + 1])
    af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(src), '-af', af, '-ar', str(SR), '-c:a', 'pcm_s16le',
                    '-t', str(DUR), str(dst)], check=True)
    check = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(dst), '-af', 'loudnorm=print_format=json', '-f', 'null', '-'],
                           capture_output=True, text=True).stderr
    r = json.loads(check[check.rindex('{'):check.rindex('}') + 1])
    print(f"loudness: {r['input_i']} LUFS integrated, true peak {r['input_tp']} dBTP")


def main():
    cues = json.loads((ROOT / 'out' / 'cues.json').read_text())
    mix = music_track() + sfx_track(cues)
    peak = np.abs(mix).max()
    if peak > 0.99:
        mix *= 0.99 / peak
    raw = ROOT / 'out' / 'audio-raw.wav'
    sf.write(raw, mix, SR, subtype='FLOAT')
    loudnorm(raw, ROOT / 'out' / 'audio.wav')
    raw.unlink()
    print(f'out/audio.wav  ({len(cues)} SFX cues)')


if __name__ == '__main__':
    sys.exit(main())

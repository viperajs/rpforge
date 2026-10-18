#!/usr/bin/env python3
"""beats.py — detects onsets in the rendered stems and writes timing.json:
the master grid from timing.js, the kicks found in out/music.wav, the effect
hits found in out/sfx.wav, and each one's distance from its planned frame."""
import json, subprocess, wave, numpy as np, sys
T = json.loads(subprocess.check_output(['node', '-e', 'console.log(JSON.stringify(require("./timing")))']))
FPS = T['fps']

def load(path):
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', '48000', '-f', 'f32le', '-'])
    return np.frombuffer(raw, np.float32)

def onsets(x, lo, hi, thresh, min_gap_s=0.09):
    x = np.concatenate([np.zeros(2048, np.float32), x])   # so an onset at sample 0 has silence before it
    """Spectral-flux onsets in a band, 4 ms hop. Returns times in seconds."""
    sr, hop, win = 48000, 192, 1024
    n = (len(x) - win) // hop
    w = np.hanning(win); f = np.fft.rfftfreq(win, 1 / sr); band = (f >= lo) & (f < hi)
    mags = np.array([np.abs(np.fft.rfft(x[i*hop:i*hop+win] * w))[band].sum() for i in range(n)])
    flux = np.maximum(0, np.diff(mags, prepend=mags[0]))
    flux /= flux.max() + 1e-9
    out, last = [], -1e9
    for i in range(1, n - 1):
        if flux[i] > thresh and flux[i] >= flux[i-1] and flux[i] >= flux[i+1] and (i - last) * hop / sr > min_gap_s:
            out.append((i * hop + win / 2 - 2048) / sr); last = i
    return out

music, sfx = load('out/kick.wav'), load('out/sfx-events.wav')
kicks = onsets(music, 30, 120, 0.25)
hits = onsets(sfx, 600, 6000, 0.05, 0.05)
cues = json.load(open('out/cues.json'))
def match(planned, found):
    rows = []
    for p in planned:
        if not found: continue
        t = min(found, key=lambda s: abs(s * FPS - p))
        rows.append({'planned_frame': p, 'detected_frame': round(t * FPS, 2), 'off_frames': round(t * FPS - p, 2)})
    return rows
k = match(cues['kicks'], kicks)
a = T['act']
events = sorted(set([a['send'], *a['fileLand'], a['priceMark'], a['priceNote'], *a['nuiRows'], *a['checks'], a['clean'], a['url'], a['cta']]))
e = match(events, hits)
out = {
    'fps': FPS, 'frames': T['frames'], 'duration_s': T['duration'], 'bpm': round(T['bpm'], 3), 'beat_frames': T['beatFrames'],
    'beats': T['beats'], 'drop_frame': a['logo'], 'scenes': T['scenes'], 'actions': a, 'transitions': T['transitions'],
    'voice': None,
    'detected': {'kicks': k, 'sfx_hits': e,
                 'max_kick_off_frames': max(abs(r['off_frames']) for r in k),
                 'max_sfx_off_frames': max(abs(r['off_frames']) for r in e)},
}
json.dump(out, open('timing.json', 'w'), indent=1)
print('kicks', len(kicks), 'max off', out['detected']['max_kick_off_frames'], '| sfx events', len(e), 'max off', out['detected']['max_sfx_off_frames'])

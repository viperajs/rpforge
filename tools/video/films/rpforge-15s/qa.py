#!/usr/bin/env python3
"""qa.py <final.mp4> [...] — measured quality-bar numbers for each render:
format, loudness and true peak, frozen stretches, near-blank frames, low-motion time,
and whether the brand accent appears in the render. Prints a markdown table."""
import json, subprocess, sys, re
import numpy as np

def probe(v):
    j = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', v]))
    vs = next(s for s in j['streams'] if s['codec_type'] == 'video')
    return {'size': f"{vs['width']}x{vs['height']}", 'fps': vs['r_frame_rate'], 'frames': int(vs['nb_frames']), 'duration': float(j['format']['duration'])}

def loud(v):
    e = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', v, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    s = e[e.rfind('Summary'):]
    return {'lufs': float(re.search(r'I:\s+(-?[\d.]+)', s).group(1)), 'tp': float(re.search(r'Peak:\s+(-?[\d.]+)', s).group(1)), 'lra': float(re.search(r'LRA:\s+(-?[\d.]+)', s).group(1))}

def frames(v, w, h):
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', v, '-vf', f'scale={w}:{h}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'])
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)

def main(v):
    p = probe(v); a = loud(v)
    small = (240, 135) if p['size'].startswith('1920') else (135, 240)
    F = frames(v, *small).astype(np.int16)
    lum = F.mean(axis=3)
    diff = np.abs(np.diff(lum, axis=0)).mean(axis=(1, 2))
    # frozen: runs of identical-looking frames (mean abs diff < 0.05 on 0..255)
    still = diff < 0.05
    runs, cur = [], 0
    for s in still:
        cur = cur + 1 if s else 0
        runs.append(cur)
    longest = max(runs) / 60
    frozen_total = sum(1 for r in runs if r >= 30) / 60     # time inside still runs longer than 0.5 s
    low_motion = (diff < 0.15).sum() / 60
    blank = [i for i in range(len(lum)) if (lum[i] > 90).mean() < 0.0005]
    # brand accent: pixels near #f97316 anywhere in the film
    acc = np.array([0xf9, 0x73, 0x16]); hits = (np.abs(F - acc).sum(axis=3) < 45).sum()
    g = F[:, 4:10, small[0] // 2 - 3:small[0] // 2 + 3].reshape(-1, 3).mean(axis=0)
    return {**p, **a, 'longest_still_s': round(longest, 2), 'frozen_over_0.5s_total_s': round(frozen_total, 2), 'low_motion_s': round(low_motion, 2),
            'blank_frames': blank, 'accent_px': int(hits), 'ground_rgb_top_centre': [int(x) for x in g]}

rows = {v: main(v) for v in sys.argv[1:]}
print(json.dumps(rows, indent=1))

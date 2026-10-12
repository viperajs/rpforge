#!/usr/bin/env python3
"""QA for the rendered film.

    python3 tools/check.py [out/rpforge-film-A.mp4]

1. One frame per beat (mid-beat) -> out/beats/beatNN.png + out/beats/sheet.png
2. Single-frame pops: the mean absolute difference between consecutive frames;
   a frame whose difference spikes to 3x both neighbours' (and is visible at
   all) is reported. The loop seam (last frame -> first frame) is checked too.
3. Audio: integrated loudness and the loudest moments.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
VID = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'out' / 'rpforge-film-A.mp4'
W, H = 270, 480


def frames(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-vf', f'scale={W}:{H},format=gray', '-f', 'rawvideo', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32)


def beat_frames():
    out = ROOT / 'out' / 'beats'
    out.mkdir(parents=True, exist_ok=True)
    for b in range(1, 31):
        t = (b - 1) * 0.5 + 0.25
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t:.3f}', '-i', str(VID), '-frames:v', '1',
                        str(out / f'beat{b:02d}.png')], check=True)
    ims = [Image.open(out / f'beat{b:02d}.png').resize((216, 384)) for b in range(1, 31)]
    sheet = Image.new('RGB', (10 * 216 + 9 * 4, 3 * 384 + 2 * 4), (50, 50, 50))
    d = ImageDraw.Draw(sheet)
    for i, im in enumerate(ims):
        x, y = (i % 10) * 220, (i // 10) * 388
        sheet.paste(im, (x, y))
        d.rectangle([x, y, x + 44, y + 16], fill=(0, 0, 0)); d.text((x + 3, y + 2), f'b{i + 1}', fill=(255, 255, 0))
        for yy in (288, 1536):
            d.line([x, y + yy * 384 // 1920, x + 216, y + yy * 384 // 1920], fill=(0, 200, 200))
    sheet.save(out / 'sheet.png')
    print(f'beats: {out}/beat01..30.png + sheet.png')


def pops(f):
    d = np.abs(np.diff(f, axis=0)).mean(axis=(1, 2))           # d[i] = |f[i+1] - f[i]|
    seam = np.abs(f[0] - f[-1]).mean()
    found = []
    for i in range(1, len(d) - 1):
        if d[i] > 1.0 and d[i] > 3 * d[i - 1] and d[i] > 3 * d[i + 1]:
            found.append((i + 1, d[i], d[i - 1], d[i + 1]))
    print(f'frame differences: median {np.median(d):.2f}, max {d.max():.2f} at frame {int(d.argmax()) + 1} '
          f'(t={(int(d.argmax()) + 1) / 60:.3f}s)')
    print(f'loop seam (last -> first frame): {seam:.2f}  (neighbours: {d[-1]:.2f}, {d[0]:.2f})')
    # Holds: no visible change for more than 0.5 s (30 frames).
    still = d < 0.25
    run, holds = 0, []
    for i, sflag in enumerate(np.concatenate([still, still])):    # wraps through the loop
        run = run + 1 if sflag else 0
        if run == 31:
            holds.append((i - 30) % len(d))
    print('holds > 0.5 s: ' + (', '.join(f'from t={h / 60:.2f}s' for h in sorted(set(holds))) or 'none'))
    if found:
        for fr, v, a, b in found:
            print(f'  POP frame {fr} (t={fr / 60:.3f}s): diff {v:.2f} vs neighbours {a:.2f} / {b:.2f}')
    else:
        print('single-frame pops: none')
    return d, seam


def audio():
    r = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(VID), '-af', 'loudnorm=print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True).stderr
    m = json.loads(r[r.rindex('{'):r.rindex('}') + 1])
    print(f"audio: {m['input_i']} LUFS integrated, true peak {m['input_tp']} dBTP")


if __name__ == '__main__':
    f = frames(VID)
    print(f'{VID.name}: {len(f)} frames ({len(f) / 60:.2f} s at 60 fps)')
    pops(f)
    beat_frames()
    audio()

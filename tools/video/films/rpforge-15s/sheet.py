#!/usr/bin/env python3
"""sheet.py <video> <out.png> <frames: a:b:step or comma list> [cols] — labelled contact sheet of exact frames."""
import subprocess, sys, io
from PIL import Image, ImageDraw
v, out, spec = sys.argv[1:4]; cols = int(sys.argv[4]) if len(sys.argv) > 4 else 6
if ':' in spec:
    a, b, st = map(int, spec.split(':')); fr = list(range(a, b, st))
else:
    fr = sorted(int(x) for x in spec.split(','))   # ffmpeg's select emits frames in video order
w = int(subprocess.check_output(['ffprobe','-v','error','-select_streams','v','-show_entries','stream=width','-of','csv=p=0',v]).strip())
h = int(subprocess.check_output(['ffprobe','-v','error','-select_streams','v','-show_entries','stream=height','-of','csv=p=0',v]).strip())
tw = 480 if w > h else 270; th = int(tw * h / w)
sel = '+'.join(f'eq(n\\,{f})' for f in fr)
raw = subprocess.check_output(['ffmpeg','-v','error','-i',v,'-vf',f"select='{sel}',scale={tw}:{th}",'-vsync','0','-f','rawvideo','-pix_fmt','rgb24','-'])
n = len(raw) // (tw*th*3); rows = (n + cols - 1) // cols
S = Image.new('RGB', (cols*tw, rows*(th+18)), '#333'); d = ImageDraw.Draw(S)
for i in range(n):
    im = Image.frombytes('RGB', (tw, th), raw[i*tw*th*3:(i+1)*tw*th*3])
    x, y = (i % cols)*tw, (i//cols)*(th+18); S.paste(im, (x, y+18)); d.text((x+4, y+3), f'f{fr[i]}  {fr[i]/60:.2f}s', fill='#ff0')
S.save(out); print(out, n, 'frames')

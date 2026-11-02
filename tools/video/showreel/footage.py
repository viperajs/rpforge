#!/usr/bin/env python3
"""
Cuts the owner's recordings into the frames the footage episodes draw:
footage/frames/<clip>/00001.jpg… at the list's fps, cropped, for every clip in
footage/clips.js. The recordings go in footage/src/ under the names the list
gives (they are the owner's own and stay out of git); run this after putting
them there, and again for a clip whose times or crop changed:

    python3 footage.py              # every clip
    python3 footage.py p_dice hud   # just these

Each clip gets exactly round((to - from) * fps) frames (the last one repeated
if the source runs short), so frame i of a clip is always the file the page
asks for.
"""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FOOT = os.path.join(HERE, 'footage')
FFMPEG = '/usr/bin/ffmpeg' if os.path.exists('/usr/bin/ffmpeg') else os.path.join(HERE, '..', 'bin', 'ffmpeg')


def load():
    s = open(os.path.join(FOOT, 'clips.js')).read()
    s = s[s.index('window.FOOTAGE'):]
    return json.loads(s[s.index('=') + 1:s.rindex(';')])


def cut(name, clip, sources, fps, tmp):
    files = [os.path.join(FOOT, 'src', f) for f in sources[clip['src']]['files']]
    missing = [f for f in files if not os.path.exists(f)]
    if missing: raise SystemExit(f'{name}: put the recording(s) in footage/src/ first — missing {", ".join(map(os.path.basename, missing))}')
    if len(files) > 1:
        lst = os.path.join(tmp, clip['src'] + '.txt')
        with open(lst, 'w') as f: f.write(''.join(f"file '{p}'\n" for p in files))
        inp = ['-f', 'concat', '-safe', '0', '-i', lst]
    else:
        inp = ['-i', files[0]]
    n = round((clip['to'] - clip['from']) * fps)
    vf = [f'fps={fps}'] + ([f'crop={w}:{h}:{x}:{y}' for x, y, w, h in [clip['crop']]] if clip.get('crop') else [])
    out = os.path.join(FOOT, 'frames', name)
    shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
    # Seeking after the input decodes from the start: exact, and these sources are short.
    subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', *inp, '-ss', str(clip['from']), '-vf', ','.join(vf),
                    '-frames:v', str(n), '-q:v', '3', os.path.join(out, '%05d.jpg')], check=True)
    got = sorted(os.listdir(out))
    if not got: raise SystemExit(f'{name}: no frames — is "from" past the end of the source?')
    for i in range(len(got), n): shutil.copy(os.path.join(out, got[-1]), os.path.join(out, f'{i + 1:05d}.jpg'))
    mb = sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out)) / 1e6
    print(f'{name}: {n} frames ({clip["to"] - clip["from"]:.1f}s{", padded " + str(n - len(got)) if len(got) < n else ""}), {mb:.1f} MB')


def main():
    data = load(); want = sys.argv[1:] or list(data['clips'])
    unknown = [w for w in want if w not in data['clips']]
    if unknown: raise SystemExit(f'no clip {", ".join(unknown)} in footage/clips.js')
    with tempfile.TemporaryDirectory() as tmp:
        for name in want: cut(name, data['clips'][name], data['sources'], data['fps'], tmp)


if __name__ == '__main__':
    main()

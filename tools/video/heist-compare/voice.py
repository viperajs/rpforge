#!/usr/bin/env python3
"""
The narration: one line per beat, each starting at its beat's time, laid on
the cut's track and muxed into the rendered MP4s (the picture is copied, not
re-encoded). The video itself renders silent, so music can go under this.

    ELEVENLABS_API_KEY=… python3 voice.py [--cut long|short] <mp4> …   # the narrator (ElevenLabs "Brian", as the showreel)
    KOKORO_DIR=<dir> python3 voice.py [--cut long|short] <mp4> …       # a stand-in voice (Kokoro, open source) without a key

--cut long (default) is the 50 s Landscape/Vertical; --cut short the 30 s Short.
TAKES_DIR=<dir> uses takes already recorded (e.g. downloaded from an ElevenLabs
flow) named <cut>-01.mp3, <cut>-02.mp3 … by line; a line without one is synthesised.
A take up to 15% too long for its slot is sped up to fit (pitch kept).
Writes out/vo-<cut>.wav and <name>-voice.mp4 next to each input. A line that would
run into the next one stops it, with how much is too long: shorten that line.
Every line says only what the screen says (CLAIMS.md).
"""
import json, os, subprocess, sys, tempfile, urllib.request
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 48000
FFMPEG = os.environ.get('FFMPEG') or next((p for p in ('/usr/bin/ffmpeg', os.path.join(HERE, '..', 'bin', 'ffmpeg')) if os.path.exists(p)), 'ffmpeg')

# (start s, line). Beats: hook 0–4, theirs 4–20 (frozen at 9, bugs at 9.5 / 13 / 16.5), ours 20–40, table 40–46, end 46–50.
LINES = [
    (0.35, 'Same prompt. Two AI generators.'),
    (4.4, "Here's what another AI generator built. It looks fine…"),
    (7.9, '…until you read the code.'),
    (9.45, 'You need a hundred. The server rejects anything over forty.'),
    (13.1, 'Click Start Heist, and it throws an error.'),
    (16.55, 'Call the payout in a loop: five hundred dollars, every time.'),
    (20.3, 'RP Forge. Same prompt: a full heist in four stages.'),
    (24.7, 'Lockpick, thermite, wire cut, keypad. Every result is checked on the server.'),
    (32.2, 'The payout is counted by the server, never taken from the client.'),
    (36.7, 'And the code was checked automatically before delivery.'),
    (40.4, 'Same prompt. Only one of them can be won.'),
    (46.4, 'RP Forge AI. Scripts that actually run.'),
]

# The short, read faster. Beats: hook 0–3, bugs 3 / 6 / 9, ours 12–22.5 (keypad and payout 17.6, board 20.2), table 22.5, end 26.5–30.
SHORT_LINES = [
    (0.15, "Same prompt. One of these heists can't be won."),
    (3.05, 'Over forty? Rejected. You need a hundred.'),
    (6.1, 'Click Start Heist: it throws an error.'),
    (9.05, 'Spam the payout: five hundred dollars a call.'),
    (12.15, 'RP Forge: four stages, every result checked on the server.'),
    (17.65, 'The server counts the payout, not the client.'),
    (20.3, 'Checked automatically before delivery.'),
    (22.65, 'Same prompt. Only one can be won.'),
    (26.6, 'RP Forge AI. Scripts that actually run.'),
]
# cut: (length s, ElevenLabs speed, Kokoro speed, lines)
CUTS = {'long': (50.0, 1.05, 1.08, LINES), 'short': (30.0, 1.12, 1.18, SHORT_LINES)}


def decode(path):
    raw = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-i', path, '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, '<f4')


def elevenlabs(text, key, tmp, speed):
    body = {'text': text, 'model_id': 'eleven_multilingual_v2',
            'voice_settings': {'stability': .55, 'similarity_boost': .8, 'style': .15, 'use_speaker_boost': True, 'speed': speed}}
    req = urllib.request.Request('https://api.elevenlabs.io/v1/text-to-speech/nPczCjzI2devNBz1zQrb?output_format=mp3_44100_128',
                                 data=json.dumps(body).encode(), headers={'xi-api-key': key, 'content-type': 'application/json'})
    path = os.path.join(tmp, f'{abs(hash(text))}.mp3')
    with urllib.request.urlopen(req, timeout=120) as r, open(path, 'wb') as f: f.write(r.read())
    return decode(path)


def kokoro(text, kdir, tmp, speed):
    from kokoro_onnx import Kokoro
    global _K
    if '_K' not in globals(): _K = Kokoro(os.path.join(kdir, 'kokoro-v1.0.onnx'), os.path.join(kdir, 'voices-v1.0.bin'))
    audio, sr = _K.create(text.replace('…', '.'), voice='am_michael', speed=speed, lang='en-us')
    path = os.path.join(tmp, f'{abs(hash(text))}.wav')
    pcm = (np.clip(audio, -1, 1) * 32767).astype('<i2').tobytes()
    subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', '-f', 's16le', '-ar', str(sr), '-ac', '1', '-i', '-', path], input=pcm, check=True)
    return decode(path)


def fit(x, seconds):
    """x sped up (pitch kept) to last at most `seconds`, when that takes no more than 15%."""
    have = len(x) / SR
    if have <= seconds or have > seconds * 1.15: return x
    raw = (np.clip(x, -1, 1) * 32767).astype('<i2').tobytes()
    out = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-f', 's16le', '-ar', str(SR), '-ac', '1', '-i', '-',
                          '-af', f'atempo={have / seconds:.4f}', '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'], input=raw, capture_output=True, check=True).stdout
    return np.frombuffer(out, '<f4')


def trim(x, floor=.004):
    loud = np.nonzero(np.abs(x) > floor)[0]
    return x[max(0, loud[0] - 480):loud[-1] + 2400] if len(loud) else x


def main():
    args = sys.argv[1:]
    cut = 'long'
    if args[:1] == ['--cut']: cut, args = args[1], args[2:]
    if cut not in CUTS: raise SystemExit(f'--cut is one of {", ".join(CUTS)}')
    LENGTH, el_speed, ko_speed, LINES = CUTS[cut]
    videos = args
    key, kdir = os.environ.get('ELEVENLABS_API_KEY'), os.environ.get('KOKORO_DIR')
    if not key and not kdir and not os.environ.get('TAKES_DIR'): raise SystemExit('set TAKES_DIR, ELEVENLABS_API_KEY (the narrator) or KOKORO_DIR (stand-in)')
    track = np.zeros(int(SR * LENGTH), np.float32)
    with tempfile.TemporaryDirectory() as tmp:
        takes = os.environ.get('TAKES_DIR')
        def take(i, t):
            f = takes and os.path.join(takes, f'{cut}-{i + 1:02d}.mp3')
            if f and os.path.exists(f): return decode(f)
            if not key and not kdir: raise SystemExit(f'no take {f} and no ELEVENLABS_API_KEY or KOKORO_DIR to make one')
            return elevenlabs(t, key, tmp, el_speed) if key else kokoro(t, kdir, tmp, ko_speed)
        clips = [trim(take(i, t)) for i, (_, t) in enumerate(LINES)]
        clips = [fit(x, (LINES[i + 1][0] - .1 if i + 1 < len(LINES) else LENGTH - .3) - at) for i, ((at, _), x) in enumerate(zip(LINES, clips))]
        bad = []
        for i, ((at, text), x) in enumerate(zip(LINES, clips)):
            end = at + len(x) / SR
            limit = LINES[i + 1][0] - .1 if i + 1 < len(LINES) else LENGTH - .3
            print(f'{at:6.2f}–{end:6.2f}  {text}')
            if end > limit: bad.append(f'"{text}" runs {end - limit:.2f}s too long')
            s = int(at * SR); track[s:s + len(x)] += x[:len(track) - s]
        if bad: raise SystemExit('\n'.join(bad))
        out = os.path.join(HERE, 'out'); os.makedirs(out, exist_ok=True)
        raw = os.path.join(tmp, 'vo_raw.wav')
        pcm = (np.clip(track, -1, 1) * 32767).astype('<i2').tobytes()
        subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', '-f', 's16le', '-ar', str(SR), '-ac', '1', '-i', '-', raw], input=pcm, check=True)
        # Speech at -16 LUFS: loud enough on a phone, with headroom for the music under it.
        vo = os.path.join(out, f'vo-{cut}.wav')
        subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', '-i', raw, '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11',
                        '-ar', str(SR), '-ac', '2', vo], check=True)
    for v in videos:
        dst = v[:-4] + '-voice.mp4'
        subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', '-i', v, '-i', vo, '-map', '0:v', '-map', '1:a',
                        '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', dst], check=True)
        print('→', dst)


if __name__ == '__main__':
    main()

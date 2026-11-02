#!/usr/bin/env python3
"""
The showreel's soundtrack.

  Every command takes --ep <name> (default showreel); files live in data/<ep>/.

  python3 take.py [--ep <name>] [--voice <id>] [--speed 1.0]
      The take itself: ElevenLabs text-to-speech *with timestamps* →
      data/<ep>/take.json. Needs ELEVENLABS_API_KEY (never in a file here) and the
      internet; standard library only, so it can run on any machine.

  python3 audio.py voice
      data/<ep>/take.json → vo.mp3 plus vo.js, which carries every word's
      and every letter's timing and the loudness envelope. The picture cuts on
      those words and the narrator's LED mask talks with that envelope, so
      re-render after a new take.

  python3 audio.py mix
      Score + sound design, all synthesised below (no samples, no library
      music, nothing to clear), plus vo.mp3 if it exists, mixed to
      -14 LUFS → data/<ep>/mix.wav. The cue sheet is data/<ep>/events.json,
      written by `node render.js --ep <name> --events`, so every hit lands on its frame.

Needs numpy and scipy.
"""
import base64, json, math, os, subprocess, sys
import numpy as np
from scipy.signal import butter, sosfilt, lfilter

SR = 48000
HERE = os.path.dirname(os.path.abspath(__file__))
EP = sys.argv[sys.argv.index('--ep') + 1] if '--ep' in sys.argv else 'showreel'
DATA = os.path.join(HERE, 'data', EP)
FFMPEG = '/usr/bin/ffmpeg' if os.path.exists('/usr/bin/ffmpeg') else os.path.join(HERE, '..', 'bin', 'ffmpeg')

from take import SCRIPTS, LENGTHS
SCRIPT = SCRIPTS.get(EP, '')
LENGTH = LENGTHS.get(EP, 15)    # seconds
VO_START = .26                  # first word starts here
VO_LAST_END = LENGTH - .55      # the last word must be over by here (the logo needs a beat)


# ------------------------------------------------------------------ io
def ff(*args):
    subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', *args], check=True)


def read_wav(path):
    raw = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-i', path, '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype='<f4').reshape(-1, 2).copy()


def write_wav(path, x):
    x = np.clip(x, -1, 1)
    p = subprocess.run([FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-',
                        '-c:a', 'pcm_s24le', path], input=x.astype('<f4').tobytes())
    if p.returncode: raise SystemExit('ffmpeg failed writing ' + path)


# ------------------------------------------------------------------ voice
def words_from_alignment(al, offset):
    chars = al['characters']; s = al['character_start_times_seconds']; e = al['character_end_times_seconds']
    words, cur = [], None
    for c, a, b in zip(chars, s, e):
        if c.isspace():
            if cur: words.append(cur); cur = None
            continue
        if cur is None: cur = {'w': '', 's': a + offset, 'e': b + offset}
        cur['w'] += c; cur['e'] = b + offset
    if cur: words.append(cur)
    letters = [{'c': c, 's': round(a + offset, 4), 'e': round(b + offset, 4)} for c, a, b in zip(chars, s, e) if not c.isspace()]
    return words, letters


def voice():
    path = os.path.join(DATA, 'take.json')
    if not os.path.exists(path): raise SystemExit(f'no data/{EP}/take.json — record one with take.py --ep {EP} first')
    res = json.load(open(path))
    voice_id = res.get('_request', {}).get('voice', '?')
    if res.get('_request', {}).get('text', SCRIPT) != SCRIPT: print('note: the take reads an older script than take.py has now')
    raw = os.path.join(DATA, 'vo_raw.mp3')
    open(raw, 'wb').write(base64.b64decode(res['audio_base64']))
    al = res.get('alignment') or res['normalized_alignment']
    x = read_wav(raw)
    first = al['character_start_times_seconds'][0]
    last = max(al['character_end_times_seconds'])
    # Fit: start at VO_START; if the take runs long, tighten it with a
    # pitch-preserving time stretch rather than cutting words.
    span = last - first
    tempo = max(1.0, span / (VO_LAST_END - VO_START))
    if tempo > 1.0:
        print(f'take is {span:.2f}s — tightening by {tempo:.3f}x')
        tmp = os.path.join(DATA, 'vo_fast.wav')
        ff('-i', raw, '-af', f'rubberband=tempo={tempo:.4f}', '-ar', str(SR), tmp)
        x = read_wav(tmp); os.remove(tmp)
        for k in ('character_start_times_seconds', 'character_end_times_seconds'):
            al[k] = [v / tempo for v in al[k]]
        first /= tempo
    lead = int(round((VO_START - first) * SR))
    x = np.concatenate([np.zeros((lead, 2)), x]) if lead >= 0 else x[-lead:]
    n = int(LENGTH * SR); x = np.pad(x, ((0, max(0, n - len(x))), (0, 0)))[:n]
    # Kept as a small MP3 next to vo.js so the video can be rebuilt without a new take.
    tmp = os.path.join(DATA, 'vo_tmp.wav'); write_wav(tmp, x)
    ff('-i', tmp, '-c:a', 'libmp3lame', '-b:a', '256k', os.path.join(DATA, 'vo.mp3')); os.remove(tmp)
    words, letters = words_from_alignment(al, VO_START - first)
    # Loudness envelope at 100 Hz for the LED mouth and the voice ring.
    hop = SR // 100; mono = x.mean(1)
    rms = np.sqrt(np.convolve(mono ** 2, np.ones(hop * 3) / (hop * 3), 'same'))[::hop]
    env = np.clip(rms / (np.percentile(rms[rms > 1e-4], 95) + 1e-9), 0, 1.2)
    vo = {'words': [{'w': w['w'], 's': round(w['s'], 4), 'e': round(w['e'], 4)} for w in words],
          'chars': letters, 'env': [round(float(v), 3) for v in env], 'envRate': 100, 'voice': voice_id, 'text': res.get('_request', {}).get('text', SCRIPT)}
    with open(os.path.join(DATA, 'vo.js'), 'w') as f:
        f.write('// Written by audio.py from the ElevenLabs take — word timings drive the cuts.\n')
        f.write('window.VO = ' + json.dumps(vo, separators=(',', ':')) + ';\n')
    os.remove(raw)
    print(f"voice: {len(words)} words, {words[0]['s']:.2f}s → {words[-1]['e']:.2f}s → data/{EP}/vo.mp3, data/{EP}/vo.js")


# ------------------------------------------------------------------ dsp
rng = np.random.default_rng(7)
def secs(d): return int(round(d * SR))
def tt(n): return np.arange(n) / SR
def sos(kind, f, order=2):
    f = np.atleast_1d(f) / (SR / 2); f = np.clip(f, 1e-4, .999)
    return butter(order, f if len(f) > 1 else f[0], kind, output='sos')
def lp(x, f, o=2): return sosfilt(sos('lowpass', f, o), x, axis=0)
def hp(x, f, o=2): return sosfilt(sos('highpass', f, o), x, axis=0)
def bp(x, lo, hi, o=2): return sosfilt(sos('bandpass', [lo, hi], o), x, axis=0)
def noise(n): return rng.standard_normal(n)
def expdec(n, d): return np.exp(-tt(n) / d)
def phase(freq):  # freq: array (Hz per sample) → phase in cycles
    return np.cumsum(np.broadcast_to(freq, freq.shape) / SR)
def saw(freq): p = phase(freq); return 2 * (p % 1) - 1
def sq(freq, w=.5): p = phase(freq) % 1; return np.where(p < w, 1., -1.)
def sine(freq): return np.sin(2 * np.pi * phase(freq))
def note(n): return 440 * 2 ** ((n - 69) / 12)   # MIDI → Hz


def sweep_filter(x, f0, f1, kind='lowpass', block=512, curve=1.0):
    """A filter whose cutoff glides from f0 to f1 (exponentially), block by block."""
    y = np.zeros_like(x); zi = None; nb = math.ceil(len(x) / block)
    for b in range(nb):
        p = (b / max(1, nb - 1)) ** curve; f = f0 * (f1 / f0) ** p
        s = sos(kind, f) if kind != 'bandpass' else sos('bandpass', [f / 1.6, f * 1.6])
        seg = x[b * block:(b + 1) * block]
        if zi is None: zi = np.zeros((s.shape[0], 2))
        y[b * block:(b + 1) * block], zi = sosfilt(s, seg, zi=zi)
    return y


def reverb(x, size=1.0, damp=.35, wet=.3):
    """Freeverb-style: 8 damped combs + 4 allpasses per channel, decorrelated L/R."""
    combs = [1557, 1617, 1491, 1422, 1277, 1356, 1188, 1116]; alls = [556, 441, 341, 225]
    out = np.zeros((len(x), 2)); mono = x.mean(1) if x.ndim == 2 else x
    for ch, spread in enumerate((0, 23)):
        acc = np.zeros(len(mono))
        for d in combs:
            D = int((d + spread) * SR / 44100 * size); g = .84
            # y[n] = x[n] + g * lowpassed(y[n-D]) — approximated by lowpassing the feedback input once.
            a = np.zeros(D + 1); a[0] = 1; a[D] = -g * (1 - damp)
            acc += lfilter([1.0], a, mono)
        y = acc / len(combs)
        for d in alls:
            D = int((d + spread) * SR / 44100); b = np.zeros(D + 1); a = np.zeros(D + 1)
            b[0] = -.5; b[D] = 1; a[0] = 1; a[D] = -.5
            y = lfilter(b, a, y)
        out[:, ch] = y
    out = lp(out, 7000)
    dry = x if x.ndim == 2 else np.stack([x, x], 1)
    return dry * (1 - wet) + out * wet * 3


def rms_db(x, mask=None):
    x = x[mask] if mask is not None else x
    return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)


def gain_to(x, target_db, mask=None):
    return x * 10 ** ((target_db - rms_db(x, mask)) / 20)


def compress(x, thr_db=-24, ratio=3, win=.02):
    """RMS compressor: evens out a take's loud and soft syllables."""
    m = x.mean(1) if x.ndim == 2 else x
    e = np.sqrt(np.convolve(m ** 2, np.ones(secs(win)) / secs(win), 'same')) + 1e-9
    over = np.maximum(0, 20 * np.log10(e) - thr_db)
    g = 10 ** (-over * (1 - 1 / ratio) / 20)
    return x * (g[:, None] if x.ndim == 2 else g)


def limit(x, ceiling=.89, release=.08):
    """Peak limiter: the gain drops instantly to meet each peak and recovers smoothly."""
    peak = np.abs(x).max(1) if x.ndim == 2 else np.abs(x)
    need = np.minimum(1, ceiling / (peak + 1e-9))
    a = math.exp(-1 / (release * SR))
    g = lfilter([1 - a], [1, -a], need)
    g = np.minimum(g, need)
    return x * (g[:, None] if x.ndim == 2 else g)


def pan(x, p):  # p in [-1, 1]
    return np.stack([x * math.cos((p + 1) * math.pi / 4), x * math.sin((p + 1) * math.pi / 4)], 1) * 1.414


# ------------------------------------------------------------------ sound design
def s_impact(dur=1.6, f0=150, f1=38, punch=1.0, crunch=.5):
    n = secs(dur); t = tt(n)
    f = f1 + (f0 - f1) * np.exp(-t * 22)
    body = np.sin(2 * np.pi * phase(f)) * expdec(n, .32 * dur)
    hit = lp(noise(n), 3500) * expdec(n, .03) * crunch
    return np.tanh((body + hit) * 1.6 * punch) * .9


def s_whoosh(dur=.5, f0=400, f1=4000, amp=.6):
    n = secs(dur); t = tt(n); e = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2
    x = sweep_filter(noise(n), f0, f1, 'bandpass') * e
    return x / (np.abs(x).max() + 1e-9) * amp


def s_riser(dur=.6, amp=.6):
    n = secs(dur); t = tt(n); p = t / dur
    nz = sweep_filter(noise(n), 300, 9000, 'bandpass', curve=1.6) * p ** 2.2
    tone = np.sin(2 * np.pi * phase(220 + 1400 * p ** 2)) * p ** 3 * .35
    x = nz / (np.abs(nz).max() + 1e-9) + tone
    return x * amp


def s_click(amp=.5):
    n = secs(.06); t = tt(n)
    return (hp(noise(n), 2000) * expdec(n, .0025) * .9 + np.sin(2 * np.pi * 2800 * t) * expdec(n, .008) * .5) * amp


def s_key(i):
    n = secs(.05); r = np.random.default_rng(100 + i)
    x = bp(r.standard_normal(n), 1500 + 900 * r.random(), 6000) * expdec(n, .006)
    x += np.sin(2 * np.pi * (180 + 60 * r.random()) * tt(n)) * expdec(n, .012) * .5
    return x * .32


def s_badge(i):
    n = secs(.7); t = tt(n)
    f = note([69, 72, 76, 81][i % 4] + 12)
    pluck = (np.sin(2 * np.pi * f * t) + .4 * np.sin(4 * np.pi * f * t) + .15 * np.sin(6 * np.pi * f * t)) * expdec(n, .14)
    thock = lp(noise(n), 900) * expdec(n, .02) * 1.2 + np.sin(2 * np.pi * phase(110 * np.exp(-t * 30) + 60)) * expdec(n, .06)
    return (pluck * .35 + thock * .5) * .8


def s_scan(dur=.5):
    n = secs(dur); t = tt(n); p = t / dur
    x = np.sin(2 * np.pi * phase(380 + 1700 * p ** 1.5)) * (.6 + .4 * np.sin(2 * np.pi * 38 * t)) * np.sin(np.pi * p) ** .7
    return x * .22


def s_chime(notes=(76, 81, 88), gap=.07, dur=1.6, amp=.35):
    n = secs(dur); out = np.zeros(n)
    for k, m in enumerate(notes):
        f = note(m); s = secs(gap * k); t = tt(n - s)
        out[s:] += (np.sin(2 * np.pi * f * t) + .25 * np.sin(2 * np.pi * f * 2.01 * t) + .1 * np.sin(2 * np.pi * f * 3.02 * t)) * expdec(n - s, .4)
    return out * amp


def s_coin():
    n = secs(1.4); t = tt(n); out = np.zeros(n)
    for f, d, a in [(2093, .5, 1), (2793, .35, .7), (3951, .25, .5), (5274, .15, .35), (6644, .1, .2)]:
        out += np.sin(2 * np.pi * f * t) * expdec(n, d) * a
    out += hp(noise(n), 4000) * expdec(n, .004) * 2
    return out * .16


def s_decode(dur=.45):
    n = secs(dur); out = np.zeros(n); r = np.random.default_rng(5)
    for k in range(26):
        s = int(r.random() * (n - secs(.03))); m = secs(.025); f = 900 + 2600 * r.random()
        out[s:s + m] += np.sign(np.sin(2 * np.pi * f * tt(m))) * expdec(m, .006) * .25
    return lp(out, 7000)


def s_thud():
    n = secs(1.2); t = tt(n)
    body = s_impact(1.2, 120, 42, 1.1, .8)
    clank = sum(np.sin(2 * np.pi * f * t) * expdec(n, d) * a for f, d, a in [(523, .22, .5), (1245, .12, .35), (2210, .08, .25)])
    return body + clank * .25


def s_flap():
    n = secs(.35); x = lp(noise(n), 1800) * np.sin(np.pi * np.clip(tt(n) / .35, 0, 1)) ** 2
    return x * .25


def s_stream(dur):
    """Soft data chatter under the streaming code."""
    n = secs(dur); out = np.zeros(n); r = np.random.default_rng(9)
    k = 0
    for s in range(0, n - secs(.03), secs(.035)):
        if r.random() < .7:
            m = secs(.018); f = 1200 + 2200 * r.random()
            out[s:s + m] += np.sin(2 * np.pi * f * tt(m)) * expdec(m, .004) * (.08 + .05 * r.random())
        k += 1
    fade = np.minimum(1, np.minimum(tt(n) / .2, (dur - tt(n)) / .2))
    return out * fade


def s_open():
    n = secs(2.2); t = tt(n)
    boom = np.sin(2 * np.pi * phase(70 * np.exp(-t * 3) + 32)) * expdec(n, .7) * .9
    shimmer = sweep_filter(noise(n), 6000, 1200, 'bandpass') * expdec(n, .35) * .3
    return np.tanh(boom * 1.3) + shimmer


def s_shutter():
    """Camera shutter: two mechanical clicks a beat apart and a breath of air."""
    n = secs(.32); out = np.zeros(n)
    for at, g in ((0, 1), (.075, .7)):
        a = secs(at); m = secs(.03)
        out[a:a + m] += (bp(noise(m), 1800, 9000) * expdec(m, .004) + np.sin(2 * np.pi * 3400 * tt(m)) * expdec(m, .003) * .4) * g
    out += lp(noise(n), 3000) * np.sin(np.pi * np.clip(tt(n) / .32, 0, 1)) * .05
    return out * .6


def s_pop():
    n = secs(.3); t = tt(n)
    return (np.sin(2 * np.pi * phase(260 + 900 * np.exp(-t * 30))) * expdec(n, .05) * .5 + hp(noise(n), 3000) * expdec(n, .006) * .3)


def s_stamp():
    n = secs(.6); t = tt(n)
    body = np.tanh(np.sin(2 * np.pi * phase(70 + 80 * np.exp(-t * 40))) * expdec(n, .09) * 2) * .7
    return body + lp(noise(n), 2500) * expdec(n, .025) * .6


def s_zap(dur=.45):
    """A signal running down a wire: a rising tone with a buzz, then a tick."""
    n = secs(dur); t = tt(n); p = t / dur
    tone = np.sin(2 * np.pi * phase(500 + 1500 * p ** 1.3)) * (.6 + .4 * np.sign(np.sin(2 * np.pi * 60 * t))) * np.sin(np.pi * p) ** .6
    tick = np.zeros(n); m = secs(.03); tick[-m:] = np.sin(2 * np.pi * 2600 * tt(m)) * expdec(m, .006)
    return tone * .1 + tick * .3


def s_slash():
    """A blade through the logo: a fast whoosh into a short hit."""
    return np.concatenate([s_whoosh(.18, 2500, 8000, .45), s_impact(.7, 200, 70, .7, .5) * .4])


def s_rewind(dur=.45):
    """Undo: a tape pulled backwards — a falling tone over a reversed swell."""
    n = secs(dur); t = tt(n); p = t / dur
    tone = np.sin(2 * np.pi * phase(1800 * (1 - p) ** 1.5 + 200)) * np.sin(np.pi * p) ** .5 * .12
    swell = s_whoosh(dur, 500, 5000, .4)[::-1]
    return tone + swell[:n]


def s_logo():
    n = secs(3.2); t = tt(n)
    boom = np.tanh(np.sin(2 * np.pi * phase(90 * np.exp(-t * 9) + 34)) * expdec(n, 1.1) * 1.8) * .95
    crash = hp(noise(n), 4000) * expdec(n, .35) * .1
    return boom + crash


# ------------------------------------------------------------------ score
def score(music, dur):
    """A minor, half-time. The drums come in where the episode says
    (music.drums) and the bar lines are stretched so the last bar (the sixth,
    or music.bars for a longer episode — the chords go round again) ends
    exactly on the logo hit (music.hit); a muted pulse builds from music.pulse."""
    n = secs(dur); L = np.zeros((n, 2))
    hit = music['hit']
    start = music['drums']
    pulse = music.get('pulse', start - 1.5)
    bars = music.get('bars', 6)
    beat = (hit - start) / (bars * 4); step = beat / 4
    chords = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62), (57, 60, 64), (55, 59, 62)]  # Am F C G Am G
    roots = [45, 41, 48, 43, 45, 43]

    def add(x, at, p=0.0, g=1.0):
        s = secs(at)
        if s >= n: return
        x = pan(x, p) if x.ndim == 1 else x
        m = min(len(x), n - s)
        L[s:s + m] += x[:m] * g

    # Ambient bed under everything: drone + rain hiss.
    t = tt(n)
    drone = (saw(np.full(n, note(33) * 1.003)) + saw(np.full(n, note(33) * .997)) + .5 * sine(np.full(n, note(45))))
    drone = lp(drone, 380) * .18 * np.minimum(1, t / 1.2)
    rain = hp(lp(noise(n), 9000), 2500) * .025
    L += pan(drone, 0) + np.stack([rain, hp(lp(noise(n), 9000), 2500) * .025], 1)

    # Pad: the chord of each bar (intro holds Am), detuned saws, slow swell.
    def pad_seg(notes, a, b, cutoff=1600, gain=.06):
        m = secs(b - a); tt_ = tt(m); x = np.zeros(m)
        for k in notes:
            for d in (.996, 1.0, 1.004): x += saw(np.full(m, note(k) * d))
        e = np.minimum(1, tt_ / .35) * np.minimum(1, (b - a - tt_) / .25 + .0)
        return lp(x, cutoff) * e * gain
    add(reverb(pad_seg((57, 64, 69, 72), .3, start + .05, 900, .045), 1.2, wet=.35), .3)
    for i in range(bars):
        a = start + i * 4 * beat; ch = chords[i % 6]
        add(reverb(pad_seg(tuple(k + 12 for k in ch), a, a + 4 * beat + .1, 1400 + 250 * (i % 6), .04), 1.0, wet=.3), a)

    # Intro pulse: muted 8th plucks on A, opening up towards the cut.
    k = 0; tb = start - 8 * step * 2
    while tb < start - 1e-6:
        if tb > pulse:
            m = secs(.18); p = (tb - pulse) / max(.1, start - pulse)
            x = lp(saw(np.full(m, note(45))) * expdec(m, .07), 400 + 2600 * p ** 1.5) * (.08 + .1 * p)
            add(x, tb, -.2 if k % 2 else .2)
        tb += step * 2; k += 1

    # Drums.
    def kick():
        m = secs(.45); tk = tt(m)
        return np.tanh(np.sin(2 * np.pi * phase(48 + 120 * np.exp(-tk * 28))) * expdec(m, .2) * 2.2) * .75 + hp(noise(m), 3000) * expdec(m, .002) * .3
    def snare():
        m = secs(.4); tk = tt(m); x = np.zeros(m)
        for o in (0, .011, .022):  # clap: three quick bursts
            s = secs(o); x[s:] += bp(noise(m - s), 900, 6000) * expdec(m - s, .012 if o < .02 else .13)
        return x * .45 + np.sin(2 * np.pi * 190 * tk) * expdec(m, .05) * .25
    def hat(open_=False):
        m = secs(.25 if open_ else .06)
        return hp(noise(m), 7500) * expdec(m, .09 if open_ else .014) * (.16 if open_ else .12)
    def eight08(root, length):
        m = secs(length); tk = tt(m)
        f = note(root - 12) * (1 + .5 * np.exp(-tk * 40))
        return np.tanh(np.sin(2 * np.pi * phase(f)) * 1.6) * np.minimum(1, (length - tk) / .05) * expdec(m, length * .9) * .42

    for bar in range(bars):
        b0 = start + bar * 4 * beat; cyc = bar % 6
        for s in range(16):
            ts = b0 + s * step
            if ts >= hit - beat * .98: break           # the stop before the logo
            if s in (0, 6, 10): add(kick(), ts, 0, 1.0)
            if s == 8: add(snare(), ts, .05, 1.0)
            if s % 2 == 0: add(hat(), ts, .35, .9 if s % 4 else 1.0)
            elif cyc in (3, 5) and s >= 12: add(hat(), ts, .35, .6)   # rolls
            if s == 14 and bar % 2 == 1: add(hat(True), ts, -.3)
        # 808 on the root, cut where the next kick lands.
        for s, ln in ((0, 6), (6, 4), (10, 6)):
            ts = b0 + s * step
            if ts >= hit - beat * .98: break
            add(eight08(roots[cyc], min(ln * step, hit - beat - ts)), ts, 0, 1.0)
        # Arp from the third bar: 16ths over the chord tones, ping-ponged.
        if bar >= 2:
            ch = chords[cyc]
            for s in range(16):
                ts = b0 + s * step
                if ts >= hit - beat * .98: break
                k = ch[[0, 1, 2, 1][s % 4]] + 24 + (12 if s % 8 >= 6 else 0)
                m = secs(step * 1.6)
                x = lp(sq(np.full(m, note(k)), .3) * expdec(m, .06), 2600 + 300 * cyc) * .045
                add(x, ts, -.45 if s % 2 else .45)

    # The logo: chord stab with a long tail, and the pad rings out.
    m = secs(dur - hit); stab = np.zeros(m)
    for k in (45, 57, 64, 69, 71, 76):
        stab += saw(np.full(m, note(k) * 1.002)) + saw(np.full(m, note(k) * .998))
    stab = lp(stab, 2200) * expdec(m, 1.4) * .05
    add(reverb(stab, 1.4, wet=.45), hit)
    bell = sum(np.sin(2 * np.pi * note(k) * tt(m)) * expdec(m, 1.2) for k in (81, 88, 93)) * .07
    add(reverb(bell, 1.3, wet=.5), hit + beat * .5)

    # Sidechain: everything ducks a little under each kick and the snare.
    duck = np.ones(n)
    for bar in range(bars):
        for s in (0, 6, 8, 10):
            ts = start + bar * 4 * beat + s * step
            if ts >= hit - beat: continue
            a = secs(ts); m = min(secs(.22), n - a)
            duck[a:a + m] = np.minimum(duck[a:a + m], 1 - .45 * np.exp(-tt(m) / .07))
    return L * duck[:, None]


def place_sfx(events, dur):
    n = secs(dur); out = np.zeros((n, 2))
    def add(x, at, p=0.0, g=1.0):
        s = secs(at)
        if s < 0: x = x[-s:]; s = 0
        if s >= n: return
        x = pan(x, p) if x.ndim == 1 else x
        m = min(len(x), n - s); out[s:s + m] += x[:m] * g
    badge = 0
    for e in events:
        k, t = e['k'], e['t']
        if k == 'open': add(s_open(), t, 0, .8)
        elif k == 'slam': add(s_impact(1.4, 160, 40), t, 0, .75); add(reverb(s_whoosh(.25, 3000, 600, .4), 1, wet=.3), t - .1, 0, .5)
        elif k == 'swipe': add(s_whoosh(.35, 1200, 7000, .35), t, .3)
        elif k == 'whoosh': add(s_whoosh(.5, 300, 5000, .55), t, -.2)
        elif k == 'whoosh-soft': add(s_whoosh(.4, 400, 3000, .3), t, .2)
        elif k == 'key': add(s_key(e.get('n', 0)), t, -.15 + .3 * ((e.get('n', 0) * 7) % 5) / 5)
        elif k == 'click': add(s_click(), t, .1, .9)
        elif k == 'riser': add(s_riser(e.get('d', .4) + .02, .45), t, 0)
        elif k == 'zoom-hit': add(s_impact(1.0, 140, 45, .9, .7), t, 0, .6)
        elif k == 'stream': add(s_stream(e['d']), t, 0, 1)
        elif k == 'badge': add(s_badge(badge), t, -.1 + .1 * badge, .8); badge += 1
        elif k == 'scan': add(s_scan(e.get('d', .5)), t, 0)
        elif k == 'success': add(reverb(s_chime(), 1.0, wet=.35), t, 0, .9)
        elif k == 'success-soft': add(reverb(s_chime((81, 88), .06, 1.2, .22), 1.0, wet=.35), t)
        elif k == 'folder': add(s_flap(), t)
        elif k == 'thud': add(s_thud(), t, 0, .7)
        elif k == 'decode': add(s_decode(), t, .3)
        elif k == 'coin': add(reverb(s_coin(), .9, wet=.3), t, -.2)
        elif k == 'slam-soft': add(s_impact(1.0, 140, 45, .8, .4), t, 0, .5)
        elif k == 'logo-hit': add(s_logo(), t, 0, .85)
        elif k == 'shutter': add(s_shutter(), t, .25)
        elif k == 'pop': add(s_pop(), t, -.3, .8)
        elif k == 'stamp': add(s_stamp(), t, .3, .8)
        elif k == 'zap': add(s_zap(), t, -.2, .9)
        elif k == 'slash': add(s_slash(), t, -.3, .8)
        elif k == 'rewind': add(s_rewind(), t, .2, .9)
        else: print('no sound for cue', k)
    return out


def mix():
    ev = json.load(open(os.path.join(DATA, 'events.json')))
    dur = ev['duration']; n = secs(dur)
    music = score(ev['music'], dur)
    fx = place_sfx(ev['events'], dur)
    vo_path = os.path.join(DATA, 'vo.mp3')
    vo = read_wav(vo_path)[:n] if os.path.exists(vo_path) else np.zeros((n, 2))
    vo = np.pad(vo, ((0, n - len(vo)), (0, 0)))
    if not os.path.exists(vo_path): print(f'no data/{EP}/vo.mp3 — mixing music and effects only')
    # Levels are set by measurement, not fixed gains, so any take sits right:
    # the voice compressed and brought to -17 dBFS RMS while it speaks, the
    # score to -21 dBFS and ducked ~8 dB under the voice, the effects to
    # -22 dBFS where they sound and ~4 dB under the voice — the voice ends up
    # ~7 dB over score and effects together.
    env = np.abs(vo.mean(1)); env = np.convolve(env, np.ones(secs(.12)) / secs(.12), 'same')
    env = env / (env.max() + 1e-9)
    speaking = env > .1
    duck = np.clip(env * 2.5, 0, 1)[:, None]
    if speaking.any():
        vo = gain_to(compress(hp(vo, 80), thr_db=-26, ratio=3), -17, speaking)
    music = gain_to(music, -21) * (1 - .6 * duck)
    fx = gain_to(fx, -22, np.abs(fx).mean(1) > 1e-3) * (1 - .35 * duck)
    bus = music + fx + vo
    # Fade the tail, then a soft limiter for the few peaks that stack up.
    fade = np.minimum(1, (dur - tt(n)) / .5)[:, None]
    bus = limit(bus * fade, ceiling=.89)
    raw = os.path.join(DATA, 'mix_raw.wav'); write_wav(raw, bus)
    # Two-pass EBU R128 to -14 LUFS (YouTube/X), true peak -1.5 dBTP.
    p = subprocess.run([FFMPEG, '-hide_banner', '-i', raw, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True)
    st = json.loads(p.stderr[p.stderr.rindex('{'):])
    ff('-i', raw, '-af', f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={st['input_i']}:measured_TP={st['input_tp']}:"
       f"measured_LRA={st['input_lra']}:measured_thresh={st['input_thresh']}:offset={st['target_offset']}:linear=true",
       '-ar', str(SR), '-c:a', 'pcm_s24le', os.path.join(DATA, 'mix.wav'))
    os.remove(raw)
    print(f"mix: data/{EP}/mix.wav  ({dur}s, input {st['input_i']} LUFS → -14)")


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'voice': voice()
    elif cmd == 'mix': mix()
    else: print(__doc__)

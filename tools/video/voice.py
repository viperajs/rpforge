#!/usr/bin/env python3
"""
Озвучава сцена: синтезира репликите от <сцена>.vo.json локално (Kokoro TTS,
без платена услуга) и записва

  bin/vo/<сцена>.wav      гласът, всяка реплика на мястото си във времето
  scenes/<сцена>.vo.js    window.VOICE — кога започва и свършва всяка ДУМА

Сцената чете window.VOICE за субтитрите, така че те са на кадъра, в който
думата се чува, а frames.js смесва wav-а под звуковите ефекти.

Времената на думите са истинските: моделът е закърпен (setup.sh --voice) да
връща продължителността на всяка фонема, която иначе изчислява и изхвърля.

<сцена>.vo.json:
  {"voice": "af_heart", "speed": 1.0,
   "lines": [{"at": 0.12, "text": "GTA 6 hype is everywhere."}, ...]}
  "say" в реплика заменя текста само за произношението (думите трябва да
  отговарят една към една).

Употреба:  python3 tools/video/voice.py tools/video/scenes/gta6-ready.vo.json
"""
import json
import os
import re
import sys
import wave

DIR = os.path.dirname(os.path.abspath(__file__))
TTS = os.path.join(DIR, 'bin', 'tts')
PY = os.path.join(TTS, 'venv', 'bin', 'python')

# kokoro_onnx живее във venv-а от setup.sh --voice; пускаме се отново в него.
try:
    import numpy as np
    from kokoro_onnx import Kokoro
except ImportError:
    if not os.path.exists(PY):
        sys.exit(f'няма TTS — пусни {DIR}/setup.sh --voice')
    # venv-ският python е symlink към системния — различава ги sys.prefix.
    if os.path.realpath(sys.prefix) == os.path.realpath(os.path.join(TTS, 'venv')):
        raise
    os.execv(PY, [PY, *sys.argv])

SR = 24000  # Kokoro говори на 24 kHz; frames.js го превзема на 44.1 kHz.
# Паузата след запетая/точка е във времето на знака, не на думата преди него.
PUNCT = set(',.!?;:…—"()')


def words_of(text):
    """Думите, както се показват в субтитрите (с пунктуацията си)."""
    return text.split()


def phoneme_words(k, text):
    return k.tokenizer.phonemize(text, 'en-us').split()


def line_timings(k, line, voice, speed):
    """Синтезира една реплика; връща звука и [дума, начало, край] за всяка дума."""
    shown = words_of(line['text'])
    said = words_of(line.get('say', line['text']))
    if len(said) != len(shown):
        sys.exit(f'"say" трябва да има толкова думи, колкото "text": {line}')
    # espeak може да прочете една дума като две („RPForge“ → „ар-пи фордж“),
    # затова броим фонемните думи на всяка дума поотделно…
    counts = [len(phoneme_words(k, re.sub(r'[^\w\-]', '', w) or w)) for w in said]
    audio, sr, spoken = k.create_timed(' '.join(said), voice, speed)
    assert sr == SR, sr
    # …и делим фонемите на изречението по интервалите между думите.
    groups, cur = [], []
    for t in spoken:
        if t.phoneme == ' ':
            if cur:
                groups.append(cur)
            cur = []
        elif t.phoneme.strip() and t.phoneme not in PUNCT:
            cur.append(t)
    if cur:
        groups.append(cur)
    if len(groups) != sum(counts):
        sys.exit(f'{line["text"]!r}: {len(groups)} фонемни думи, очаквах {sum(counts)} — '
                 'дай "say" с изписване, което espeak чете дума по дума')
    out, i = [], 0
    for w, n in zip(shown, counts):
        g = [t for grp in groups[i:i + n] for t in grp if t.end > t.start]
        i += n
        out.append([w, round(g[0].start, 3), round(g[-1].end, 3)])
    return audio, out


def main():
    if len(sys.argv) != 2:
        sys.exit('употреба: voice.py <сцена>.vo.json')
    spec_path = os.path.abspath(sys.argv[1])
    spec = json.load(open(spec_path, encoding='utf-8'))
    name = os.path.basename(spec_path).removesuffix('.vo.json')
    k = Kokoro(os.path.join(TTS, 'kokoro-timed.onnx'), os.path.join(TTS, 'voices.bin'))
    if not k.has_timings:
        sys.exit('моделът не връща продължителности — пусни отново setup.sh --voice')
    voice, speed = spec.get('voice', 'af_heart'), spec.get('speed', 1.0)

    lines, clips = [], []
    for line in spec['lines']:
        audio, words = line_timings(k, line, voice, speed)
        at = line['at']
        end = at + len(audio) / SR
        if lines and at < lines[-1]['end']:
            sys.exit(f'репликата {line["text"]!r} започва в {at}s, преди предишната да '
                     f'свърши ({lines[-1]["end"]:.2f}s) — премести "at"')
        lines.append({'at': at, 'end': round(end, 3), 'text': line['text'],
                      'words': [[w, round(at + a, 3), round(at + b, 3)] for w, a, b in words]})
        clips.append((at, audio))
        print(f'{at:6.2f}–{end:5.2f}s  {line["text"]}')

    total = max(int(round(at * SR)) + len(a) for at, a in clips)
    mix = np.zeros(total, dtype=np.float32)
    for at, a in clips:
        s = int(round(at * SR))
        mix[s:s + len(a)] += a
    peak = float(np.abs(mix).max()) or 1.0
    pcm = (mix / peak * 0.89 * 32767).astype('<i2')  # −1 dBFS; frames.js нормализира целия микс

    os.makedirs(os.path.join(DIR, 'bin', 'vo'), exist_ok=True)
    wav = os.path.join(DIR, 'bin', 'vo', name + '.wav')
    with wave.open(wav, 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(pcm.tobytes())

    js = os.path.join(os.path.dirname(spec_path), name + '.vo.js')
    data = {'src': f'../bin/vo/{name}.wav', 'voice': voice, 'speed': speed, 'lines': lines}
    with open(js, 'w', encoding='utf-8') as f:
        f.write(f'// Generated by tools/video/voice.py from {name}.vo.json — do not edit.\n')
        # Една дума на ред — диффът при нов глас показва кои времена са се сменили.
        body = json.dumps(data, ensure_ascii=False, indent=1)
        body = re.sub(r'\[\s*("(?:[^"\\]|\\.)*"),\s*([\d.]+),\s*([\d.]+)\s*\]', r'[\1, \2, \3]', body)
        f.write('window.VOICE = ' + body + ';\n')
    print(f'глас: {wav}\nвремена: {js}')


if __name__ == '__main__':
    main()

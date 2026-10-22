#!/usr/bin/env python3
"""
Синтезира гласа зад сцена с Kokoro (локален модел, Apache-2.0) и записва кога
започва всяка дума, за да вървят кадрите и надписите точно по гласа.

  bin/venv/bin/python voice.py scenes/voice/hook-ensure-short.json [--voice am_michael]

Спецификацията (JSON) дава гласа, скоростта, паузите и репликите. До нея излизат
<име>.wav и <име>.js с window.VOICE = { src, voice, duration, lines }, където
lines е [[дума, секунда], ...] за всяка реплика — форматът на LINES в сцените.
Моделът е в bin/tts: `setup.sh --voice`.

Всяка реплика се синтезира отделно, така че паузите между тях са точно тези от
спецификацията. Kokoro не дава времена на думите, затова репликата се дели по
броя фонеми на всяка дума и всяка граница се мести към най-тихото място до нея.
"""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

HERE = Path(__file__).resolve().parent
TTS = HERE / 'bin' / 'tts'
SCENES = HERE / 'scenes'
HOP = 0.01      # прозорец на обвивката, секунди
SNAP = 0.06     # колко далеч търсим тихото място около всяка граница
TRIM_DB = -40   # под това спрямо пика на репликата е тишина
PAD = (0.02, 0.05)  # тишина, която остава преди и след думите (меките съгласни в края)
# Гласът сам; със сигналите под него видеото излиза около −14 LUFS — нивото, до
# което YouTube сваля по-силните клипове (по-тихите не ги вдига).
TARGET_LUFS = -15
FFMPEG = HERE / 'bin' / 'ffmpeg'


def say(text, pronounce):
    """Какво се чете на глас: текстът с поправките от `pronounce` (напр. "ESX" → "E S X")."""
    for written, spoken in pronounce.items():
        text = text.replace(written, spoken)
    return text


def weights(k, words, pronounce):
    """Тежестта на всяка дума е броят фонеми в това, което се казва."""
    out = []
    for w in words:
        ph = re.sub(r"[ˈˌ.,…!?;:\s]", '', k.tokenizer.phonemize(say(w, pronounce), 'en-us'))
        out.append(max(1, len(ph)))
    return out


def envelope(x, sr):
    n = int(sr * HOP)
    return np.sqrt((x[: len(x) // n * n].reshape(-1, n) ** 2).mean(axis=1))


def trim(x, sr):
    """Реже тишината, която Kokoro оставя в началото и края на репликата."""
    env = envelope(x, sr)
    loud = np.nonzero(20 * np.log10(env / env.max() + 1e-12) > TRIM_DB)[0]
    a = max(0, round((loud[0] * HOP - PAD[0]) * sr))
    b = min(len(x), round(((loud[-1] + 1) * HOP + PAD[1]) * sr))
    return x[a:b]


def starts(x, sr, w):
    """Начало на всяка дума в репликата: дял по тежестите, преместен към най-тихата
    вдлъбнатина наблизо. Само истинска вдлъбнатина — иначе тихото начало на
    репликата дърпа границата към себе си."""
    env, total, out = envelope(x, sr), len(x) / sr, [0.0]
    for share in np.cumsum(w)[:-1] / sum(w):
        guess = share * total
        a, b = max(1, int((guess - SNAP) / HOP)), min(len(env) - 1, int((guess + SNAP) / HOP))
        dips = [i for i in range(a, b) if env[i] <= env[i - 1] and env[i] <= env[i + 1]]
        t = min(dips, key=lambda i: env[i]) * HOP if dips else guess
        out.append(max(out[-1] + 0.08, t))
    return out


def loudness(wav):
    """Интегрираната сила на звука по EBU R128 (LUFS), както я мери ffmpeg."""
    r = subprocess.run([str(FFMPEG) if FFMPEG.exists() else 'ffmpeg', '-hide_banner', '-nostats',
                        '-i', str(wav), '-af', 'ebur128', '-f', 'null', '-'],
                       capture_output=True, text=True, check=True)
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', r.stderr)[-1])


def main():
    ap = argparse.ArgumentParser(description='Глас за сцена: WAV + времената на думите.')
    ap.add_argument('spec', help='JSON със voice, speed, lead, gaps, lines, pronounce')
    ap.add_argument('--voice', help='друг глас от voices-v1.0.bin (напр. am_michael)')
    ap.add_argument('--out', help='изход без разширение (по подразбиране до спецификацията)')
    a = ap.parse_args()

    spec_path = Path(a.spec).resolve()
    spec = json.loads(spec_path.read_text(encoding='utf-8'))
    voice = a.voice or spec['voice']
    out = Path(a.out).resolve() if a.out else spec_path.with_suffix('')
    pronounce, gaps = spec.get('pronounce', {}), spec.get('gaps', [])
    k = Kokoro(str(TTS / 'kokoro-v1.0.onnx'), str(TTS / 'voices-v1.0.bin'))

    sr = 24000
    t = spec.get('lead', 0.1)
    parts, lines = [np.zeros(round(t * sr), np.float32)], []
    for i, text in enumerate(spec['lines']):
        x, sr = k.create(say(text, pronounce), voice=voice, speed=spec.get('speed', 1.0), lang='en-us')
        x = trim(x.astype(np.float32), sr)
        words = text.split()
        lines.append([[w, round(t + s, 3)] for w, s in zip(words, starts(x, sr, weights(k, words, pronounce)))])
        parts.append(x)
        t += len(x) / sr
        if i + 1 < len(spec['lines']):
            gap = gaps[i] if i < len(gaps) else 0.2
            parts.append(np.zeros(round(gap * sr), np.float32))
            t += gap

    audio = np.concatenate(parts)
    # Файлът остава с пик −3 dBFS; силата идва от gainDb, който frames.js
    # прилага преди лимитера — иначе върховете щяха да клипнат още в WAV-а.
    audio *= 10 ** (-3 / 20) / max(1e-6, float(np.abs(audio).max()))
    wav = out.with_suffix('.wav')
    sf.write(wav, audio, sr, subtype='PCM_16')
    data = {'src': os.path.relpath(wav, SCENES), 'voice': voice,
            'duration': round(len(audio) / sr, 3), 'gainDb': round(TARGET_LUFS - loudness(wav), 1),
            'lines': lines}
    out.with_suffix('.js').write_text(
        '// Генерирано от ../../voice.py — не го редактирай на ръка.\n'
        f'window.VOICE = {json.dumps(data, ensure_ascii=False)};\n', encoding='utf-8')

    print(f'глас: {wav.name}  {voice}  {data["duration"]}s  {data["gainDb"]:+} dB до {TARGET_LUFS} LUFS')
    for line in lines:
        print('  ' + '  '.join(f'{w}@{s:.2f}' for w, s in line))


if __name__ == '__main__':
    main()

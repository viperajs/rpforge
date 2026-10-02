#!/usr/bin/env python3
"""
Синтезира гласа зад кадър на сцена (window.VOICE) с Kokoro-82M — локално,
без API, без кредити, еднакво при всяко пускане.

Вход (JSON на stdin) — това, което frames.js чете от сцената:
  {
    "duration": 38.0,                    # дължината на сцената, сек
    "voice": "af_heart", "speed": 1.0,   # по избор
    "lines": [ {"t": 0.3, "text": "Надпис", "say": "Какво да прочете"}, ... ]
  }
`say` е по избор — за думи, които TTS чете грешно („ESX“ → „E S X“,
„rpforge.co“ → „R P Forge dot co“), докато надписът на екрана остава `text`.

Изход: един WAV (24 kHz моно) с всеки ред на своето `t`, и JSON отчет на
stdout — за всеки ред край, дължина и приблизителното време на всяка дума
(за надписите). Kokoro не дава времена на думите, така че ги оценяваме:
паузите в звука се засичат и се връзват с препинателните знаци, а думите
между две паузи се разпределят по дължина.

Ред, който се застъпва със следващия или излиза извън сцената, е грешка
(код 2): в обяснително видео гласът задава темпото — удължи сцената, не
забързвай речта.

Употреба:
  python3 voice.py <изход.wav> < spec.json
  python3 voice.py --list-voices
"""
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

DIR = Path(__file__).resolve().parent
MODEL = DIR / "bin" / "kokoro" / "kokoro-v1.0.onnx"
VOICES = DIR / "bin" / "kokoro" / "voices-v1.0.bin"
CACHE = DIR / "bin" / "voice-cache"
SR = 24000
# af_heart е единственият глас с оценка A в таблицата на Kokoro; мъжките
# (am_michael, am_fenrir, am_puck) са C+. Смяна: "voice" в window.VOICE.
DEFAULT_VOICE = "af_heart"
# Минимален отстъп между края на един ред и началото на следващия.
GAP = 0.15

_kokoro = None


def kokoro():
    global _kokoro
    if _kokoro is None:
        if not MODEL.exists():
            sys.exit(f"няма модел {MODEL} — пусни {DIR}/setup.sh")
        from kokoro_onnx import Kokoro
        _kokoro = Kokoro(str(MODEL), str(VOICES))
    return _kokoro


def synth_line(say: str, voice: str, speed: float) -> np.ndarray:
    """Един ред, с кеш по (текст, глас, скорост) — стил-кадрите при --still
    и повторните рендери не синтезират наново."""
    key = hashlib.sha1(json.dumps([say, voice, speed, MODEL.stat().st_size]).encode()).hexdigest()[:16]
    hit = CACHE / f"{key}.wav"
    if hit.exists():
        return sf.read(hit, dtype="float32")[0]
    lang = "en-gb" if voice.startswith("b") else "en-us"
    audio, sr = kokoro().create(say, voice=voice, speed=speed, lang=lang)
    assert sr == SR, sr
    audio = trim(np.asarray(audio, dtype="float32"))
    CACHE.mkdir(parents=True, exist_ok=True)
    sf.write(hit, audio, SR)
    return audio


def trim(a: np.ndarray, thr: float = 0.01) -> np.ndarray:
    """Реже тишината в началото и края, за да значи `t` „първата сричка“."""
    idx = np.flatnonzero(np.abs(a) > thr)
    if not len(idx):
        return a
    pad = int(0.02 * SR)
    return a[max(0, idx[0] - pad): idx[-1] + pad]


def pauses(a: np.ndarray, min_len: float = 0.09, thr_db: float = -38.0):
    """Средите на паузите вътре в реда, в секунди. Прозорец 10 ms."""
    win = int(0.01 * SR)
    n = len(a) // win
    if n < 3:
        return []
    rms = np.sqrt(np.mean(a[: n * win].reshape(n, win) ** 2, axis=1) + 1e-12)
    quiet = 20 * np.log10(rms) < thr_db
    out, i = [], 0
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            if i > 0 and j < n and (j - i) * 0.01 >= min_len:
                out.append(((i + j) / 2 * 0.01, (j - i) * 0.01))
            i = j
        else:
            i += 1
    return out


def caption_words(text: str):
    """Думите на надписа; самостоятелно тире се лепи към предната дума."""
    out = []
    for w in text.split():
        if w in ("—", "–", "-") and out:
            out[-1] += " " + w
        else:
            out.append(w)
    return out


def phrase_breaks(words):
    """Индексите на думите, след които има пауза (запетая, точка, тире…)."""
    return [i for i, w in enumerate(words[:-1]) if re.search(r"[,.;:!?—–…]$", w)]


def word_times(text: str, say: str, dur: float, gaps):
    """Приблизителни [начало, край] за всяка дума на надписа.

    Надписът се цепи на фрази по препинателните знаци. Всяка граница се връзва
    с паузата в звука, която е най-дълга и най-близо до мястото, където
    границата би паднала при равномерен говор (паузите вървят по ред). Ако
    `say` има друг брой граници от `text`, паузите не съответстват на
    надписа и времето се дели само по дължина. Вътре във фразата думите
    получават време пропорционално на буквите си.
    """
    words = caption_words(text)
    if not words:
        return []
    breaks = phrase_breaks(words)
    weight = lambda w: len(re.sub(r"\W", "", w)) + 1.5
    total = sum(weight(w) for w in words)
    anchors = None
    if breaks and len(phrase_breaks(caption_words(say))) == len(breaks):
        anchors, after = [], 0.0
        for b in breaks:
            expect = dur * sum(weight(w) for w in words[: b + 1]) / total
            cands = [g for g in gaps if g[0] > after + 0.05]
            if not cands:
                anchors = None
                break
            # 0.1s по-дълга пауза струва колкото 0.4s отклонение от очакваното.
            g = max(cands, key=lambda g: g[1] - 0.25 * abs(g[0] - expect))
            anchors.append(g[0])
            after = g[0]
    spans = []  # (първа дума, последна дума, начало, край)
    if anchors:
        cuts = [0.0] + anchors + [dur]
        lo = 0
        for k, b in enumerate(breaks + [len(words) - 1]):
            spans.append((lo, b, cuts[k], cuts[k + 1]))
            lo = b + 1
    else:
        spans.append((0, len(words) - 1, 0.0, dur))
    out = []
    for lo, hi, a, b in spans:
        ws = words[lo: hi + 1]
        tot = sum(weight(w) for w in ws)
        x = a
        for w in ws:
            d = (b - a) * weight(w) / tot
            out.append([w, round(x, 3), round(x + d, 3)])
            x += d
    return out


def main():
    if "--list-voices" in sys.argv:
        print("\n".join(sorted(kokoro().get_voices())))
        return
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    spec = json.load(sys.stdin)
    voice = spec.get("voice") or DEFAULT_VOICE
    speed = float(spec.get("speed") or 1.0)
    duration = float(spec["duration"])
    lines = sorted(spec["lines"], key=lambda l: l["t"])

    track = np.zeros(int(duration * SR) + 1, dtype="float32")
    report, problems = [], []
    for i, ln in enumerate(lines):
        say = ln.get("say") or ln["text"]
        a = synth_line(say, voice, speed)
        dur = len(a) / SR
        t0 = float(ln["t"])
        end = t0 + dur
        nxt = lines[i + 1]["t"] if i + 1 < len(lines) else duration
        limit = nxt - GAP if i + 1 < len(lines) else duration
        if end > limit + 1e-6:
            problems.append(f"ред {i} („{ln['text'][:40]}…“) свършва на {end:.2f}s, "
                            f"а трябва до {limit:.2f}s — с {end - limit:.2f}s повече")
        s0 = int(round(t0 * SR))
        seg = a[: max(0, len(track) - s0)]
        track[s0: s0 + len(seg)] += seg
        report.append({"t": t0, "end": round(end, 3), "dur": round(dur, 3), "text": ln["text"],
                       "caption": ln.get("caption", True),
                       "words": [[w, round(t0 + a_, 3), round(t0 + b_, 3)]
                                 for w, a_, b_ in word_times(ln["text"], say, dur, pauses(a))]})
    sf.write(sys.argv[1], np.clip(track, -1, 1), SR, subtype="PCM_16")
    json.dump({"voice": voice, "speed": speed, "lines": report, "problems": problems}, sys.stdout)
    for p in problems:
        print("глас:", p, file=sys.stderr)
    sys.exit(2 if problems else 0)


if __name__ == "__main__":
    main()

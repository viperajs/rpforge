"""Voiceover + timeline for the partner video.

Reads script.json, speaks every line into assets/voice/line-N.wav (one file per
line, cached by text + voice settings), measures each file, and writes
src/timeline.json: when every scene starts, how long it lasts, and when each
spoken word starts and ends. The video reads only that file, so picture and
voice always come from the same measurement.

Each scene lasts pauseBefore + the spoken line + pauseAfter (+ ctaHold on the
last one), rounded to whole frames.

Word timing: the line is split into clauses at its punctuation; each clause
boundary is snapped to the nearest real pause in the audio, and words inside a
clause share its time by length. Good enough for captions and card cues, with
no aligner model needed.

Usage: .venv/bin/python scripts/voice.py [--force] [--engine kokoro|piper]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
VOICE_DIR = ASSETS / "voice"
AUDIO_DIR = ASSETS / "audio"
TIMELINE = ROOT / "src" / "timeline.json"
GAMEPLAY_EXT = {".mp4", ".webm", ".mov", ".mkv"}

SILENCE_DB = -38.0      # below peak, counts as silence
FRAME_S = 0.01          # analysis hop
EDGE_PAD_S = 0.04       # silence kept around the trimmed speech
MIN_GAP_S = 0.05        # shortest pause that can mark a clause boundary


SAY_RE = re.compile(r"\[([^|\]]*)\|([^\]]*)\]")  # [shown on screen|spoken]
TOKEN_RE = re.compile(r"\*?\[[^\]]*\]\*?[.,?!;:]*|\S+")


def spoken(text: str) -> str:
    return SAY_RE.sub(r"\2", text).replace("*", "")


def words_of(text: str) -> list[dict]:
    """Split on spaces; *starred* runs are accent words (stars may span words).
    [€0.30|thirty cents] is one word on screen that takes as long as the words
    the voice says for it."""
    out, accent = [], False
    for raw in TOKEN_RE.findall(text):
        starts, ends = raw.startswith("*"), raw.rstrip(".,?!;:").endswith("*")
        if starts:
            accent = True
        say = SAY_RE.search(raw)
        word = SAY_RE.sub(r"\1", raw).replace("*", "")
        entry = {"text": word, "accent": accent}
        if say:
            entry["say"] = say.group(2)
        out.append(entry)
        if ends:
            accent = False
    return out


# ── speech engines ────────────────────────────────────────────────────────────

_kokoro = None


def synth_kokoro(text: str, cfg: dict) -> tuple[np.ndarray, int]:
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        models = ROOT / ".models"
        _kokoro = Kokoro(str(models / "kokoro-v1.0.onnx"), str(models / "voices-v1.0.bin"))
    k = _kokoro
    samples, sr = k.create(text, voice=cfg["kokoroVoice"], speed=cfg["speed"],
                           lang=cfg.get("kokoroLang", "en-us"))
    return np.asarray(samples, dtype=np.float32), sr


def synth_piper(text: str, cfg: dict) -> tuple[np.ndarray, int]:
    from piper import PiperVoice, SynthesisConfig
    voice = PiperVoice.load(str(ROOT / cfg["piperModel"]))
    syn = SynthesisConfig(length_scale=1.0 / cfg["speed"])
    chunks = [c.audio_float_array for c in voice.synthesize(text, syn_config=syn)]
    return np.concatenate(chunks).astype(np.float32), voice.config.sample_rate


ENGINES = {"kokoro": synth_kokoro, "piper": synth_piper}


# ── audio helpers ─────────────────────────────────────────────────────────────

def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path)) as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        data = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
    return (data.reshape(-1, ch).mean(axis=1) if ch > 1 else data), sr


def write_wav(path: Path, samples: np.ndarray, sr: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = np.clip(samples, -1, 1)
    channels = 1 if data.ndim == 1 else data.shape[1]
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((data * 32767).astype(np.int16).tobytes())


def frame_db(samples: np.ndarray, sr: int) -> np.ndarray:
    hop = int(sr * FRAME_S)
    n = len(samples) // hop
    rms = np.sqrt((samples[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    return 20 * np.log10(rms / (np.abs(samples).max() + 1e-9))


def trim_and_level(samples: np.ndarray, sr: int) -> np.ndarray:
    voiced = np.where(frame_db(samples, sr) > SILENCE_DB)[0]
    hop = int(sr * FRAME_S)
    a = max(0, voiced[0] * hop - int(EDGE_PAD_S * sr))
    b = min(len(samples), (voiced[-1] + 1) * hop + int(EDGE_PAD_S * sr))
    out = samples[a:b].copy()
    # Same speech loudness on every line: RMS of the voiced part to -20 dBFS,
    # peak never above -1 dBFS. render.sh normalises the whole mix afterwards.
    loud = out[np.abs(out) > 0.02]
    rms = float(np.sqrt((loud ** 2).mean())) if len(loud) else 0.1
    gain = min(10 ** (-20 / 20) / rms, 10 ** (-1 / 20) / (np.abs(out).max() + 1e-9))
    fade = int(0.01 * sr)
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out * gain


def pauses(samples: np.ndarray, sr: int) -> list[tuple[float, float]]:
    """Internal silent runs, (start_s, end_s), at least MIN_GAP_S long."""
    quiet = frame_db(samples, sr) < SILENCE_DB
    runs, start = [], None
    for i, q in enumerate(quiet):
        if q and start is None:
            start = i
        elif not q and start is not None:
            if start > 0 and (i - start) * FRAME_S >= MIN_GAP_S:
                runs.append((start * FRAME_S, i * FRAME_S))
            start = None
    return runs


def word_times(words: list[dict], samples: np.ndarray, sr: int) -> None:
    """Fill start/end (seconds) on every word, in place."""
    dur = len(samples) / sr
    t0, t1 = EDGE_PAD_S, dur - EDGE_PAD_S
    weight = [len(w.get("say", w["text"])) + 2 for w in words]
    total = sum(weight)
    clause_ends = [i for i, w in enumerate(words[:-1]) if re.search(r"[,.;:?!]$", w["text"])]
    gaps = pauses(samples, sr)

    bounds = []  # (word index after which the clause ends, gap start, gap end)
    for i in clause_ends:
        expected = t0 + (t1 - t0) * sum(weight[: i + 1]) / total
        near = [g for g in gaps if abs((g[0] + g[1]) / 2 - expected) < 0.2 * (t1 - t0)]
        if near:
            g = min(near, key=lambda g: abs((g[0] + g[1]) / 2 - expected))
            gaps.remove(g)
            bounds.append((i, g[0], g[1]))
        else:
            bounds.append((i, expected, expected))
    bounds.sort()

    segments, first, start = [], 0, t0
    for i, gs, ge in bounds:
        segments.append((first, i, start, gs))
        first, start = i + 1, ge
    segments.append((first, len(words) - 1, start, t1))
    clause = 0
    for a, b, s, e in segments:
        span = sum(weight[a : b + 1])
        t = s
        for j in range(a, b + 1):
            d = (e - s) * weight[j] / span
            words[j].update(start=round(t, 3), end=round(t + d, 3), clause=clause)
            t += d
        clause += 1


# ── music bed (generated here, no third-party audio) ─────────────────────────

def music_bed(scenes: list[dict], fps: int, volume: float, sr: int = 48000) -> np.ndarray:
    """A soft pad whose chord changes with each scene, a sub, a quiet pluck
    pulse, a low hit on frame 0 and a soft whoosh into each scene. Ducked under
    the voice. Deterministic: the same timeline gives the same file."""
    total = scenes[-1]["startFrame"] + scenes[-1]["durationFrames"]
    n = int(total / fps * sr)
    t = np.arange(n) / sr
    left, right = np.zeros(n), np.zeros(n)
    rng = np.random.default_rng(7)

    def midi(m):
        return 440.0 * 2 ** ((m - 69) / 12)

    # i - VI - III - VII - i  in A minor, one chord a scene
    chords = [[57, 60, 64], [53, 57, 60], [48, 55, 60, 64], [55, 59, 62], [57, 60, 64, 69]]
    bpm = 100
    beat = 60 / bpm
    for idx, sc in enumerate(scenes):
        a = int(sc["startFrame"] / fps * sr)
        end = n if idx == len(scenes) - 1 else int((sc["startFrame"] + sc["durationFrames"]) / fps * sr)
        b = min(n, end + int(0.4 * sr))  # ring into the next scene
        seg = t[a:b] - t[a]
        L = end - a
        env = np.clip(seg / 0.25, 0, 1) * np.clip((L / sr + 0.4 - seg) / 0.4, 0, 1)
        chord = chords[idx % len(chords)]
        for k, note in enumerate(chord):
            f = midi(note)
            for det, pan in ((-0.07, 0.3), (0.07, 0.7)):
                ff = f * 2 ** (det / 12)
                ph = rng.uniform(0, 2 * np.pi)
                # a few soft harmonics, like a filtered saw
                tone = sum(np.sin(2 * np.pi * ff * h * seg + ph * h) / (h ** 1.6) for h in (1, 2, 3, 4))
                left[a:b] += 0.05 * env * tone * (1 - pan)
                right[a:b] += 0.05 * env * tone * pan
        root = midi(chord[0] - 24)
        sub = np.sin(2 * np.pi * root * seg) * env * 0.16
        left[a:b] += sub
        right[a:b] += sub
        # pluck pulse on eighth notes from scene 2 on, arpeggiating the chord
        if idx > 0:
            step = beat / 2
            for j in range(int((L / sr) / step)):
                s0 = int(j * step * sr)
                ln = min(int(0.35 * sr), n - a - s0)
                if ln <= 0:
                    break
                x = np.arange(ln) / sr
                f = midi(chord[j % len(chord)] + 12)
                pl = np.sin(2 * np.pi * f * x) * np.exp(-x * 14) * 0.045
                pan = 0.35 if j % 2 else 0.65
                left[a + s0 : a + s0 + ln] += pl * (1 - pan)
                right[a + s0 : a + s0 + ln] += pl * pan
        # whoosh into every scene after the first: filtered noise swell
        if idx > 0:
            ln = int(0.45 * sr)
            s0 = max(0, a - int(0.3 * sr))
            noise = rng.standard_normal(ln)
            noise = np.convolve(noise, np.ones(24) / 24, mode="same")
            x = np.arange(ln) / ln
            sw = noise * np.sin(np.pi * x) ** 2 * 0.09
            left[s0 : s0 + ln] += sw[: n - s0]
            right[s0 : s0 + ln] += sw[: n - s0]
    # low hit on the first frame: a sine falling 120 → 40 Hz
    ln = int(1.2 * sr)
    x = np.arange(ln) / sr
    ph = 2 * np.pi * (40 * x + 80 * (1 - np.exp(-x * 20)) / 20)
    hit = np.sin(ph) * np.exp(-x * 3.2) * 0.5
    left[:ln] += hit
    right[:ln] += hit

    # duck under the voice (-8 dB while a line is spoken, 80 ms ramps)
    duck = np.ones(n)
    for sc in scenes:
        v = sc["voice"]
        a = int((sc["startFrame"] + v["startFrame"]) / fps * sr)
        b = a + int(v["seconds"] * sr)
        duck[a:b] = 10 ** (-8 / 20)
    ramp = int(0.08 * sr)
    duck = np.convolve(duck, np.ones(ramp) / ramp, mode="same")
    out = np.stack([left * duck, right * duck], axis=1)
    fade = int(1.0 * sr)
    out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    out /= np.abs(out).max() + 1e-9
    # volume 1.0 sits ~14 dB under the voice (about -37 LUFS against -23)
    return out * 0.085 * volume


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-speak every line")
    ap.add_argument("--engine", choices=sorted(ENGINES), help="override script.json")
    args = ap.parse_args()

    script = json.loads((ROOT / "script.json").read_text())
    vcfg = dict(script["voice"])
    if args.engine:
        vcfg["engine"] = args.engine
    timing = script["timing"]
    fps = int(timing["fps"])
    synth = ENGINES[vcfg["engine"]]
    voice_key = {"engine": vcfg["engine"], "speed": vcfg["speed"],
                 "voice": vcfg["kokoroVoice"] if vcfg["engine"] == "kokoro" else vcfg["piperModel"],
                 "lang": vcfg.get("kokoroLang")}

    cache_file = VOICE_DIR / "cache.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    scenes, frame = [], 0
    lines = script["lines"]
    for i, line in enumerate(lines, start=1):
        text = spoken(line["text"])
        key = hashlib.sha256(json.dumps([text, voice_key], sort_keys=True).encode()).hexdigest()[:16]
        path = VOICE_DIR / f"line-{i}.wav"
        if args.force or cache.get(path.name) != key or not path.exists():
            print(f"  speaking line {i}: {text}")
            samples, sr = synth(text, vcfg)
            write_wav(path, trim_and_level(samples, sr), sr)
            cache[path.name] = key
        samples, sr = read_wav(path)
        seconds = len(samples) / sr
        words = words_of(line["text"])
        word_times(words, samples, sr)

        before = line.get("pauseBefore", timing["pauseBefore"])
        after = line.get("pauseAfter", timing["pauseAfter"])
        if i == len(lines):
            after = max(after, 0.3) + timing["ctaHold"]
        start_f = round(before * fps)
        dur_f = math.ceil((before + seconds + after) * fps)
        extra = {k: v for k, v in line.items() if k not in ("text", "pauseBefore", "pauseAfter")}
        for w in words:
            w["startFrame"] = start_f + round(w["start"] * fps)
            w["endFrame"] = start_f + round(w["end"] * fps)
        if "cards" in extra:
            for card in extra["cards"]:
                cue = card.get("cue", "").lower()
                hit = next((w for w in words if w["text"].lower().strip(".,?!;:") == cue), None)
                card["startFrame"] = hit["startFrame"] if hit else None
        scenes.append({
            **extra,
            "index": i,
            "text": line["text"],
            "words": words,
            "startFrame": frame,
            "durationFrames": dur_f,
            "voice": {"file": f"voice/{path.name}", "startFrame": start_f,
                      "seconds": round(seconds, 3)},
        })
        frame += dur_f
        print(f"  line {i}: {seconds:5.2f}s spoken, scene {dur_f / fps:5.2f}s")

    # spread cards with no cue word evenly across their line
    for sc in scenes:
        for k, card in enumerate(sc.get("cards", [])):
            if card["startFrame"] is None:
                v = sc["voice"]
                card["startFrame"] = v["startFrame"] + round(k / len(sc["cards"]) * v["seconds"] * fps)

    cache_file.write_text(json.dumps(cache, indent=2) + "\n")
    for stale in VOICE_DIR.glob("line-*.wav"):
        if int(stale.stem.split("-")[1]) > len(lines):
            stale.unlink()

    # music: your own track (a path inside assets/, ducked by the video) or the
    # bed generated here (already ducked); volume 1.0 = the level it was tuned to
    mcfg = script.get("music", {})
    music, music_volume, music_duck = None, 1.0, False
    if mcfg.get("enabled") and mcfg.get("file"):
        if not (ASSETS / mcfg["file"]).exists():
            sys.exit(f"music.file not found: assets/{mcfg['file']}")
        music, music_volume, music_duck = mcfg["file"], 0.18 * float(mcfg.get("volume", 1.0)), True
    elif mcfg.get("enabled"):
        bed = music_bed(scenes, fps, float(mcfg.get("volume", 1.0)))
        write_wav(AUDIO_DIR / "music.wav", bed, 48000)
        music = "audio/music.wav"

    gameplay = sorted(p for p in (ASSETS / "gameplay").glob("*") if p.suffix.lower() in GAMEPLAY_EXT)
    timeline = {
        "fps": fps,
        "durationFrames": frame,
        "scenes": scenes,
        "music": music,
        "musicVolume": music_volume,
        "musicDuck": music_duck,
        "gameplay": f"gameplay/{gameplay[0].name}" if gameplay else None,
    }
    TIMELINE.write_text(json.dumps(timeline, indent=2) + "\n")
    print(f"  total {frame / fps:.2f}s ({frame} frames) -> {TIMELINE.relative_to(ROOT)}")
    if gameplay:
        print(f"  gameplay behind scene 1: {gameplay[0].name}")


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""A local placeholder voice-over, for cutting the video while ElevenLabs is
out of reach (no paid plan, or no credits left this month).

    python scripts/vo_placeholder.py --model DIR/kokoro-v1.0.onnx --voices DIR/voices-v1.0.bin

It speaks src/data/vo-script.json with Kokoro-82M (Apache-2.0, run locally
through kokoro-onnx; the two model files come from
github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) and writes
the same three things scripts/vo.py does, in the same format:

  public/audio/vo.mp3, src/data/vo-alignment.json, vo/cache/placeholder-<key>.*

so the video is timed by it exactly as it will be by the real take. The
release model reports no timings, so the text is spoken a phrase at a time
(the phrase edges are exact), and the words inside a phrase are placed by
their phoneme counts and then moved to the quietest point near each edge.
Good enough for captions and a robot's mouth; the real take's alignment comes
from ElevenLabs' with-timestamps endpoint.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent.parent
VOICE = "am_michael"
SPEED = 1.2
SR = 24000
# Pauses added after a phrase, by the punctuation that ends it (seconds).
PAUSE = {".": 0.3, "?": 0.32, "!": 0.3, ":": 0.17, ",": 0.1, ";": 0.15}
# Words the model would misread, spoken as written here; the captions and the
# alignment keep the script's own spelling.
SAY = {
    "ESX": "E S X",
    "rpforge.co": "R P Forge dot co",
    "QBCore": "Q B Core",
    "Qbox": "Q box",
}
WORD_RE = re.compile(r"\S+")


def tts_text(script: dict) -> str:
    return " ".join(ch["text"].strip() for ch in script["chapters"])


def phrases(text: str) -> list[tuple[int, int]]:
    """(start, end) of each phrase: runs of words ending at , . ? ! : ;"""
    out, start = [], None
    for m in WORD_RE.finditer(text):
        if start is None:
            start = m.start()
        if m.group()[-1] in PAUSE:
            out.append((start, m.end()))
            start = None
    if start is not None:
        out.append((start, len(text)))
    return out


def spoken(word: str) -> str:
    core = word.strip(".,?!:;")
    lead = word[: len(word) - len(word.lstrip(".,?!:;"))]
    tail = word[len(lead) + len(core):]
    return lead + SAY.get(core, core) + tail


def quietest(env: np.ndarray, center: int, radius: int) -> int:
    lo, hi = max(1, center - radius), min(len(env) - 1, center + radius)
    if hi <= lo:
        return center
    return lo + int(np.argmin(env[lo:hi]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--voices", required=True)
    args = ap.parse_args()

    from kokoro_onnx import Kokoro  # local import: only this script needs it

    script = json.loads((HERE / "src" / "data" / "vo-script.json").read_text(encoding="utf-8"))
    text = tts_text(script)
    kokoro = Kokoro(args.model, args.voices)

    def n_phonemes(s: str) -> int:
        ph = kokoro.tokenizer.phonemize(s, "en-us")
        return max(1, len([c for c in ph if not c.isspace() and c not in ".,?!:;ˈˌ"]))

    audio_parts: list[np.ndarray] = []
    chars = list(text)
    starts = [0.0] * len(text)
    ends = [0.0] * len(text)
    t = 0.0
    for p_start, p_end in phrases(text):
        words = [(m.start() + p_start, m.end() + p_start, m.group())
                 for m in WORD_RE.finditer(text[p_start:p_end])]
        said = " ".join(spoken(w) for _, _, w in words)
        audio, sr = kokoro.create(said, voice=VOICE, speed=SPEED, lang="en-us", trim=True)
        assert sr == SR
        dur = len(audio) / SR

        # Place each word by its share of the phrase's phonemes, then move
        # every inner edge to the quietest 10 ms near it.
        weights = np.array([n_phonemes(spoken(w).strip(".,?!:;")) + 0.6 for _, _, w in words], float)
        edges = np.concatenate([[0.0], np.cumsum(weights) / weights.sum() * dur])
        frame = int(0.01 * SR)
        env = np.sqrt(np.convolve(audio.astype(np.float64) ** 2, np.ones(frame) / frame, mode="same"))
        for i in range(1, len(edges) - 1):
            snapped = quietest(env, int(edges[i] * SR), int(0.07 * SR)) / SR
            edges[i] = min(max(snapped, edges[i - 1] + 0.05), edges[i + 1] - 0.05)

        for (ws, we, w), a, b in zip(words, edges[:-1], edges[1:]):
            letters = [i for i in range(ws, we) if text[i] not in ".,?!:;"] or list(range(ws, we))
            step = (b - a) / len(letters)
            for k, i in enumerate(letters):
                starts[i], ends[i] = t + a + k * step, t + a + (k + 1) * step
            for i in range(ws, we):
                if i not in letters:  # punctuation sits at the word's end
                    starts[i] = ends[i] = t + b
        pause = PAUSE.get(text[p_end - 1], 0.0) if p_end < len(text) else 0.0
        # The spaces after a phrase run through its pause.
        j = p_end
        while j < len(text) and text[j] == " ":
            starts[j], ends[j] = t + dur, t + dur + pause
            j += 1
        audio_parts.append(audio)
        audio_parts.append(np.zeros(int(pause * SR), dtype=audio.dtype))
        t += dur + pause

    # Spaces inside a phrase: from the end of one word to the start of the next.
    for i, ch in enumerate(text):
        if ch == " " and starts[i] == 0.0 and i > 0:
            starts[i] = ends[i - 1]
            ends[i] = starts[i + 1] if i + 1 < len(text) else ends[i - 1]

    wav = np.concatenate(audio_parts)
    key = hashlib.sha256(json.dumps({"voice": VOICE, "speed": SPEED, "say": SAY, "pause": PAUSE,
                                     "text": text}, sort_keys=True).encode()).hexdigest()[:16]
    cache = HERE / "vo" / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    mp3 = cache / f"placeholder-{key}.mp3"
    tmp_wav = cache / f"placeholder-{key}.wav"
    import soundfile as sf
    sf.write(tmp_wav, wav, SR)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(tmp_wav),
                    "-ar", "44100", "-ac", "1", "-b:a", "128k", str(mp3)], check=True)
    tmp_wav.unlink()

    alignment = {
        "characters": chars,
        "character_start_times_seconds": [round(x, 3) for x in starts],
        "character_end_times_seconds": [round(x, 3) for x in ends],
    }
    meta = {"voice": "placeholder", "voice_id": f"kokoro:{VOICE}",
            "voice_name": f"Kokoro-82M {VOICE} (local placeholder, Apache-2.0)",
            "model_id": "kokoro-v1.0", "text": text, "cache": f"vo/cache/{mp3.name}",
            "alignment": alignment}
    (cache / f"placeholder-{key}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n",
                                                  encoding="utf-8")
    (HERE / "public" / "audio").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(mp3, HERE / "public" / "audio" / "vo.mp3")
    (HERE / "src" / "data" / "vo-alignment.json").write_text(json.dumps(meta, ensure_ascii=False) + "\n",
                                                             encoding="utf-8")
    print(f"placeholder take: {t:.2f} s -> {mp3.relative_to(HERE)}")


if __name__ == "__main__":
    sys.exit(main())

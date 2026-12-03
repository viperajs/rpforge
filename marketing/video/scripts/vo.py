#!/usr/bin/env python3
"""Generate the voice-over with ElevenLabs' with-timestamps endpoint.

    python scripts/vo.py              # the voice vo/voice.json says to use
    python scripts/vo.py --voice final
    python scripts/vo.py --proxy-auth # a session whose proxy adds the key

What it writes:
  vo/cache/<key>.mp3            the audio, cached by voice, model, format and text
  vo/cache/<key>.json           the endpoint's alignment (characters and times)
  public/audio/vo.mp3           the take the video uses
  src/data/vo-alignment.json    its alignment, with the text and the voice

A text that is already in the cache is never sent again: changing a chapter in
src/data/vo-script.json, or the voice in vo/voice.json, is what makes a new call.

The key is read from ELEVENLABS_API_KEY in the environment or in .env.local
(this folder or the repository root). It is never printed, logged or written.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parent.parent
API = "https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps?output_format={fmt}"


def read_key(proxy_auth: bool) -> str:
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        for env in (HERE / ".env.local", ROOT / ".env.local"):
            if env.is_file():
                for line in env.read_text(encoding="utf-8").splitlines():
                    name, sep, value = line.partition("=")
                    if sep and name.strip() == "ELEVENLABS_API_KEY":
                        key = value.strip().strip('"').strip("'")
                        break
            if key:
                break
    if key:
        return key
    if proxy_auth:
        # The session's proxy puts the real key on requests to api.elevenlabs.io.
        return "added-by-proxy"
    sys.exit("ELEVENLABS_API_KEY is missing: put it in .env.local (git ignores that file).")


def tts_text(script: dict) -> str:
    return " ".join(ch["text"].strip() for ch in script["chapters"])


def cache_key(voice_id: str, model_id: str, fmt: str, text: str) -> str:
    blob = json.dumps({"voice": voice_id, "model": model_id, "format": fmt, "text": text}, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def call_api(key: str, voice_id: str, model_id: str, fmt: str, text: str) -> dict:
    body = json.dumps({"text": text, "model_id": model_id}).encode("utf-8")
    req = urllib.request.Request(
        API.format(voice=voice_id, fmt=fmt), data=body, method="POST",
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # The answer's own message only: the request (and its key) is never shown.
        try:
            detail = json.loads(e.read().decode("utf-8")).get("detail")
        except Exception:
            detail = None
        msg = detail.get("message") if isinstance(detail, dict) else detail
        sys.exit(f"ElevenLabs answered {e.code}: {msg or e.reason}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--voice", choices=("draft", "final"), help="overrides vo/voice.json 'use'")
    ap.add_argument("--proxy-auth", action="store_true", help="no key here: a proxy adds it")
    args = ap.parse_args()

    config = json.loads((HERE / "vo" / "voice.json").read_text(encoding="utf-8"))
    which = args.voice or config["use"]
    voice = config["voices"][which]
    fmt = config["output_format"]
    script = json.loads((HERE / "src" / "data" / "vo-script.json").read_text(encoding="utf-8"))
    text = tts_text(script)

    key_id = cache_key(voice["voice_id"], voice["model_id"], fmt, text)
    cache = HERE / "vo" / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    mp3, meta = cache / f"{key_id}.mp3", cache / f"{key_id}.json"

    if mp3.is_file() and meta.is_file():
        print(f"cached: {mp3.relative_to(HERE)}")
    else:
        print(f"generating {len(text)} characters with {voice['name']} ({voice['model_id']})")
        answer = call_api(read_key(args.proxy_auth), voice["voice_id"], voice["model_id"], fmt, text)
        mp3.write_bytes(base64.b64decode(answer["audio_base64"]))
        meta.write_text(json.dumps({
            "voice": which, "voice_id": voice["voice_id"], "voice_name": voice["name"],
            "model_id": voice["model_id"], "output_format": fmt, "text": text,
            "alignment": answer.get("alignment"),
            "normalized_alignment": answer.get("normalized_alignment"),
        }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"saved: {mp3.relative_to(HERE)}")

    data = json.loads(meta.read_text(encoding="utf-8"))
    chars = "".join(data["alignment"]["characters"])
    if chars != text:
        sys.exit("the alignment's characters are not the script's text; refusing to use it")

    (HERE / "public" / "audio").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(mp3, HERE / "public" / "audio" / "vo.mp3")
    out = {k: data[k] for k in ("voice", "voice_id", "voice_name", "model_id", "text")}
    out["cache"] = f"vo/cache/{key_id}.mp3"
    out["alignment"] = data["alignment"]
    (HERE / "src" / "data" / "vo-alignment.json").write_text(
        json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    end = data["alignment"]["character_end_times_seconds"][-1]
    print(f"in use: {which} take, {end:.2f} s of speech -> src/data/vo-alignment.json, public/audio/vo.mp3")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Records the narrator's take with ElevenLabs — the one step that needs the
internet. Standard library only, so it runs on any machine with Python 3:

    ELEVENLABS_API_KEY=sk_... python3 take.py [--voice <id>] [--speed 1.0]
    (Windows PowerShell: $env:ELEVENLABS_API_KEY="sk_..."; python take.py)

It writes data/take.json: ElevenLabs' answer as it came (the MP3 as base64 and
the timing of every character). Everything after that — fitting the take into
the 15 s, the word timings that drive the cuts, the mix — is
`python3 audio.py voice`, which reads this file and needs no network.
"""
import json, os, sys, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
# What the narrator says. Spelled for the voice: "RP Forge", "QB Core" and
# "Five M" are read letter by letter, which is how people say them.
SCRIPT = ("Running a Five M server? Describe the script you need. "
          "RP Forge writes it for QB Core, ESX, Q-box, or Standalone, checks it, and gives you a ready resource. "
          "Convert frameworks in one click. No subscription needed, just credits. RP Forge.")
DEFAULT_VOICE = 'nPczCjzI2devNBz1zQrb'   # "Brian" — deep, calm, unhurried


def main():
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    key = os.environ.get('ELEVENLABS_API_KEY')
    if not key: raise SystemExit('set ELEVENLABS_API_KEY first')
    voice, speed = arg('--voice', DEFAULT_VOICE), float(arg('--speed', 1.0))
    body = {'text': SCRIPT, 'model_id': 'eleven_multilingual_v2',
            'voice_settings': {'stability': .55, 'similarity_boost': .8, 'style': .15, 'use_speaker_boost': True, 'speed': speed}}
    req = urllib.request.Request(
        f'https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps?output_format=mp3_44100_128',
        data=json.dumps(body).encode(), headers={'xi-api-key': key, 'content-type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=120) as r: res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f'ElevenLabs answered {e.code}: {e.read().decode(errors="replace")[:400]}')
    res['_request'] = {'voice': voice, 'speed': speed, 'text': SCRIPT, 'model': body['model_id']}
    os.makedirs(os.path.join(HERE, 'data'), exist_ok=True)
    out = os.path.join(HERE, 'data', 'take.json')
    with open(out, 'w') as f: json.dump(res, f)
    al = res.get('alignment') or res['normalized_alignment']
    print(f"take: {out}  ({max(al['character_end_times_seconds']):.2f}s of speech, voice {voice})")


if __name__ == '__main__':
    main()

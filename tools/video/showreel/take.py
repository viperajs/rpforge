#!/usr/bin/env python3
"""
Records the narrator's take with ElevenLabs — the one step that needs the
internet. Standard library only, so it runs on any machine with Python 3:

    ELEVENLABS_API_KEY=sk_... python3 take.py [--ep showreel|screenshot|design|casino|casinoclip|casinolong|casinoshort|tiktok] [--voice <id>] [--speed 1.0]
    (Windows PowerShell: $env:ELEVENLABS_API_KEY="sk_..."; python take.py --ep screenshot)

It writes data/<ep>/take.json: ElevenLabs' answer as it came (the MP3 as base64 and
the timing of every character). Everything after that — fitting the take into
the 15 s, the word timings that drive the cuts, the mix — is
`python3 audio.py voice`, which reads this file and needs no network.
"""
import json, os, sys, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
# What the narrator says, per episode. Spelled for the voice: "RP Forge",
# "QB Core", "Five M" and "N.U.I." are read letter by letter, which is how
# people say them. Every claim here is one the product backs — see README.md.
SCRIPTS = {
    'showreel': ("Running a Five M server? Describe the script you need. "
                 "RP Forge writes it for QB Core, ESX, Q-box, or Standalone, checks it, and gives you a ready resource. "
                 "Convert frameworks in one click. No subscription needed, just credits. RP Forge."),
    'screenshot': ("Found a UI you like? Paste a screenshot. "
                   "RP Forge reads the layout, plans it with you for free, then builds it as your own N.U.I., wired up and checked. "
                   "No logos copied, no extra credits. RP Forge."),
    'design': ("Want your UI just right? Open Design mode, describe the app, and use it like in the game. "
               "Click anything, say what to change, and watch it update. "
               "Every change is a new version, and Undo is free. RP Forge."),
    'casino': ("This is Lucky Bet, an in-game casino app for your Five M server. "
               "Choose over or under, set your bet, and roll. "
               "Target, payout and win chance, always on screen. Fake money only. Built with RP Forge."),
}
SCRIPTS['casinoclip'] = SCRIPTS['casino']    # the same showcase, cut from the owner's own footage
# The owner's in-game footage of LuckyBet on their QBCore server (2026-11-02):
# a long cut (16:9) and a short (9:16). Every claim is in the footage — see README.md.
SCRIPTS['casinolong'] = (
    "This is Lucky Bet: a full casino running on a real Five M server. And RP Forge built it. "
    "You describe it, and RP Forge writes the whole resource for QB Core, nine files, checked before you get them. "
    "Then Design mode: open the UI, play it, and click anything to change it. "
    "In the game, it opens right from the phone. Move money in from your bank, and you're playing. "
    "Dice. Mines. Plinko. Blackjack. Roulette. Hi-Lo. The wheel. "
    "Every win and every loss lands in your balance. Your server, your casino, in-game cash only. "
    "What will you build? Built with RP Forge.")
SCRIPTS['casinoshort'] = (
    "This casino runs on a real Five M server, and RP Forge built it. "
    "It opens from the phone. Move money in from your bank, then play. "
    "Dice. Mines. Plinko. Blackjack. Roulette. Hi-Lo. The wheel. "
    "In-game cash only. You describe it, RP Forge writes it. What will you build? Built with RP Forge.")
# The short again for TikTok, which took the first one down: the same footage
# told as a build story — no casino, bet or win in the words or on screen, no
# payouts, no table games, the currency said out loud. See README.md.
SCRIPTS['tiktok'] = (
    "This phone app runs on a real Five M server, and RP Forge built it. "
    "You describe it, RP Forge writes the whole resource: nine files, checked before you get them. "
    "Then open Design mode, click anything, and change it. "
    "In the game, it opens right from the phone. In-game currency only, no real money. "
    "What will you build? Built with RP Forge.")
# Seconds per episode where it isn't the usual 15.
LENGTHS = {'casinolong': 43, 'casinoshort': 24, 'tiktok': 25}
SCRIPT = SCRIPTS['showreel']
DEFAULT_VOICE = 'nPczCjzI2devNBz1zQrb'   # "Brian" — deep, calm, unhurried


def main():
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    key = os.environ.get('ELEVENLABS_API_KEY')
    if not key: raise SystemExit('set ELEVENLABS_API_KEY first')
    voice, speed, ep = arg('--voice', DEFAULT_VOICE), float(arg('--speed', 1.0)), arg('--ep', 'showreel')
    if ep not in SCRIPTS: raise SystemExit(f'no episode {ep!r} — one of {", ".join(SCRIPTS)}')
    body = {'text': SCRIPTS[ep], 'model_id': 'eleven_multilingual_v2',
            'voice_settings': {'stability': .55, 'similarity_boost': .8, 'style': .15, 'use_speaker_boost': True, 'speed': speed}}
    req = urllib.request.Request(
        f'https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps?output_format=mp3_44100_128',
        data=json.dumps(body).encode(), headers={'xi-api-key': key, 'content-type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=120) as r: res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f'ElevenLabs answered {e.code}: {e.read().decode(errors="replace")[:400]}')
    res['_request'] = {'voice': voice, 'speed': speed, 'text': SCRIPTS[ep], 'model': body['model_id'], 'ep': ep}
    os.makedirs(os.path.join(HERE, 'data', ep), exist_ok=True)
    out = os.path.join(HERE, 'data', ep, 'take.json')
    with open(out, 'w') as f: json.dump(res, f)
    al = res.get('alignment') or res['normalized_alignment']
    print(f"take: {out}  ({max(al['character_end_times_seconds']):.2f}s of speech, voice {voice})")


if __name__ == '__main__':
    main()

# Licences — what is in the film and who owns it

## Music and sound effects

**Original. Written for this film and synthesised from code — there is no sample,
loop, preset pack or third-party recording in it.**

`scripts/audio.mjs` builds every sound from arithmetic (oscillators, seeded noise,
envelopes, filters, a delay and a reverb of its own) and writes the mix to
`public/audio/mix.wav`: the kick, clap, hats, bass, plucks, pad and bells of the
128 BPM bed, and every effect — the console buzz, key clicks, whooshes, risers,
the hammer's clang and boom, the file ticks and the check chimes.

- Author / owner: RP Forge (the repository's owner). Nothing to attribute, no
  royalty, no licence to buy or renew.
- Cleared for: commercial use, paid ads, every platform, for good.
- A platform's own "commercial music library" is not needed and not used. If a
  platform asks where the audio comes from: "original audio".

## Voice-over

ElevenLabs text-to-speech, `eleven_v4`. The script is in `vo/script.json`; the
take the API returned is cached in `vo/cache/` (audio + character timestamps).

- Wanted voice: **Noah – Confident Canadian Narrator**, `9hb1f7xQcMLB90qbYSY3`.
- **The cached take is a stand-in** (Liam, `TX3LPaxmHKxFdv7VOQHJ`): ElevenLabs
  refuses library voices such as Noah to free plans (402 `paid_plan_required`),
  and audio made on a free plan is **non-commercial only** and must credit
  ElevenLabs.
- **Before this film runs as an ad, generate the final take on a paid ElevenLabs
  plan** (a paid plan carries the commercial licence): put the key in
  `.env.local`, run `npm run vo`, then `npm run build`. `npm run check` says
  whether the film still carries the stand-in.

## Fonts

Outfit, Inter and JetBrains Mono — the three families `frontend-react` uses —
from the `@fontsource/*` packages. All three are under the SIL Open Font
License 1.1, which allows commercial use and embedding in video.

## Logo and brand

`promo/logo/mark.png`, the repository's own mark. The frameworks are named in
text only (QBCore, ESX, Qbox, Standalone): no third-party logo is shown.

## The character

"Forgebot" is original: drawn in SVG in `src/components/Mascot.tsx`. It is not
based on an existing character, a real person or a generated avatar.

## Remotion

The film is rendered with Remotion 4. Remotion is free for individuals and for
companies of up to three people; a larger company needs a Remotion company
licence (remotion.dev/license). ffmpeg does the mux and the loudness measurement.

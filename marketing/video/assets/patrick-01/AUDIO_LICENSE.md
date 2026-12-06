# Audio in rpforge-patrick-01.mp4

Nothing in this video's sound comes from a music library, a sample pack or the
original meme. One voice line after the cut is generated speech (below).

## 0.00 – 8.37 s, the joke

The clip's own sound track (`patrick.mp4`, the Higgsfield generation supplied
by the owner): the "Patrick…" line, the slurp, the can, the keyboard, the sigh.
No voice was added or replaced and no music runs under it.

Processing only (`render.js`): resampled to 48 kHz, a 70 Hz high-pass, light
noise reduction (`afftdn`, 6 dB), +9 dB of gain. The same track's first third
of a second closes the video (13.37 – 13.70 s) so the last frame runs into the
first.

Rights: the clip and its sound are the owner's Higgsfield output. Whether the
plan it was made on covers commercial use is for the owner to confirm; nothing
in this repository can check that.

## 8.37 – 13.37 s, the cut to the end card

Every sound is synthesised by `marketing/video/lib/audio.js` from the scene's
cue list: arithmetic on sine, saw and seeded-noise oscillators, written for
this video. No recording, sample, loop, preset or third-party audio is read,
and a render makes the same samples every time.

| Sound | Where | How it is made |
| --- | --- | --- |
| Record scratch | 0.16 s before the cut | a computed table of tones and noise read forwards, backwards and forwards again at a changing speed |
| Impact | on the cut, softer on the end card | a sine that falls to 40 Hz and a noise burst |
| Key clicks, button click | while the sentence is typed and sent | a few milliseconds of noise and a sine |
| Whoosh | as the message is sent | noise through a band-pass filter whose centre climbs |
| File blips | one per file | sine notes up a minor pentatonic scale |
| Chime | when the result lands | a four-note sine arpeggio |
| Beat, 132 BPM, 11 beats | from the cut to the end | kick, clap, hats, bass and saw stabs; ducked under the kick and under every sound above |

Rights: original work made for RP Forge as part of this repository; there is no
third-party licence to keep. It is not a copy or an imitation of the original
meme's audio or of any published track.

## 8.47 – 12.00 s, the voice line

"RP Forge. Describe it. Get the whole resource." (`voice.mp3`), added on the
owner's request on 2026-12-06. Generated speech: ElevenLabs text to speech,
model `eleven_v4`, library voice "Ted X - Crisp, Modern Commercial & Ad"
(voice id `zmoKyttV2mYY9o24linz`), one take, made on the owner's ElevenLabs
account. No real person's voice was recorded or cloned for this video.

Processing (`render.js`): an 80 Hz high-pass, played 10% faster so it ends as
the end card lands, +6 dB, and the synthesised sound ducks under it (about
9 dB below the voice while it speaks). The joke before the cut has no added
voice.

Rights: ElevenLabs licenses generated audio for commercial use on its paid
plans; which plan the account is on, and so whether this line may be used in
an ad, is for the owner to confirm.

## Master

One fixed gain and a peak limiter over the whole mix (no compressor, so the
quiet half stays quiet): -14.2 LUFS integrated, true peak -1.3 dBTP, AAC 192 kbit/s, 48 kHz stereo.

# Music and sound — `rpforge-unaware-hook-01`

## The music and the designed effects

**Original. Written for this film and synthesised from code. There is no
sample, loop, preset pack, stock track or third-party recording in it.**

`marketing/video/unaware-hook-01/audio.mjs` builds every sound from arithmetic —
oscillators, seeded noise, envelopes, filters, a delay and a reverb of its own —
and writes the film's audio: the kick, clap, hats, bass, plucks, pad and bells
of the 150 BPM cue, the hit on each cut (a hammer's clang, a boom, a cymbal),
the risers and whooshes into the cuts, the key click on every caption word, the
error buzz, and the chimes.

| | |
|---|---|
| Source | `marketing/video/unaware-hook-01/audio.mjs` in this repository |
| Author / owner | RP Forge (the repository's owner) |
| Licence | None needed: it is the owner's own work. Nothing to attribute, no royalty, nothing to buy or renew |
| Cleared for | Commercial use, paid ads, every platform, without a time limit |
| If a platform asks where the audio is from | "Original audio" |

The instrument code (the functions that make a kick, a clang, a riser…) was
first written for the earlier "unaware" 15 s short in this repository
(`feature/unaware-short-15s`, `marketing/video/scripts/audio.mjs`) and is reused
here; the cue itself — tempo, harmony, arrangement, where every sound falls — is
new. The build is deterministic: the same `edit.mjs` gives the same file.

Mastered to −14 LUFS integrated with the true peak under −1 dBTP;
`check.mjs` measures both on the finished film.

## The clips' own sound

The three clips are Higgsfield generations supplied by the owner
(`clip1.mp4`, `clip2.mp4`, `clip3.mp4` in this folder). A clip's own sound is
kept, under the music, only when it measures as effects — hits and sparks — and
not as a voice, a tune or hiss; otherwise it is muted. The build prints what it
decided for each clip and stores it in its `audio.json`.

**All three are kept, under the music.** None holds a voice or a tune:

| Clip | What is in it | Measured | Level in the mix |
|---|---|---|---|
| `clip1.mp4` | the burst of sparks, three clanks after the facepalm | 1% of it pitched, crest 17.7 dB | −7.1 dB |
| `clip2.mp4` | the pull out of the screen, the hammer on the anvil, a short beep | 0% pitched, crest 19.8 dB | −0.8 dB |
| `clip3.mp4` | footsteps, the rack powering up, a chime on the thumbs-up | 0% pitched, crest 20.4 dB | −1.5 dB |

Each is high-passed at 140 Hz and set 9 dB under the music bed of its stretch
(the level column is the gain that took). "Pitched" is the share of the clip
that has a steady pitch in a voice's range; the crest is how far its peaks stand
over its average — hits, not a hum or hiss.

This was decided by measurement and by reading each clip's spectrogram, not by
ear. To mute a clip, set its `audio` to `'mute'` in `unaware-hook-01/edit.mjs`
and build again; the music and the designed effects carry the film without it.

Their use is covered by the Higgsfield plan they were generated on — that
licence is the account holder's to confirm; nothing in this repository can
check it.

## Voice

None. There is no voice-over and no text-to-speech in this film.

## Font

Outfit — the display face `frontend-react` uses — from the `@fontsource/outfit`
package, under the SIL Open Font License 1.1, which allows commercial use and
embedding in video.

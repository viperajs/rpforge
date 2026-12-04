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
not as a voice, a tune or hiss; otherwise it is muted. What was decided for
each clip, and why, is printed by the build and stored in the build's
`audio.json`; the pull request quotes it.

Their use is covered by the Higgsfield plan they were generated on — that
licence is the account holder's to confirm; nothing in this repository can
check it.

## Voice

None. There is no voice-over and no text-to-speech in this film.

## Font

Outfit — the display face `frontend-react` uses — from the `@fontsource/outfit`
package, under the SIL Open Font License 1.1, which allows commercial use and
embedding in video.

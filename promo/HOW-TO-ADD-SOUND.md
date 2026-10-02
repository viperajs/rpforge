# Adding sound

`rpforge-deploy.mp4` and its Short ship **with a narration track**. Every other
video in this folder is silent. This is how the narration was made, and how you
add music yourself.

## What could and couldn't be generated

**Music could not be AI-generated for these videos.** The Higgsfield audio tool
only does text-to-speech; it explicitly refuses standalone music and sound
effects, and there is no music model available to it. So:

- **Narration** — generated (Seed Audio TTS, voice *Arthur*, 0.5 credits a line;
  the deploy video's six lines cost 3 credits).
- **Music** — has to come from you or from YouTube. Options below.

## Adding music: three ways

### 1. YouTube's own Audio Library (safest)
YouTube Studio → **Audio Library**. Free, cleared for monetisation, and
because it's YouTube's own catalogue it will not trigger a Content ID claim.
Filter by mood, download, lay it under the video.

### 2. The Shorts editor, after uploading
For a Short: upload it, then use **Add sound** in the Shorts editor. Trending
audio gets surfaced to more viewers than a track you supply yourself.

### 3. ffmpeg, before uploading
To lay a music bed under any of these files. This ducks the music to about 18%
so a voiceover still cuts through, and stops at the end of the video:

```bash
ffmpeg -i rpforge-deploy.mp4 -i music.mp3 -filter_complex \
  "[1:a]volume=0.18,afade=t=in:st=0:d=1.5,afade=t=out:st=45:d=3[bed];\
   [0:a][bed]amix=inputs=2:normalize=0:dropout_transition=0[a]" \
  -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -shortest out.mp4
```

For a **silent** video (all the others), there is no `[0:a]` to mix, so it is
simply:

```bash
ffmpeg -i rpforge-heist.mp4 -i music.mp3 \
  -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -shortest out.mp4
```

Set `afade=t=out:st=` to a few seconds before the end of that specific video.

## How the narration was built

Worth knowing if you want to redo it with different copy or a different voice.

1. **Cut the video silent first**, then read the exact segment boundaries out of
   the build (`build_deploy_video.sh` prints them). Narration is written to fit
   those, one line per section.
2. **Generate one line per section**, not one long take — a bad line then costs
   0.5 credits to redo instead of the whole script.
3. **Check each line against its slot before muxing.** Three of the six
   overran on the first pass: the TTS reads at roughly 1.6 words per second,
   not the 2.5 I assumed. The fix was to *lengthen the cards to fit the
   narration* rather than rush the speech — in an explainer the voice should
   set the pace. Cards are padded by freezing their final frame
   (`tpad=stop_mode=clone`), since the recorded card clips are only ~5.5s.
4. **Lay them on the timeline** with `adelay` per line, `amix` with
   `normalize=0` (otherwise each line is ducked as the others sum), then
   `loudnorm=I=-16:TP=-1.5` — the level YouTube normalises to — and a limiter.
   `scratchpad/mux_vo.sh` does this.
5. **Verify by measurement, not by ear-less assumption**: sample each section
   with `volumedetect` and confirm speech is actually present where it should
   be. All six sections land at -17 to -22 dB mean with peaks near -4 dB.

A different voice is a one-line change — `list_voices` returns the preset ids.

## The narrated Short (`shorts/rpforge-voice-31s.mp4`)

Voice Arthur again (Seed Audio, 0.3 credits a line), but mixed by the renderer
itself: `FILM.voice` in `tools/video/film/short-voice.js` lists each line and
its start time, and `render.js` ducks the music under it.

**Transcribe every generated line before using it.** One raw line ran 11.4 s
for a 4 s sentence; `faster-whisper` showed it continuing into gibberish and
"I'm Arth." after the real words. The cut (4.7 s) and the per-word timings that
drive the on-screen captions both came from that transcript. The final mix was
transcribed again to confirm the voice is intelligible over the music.

Two of the six lines (steps 1–2) hit the account's daily generation limit, so
that stretch runs on music and on-screen headlines. Generating them later and
adding them to `FILM.voice` at 3.0 s and 8.0 s is the whole change.

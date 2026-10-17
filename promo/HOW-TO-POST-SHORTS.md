# How to post a Short

**Upload from a desktop browser, not the phone app.** On mobile you cannot set
a custom thumbnail for a Short — the app only lets you pick a frame from the
video. Everything below assumes desktop YouTube Studio.

## Steps

1. Go to **studio.youtube.com** → **Create** (top right) → **Upload videos**.
2. Drag in the `.mp4`. YouTube detects it as a Short automatically: it is
   vertical 9:16 and under 60 seconds, so you do not need the `#Shorts`
   hashtag. (Adding it does no harm.)
3. **Title** — this is the one piece of text people actually read on a Short.
   It sits over the video. Keep it under ~60 characters so it doesn't truncate.
4. **Description** — barely visible on Shorts. One line plus tags is enough;
   the copy is in `YOUTUBE.md` under "Shorts descriptions".
5. **Audience**: "No, it's not made for kids".
6. Publish.
7. **Now set the thumbnail.** Go to **Content → Shorts**, click the Short,
   and upload the matching `-short.png` cover. This step only exists after
   publishing, and only on desktop.

## Which cover goes with which Short

| Short | Cover |
|---|---|
| `shorts/rpforge-heist-howto-short.mp4` | `covers/heist-howto-short.png` |
| `shorts/rpforge-hud-howto-short.mp4` | `covers/hud-howto-short.png` |
| `shorts/rpforge-mdt-howto-short.mp4` | `covers/mdt-howto-short.png` |
| `shorts/rpforge-how-it-works-short.mp4` | `covers/howto-short.png` |
| `shorts/rpforge-heist-short.mp4` | `covers/short-heist.png` |
| `shorts/rpforge-hud-short.mp4` | `covers/short-hud.png` |
| `shorts/rpforge-mdt-short.mp4` | `covers/short-mdt.png` |
| `shorts-v3/fix-my-script-short.mp4` | `covers-v3/fix-my-script-short.png` |
| `shorts-v3/screenshot-to-script-short.mp4` | `covers-v3/screenshot-to-script-short.png` |
| `shorts-v3/checked-first-short.mp4` | `covers-v3/checked-first-short.png` |
| `shorts-v3/free-plan-short.mp4` | `covers-v3/free-plan-short.png` |
| `shorts-v3/six-ui-looks-short.mp4` | `covers-v3/six-ui-looks-short.png` |

Titles and descriptions for the `shorts-v3/` set are in `YOUTUBE.md` under
"Shorts v3".

## Specs — all files here already pass

| Requirement | Limit | Ours |
|---|---|---|
| Aspect / resolution | 9:16, 1080x1920 | 1080x1920 ✓ |
| Length | ≤ 60s to be safely a Short | 18-55s ✓ |
| Format | MP4 or MOV | MP4 ✓ |
| Thumbnail size | 1080x1920 | 1080x1920 ✓ |
| Thumbnail file size | **under 2 MB** | 0.43-0.83 MB ✓ |
| Thumbnail format | JPG, PNG, GIF, BMP | PNG ✓ |

## Two things worth doing

**Add music before uploading.** Every cut in `shorts/` is silent. Shorts with
no audio get pushed less, and viewers bounce. Either add a track in your
editor, or use YouTube's own **Add sound** in the Shorts editor after upload —
using YouTube's library keeps it clear of copyright claims. The `shorts-v3/`
cuts already carry a synthesized sound-effects track; music is optional there.

**Keep the focal point centred.** The channel shelf crops Shorts thumbnails
toward the middle. These covers are built centred for that reason, so they
survive the crop.

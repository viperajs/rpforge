---
tags: [content, youtube]
summary: Corrected descriptions and upload order for the finished promo videos.
updated: 2026-09-14
---

# YouTube descriptions — corrected for launch

`promo/YOUTUBE.md` was written pre-launch. Every description in it ends with
**"RP Forge is launching soon."** and a **`[YOUR LINK]`** placeholder. Both are
now wrong — the site is live at https://www.rpforge.co.

**Use the descriptions in this file instead.** The titles, tags, chapters and
cover/file mappings in `promo/YOUTUBE.md` are all still correct — only the
closing lines change.

---

## Global find-and-replace for every description

| Find | Replace |
|---|---|
| `RP Forge is launching soon.` | `RP Forge is live.` |
| `[YOUR LINK]` | `https://www.rpforge.co` |
| `Try it: [YOUR LINK]` | `Try it: https://www.rpforge.co` |

That alone makes all 20+ existing descriptions correct. Everything below is the
optional upgrade — a stronger closing block now that we can actually sell.

---

## Recommended closing block (replaces the "launching soon" line)

Paste this at the end of any description, above the chapters:

```
RP Forge is live — https://www.rpforge.co

Prepaid credits, no subscription. €5 for 10 full resources, and they don't
expire. If a generation comes back truncated or incomplete, you're not
charged for it.
```

For Shorts, where the description is barely read, the one-liner version:

```
Live at https://www.rpforge.co — prepaid credits, no subscription.
```

---

## Upload order (highest value first)

The set is large; don't dump it all in one day. Two per day, best-performing
format first.

| Day | Upload | Why this order |
|---|---|---|
| 1 | `shorts/rpforge-heist-short.mp4` | Shorts get the most reach cold. Heist is the most visually impressive. |
| 1 | `rpforge-heist-howto.mp4` | The long-form companion — Shorts viewers who want depth land here. |
| 2 | `shorts/rpforge-hud-short.mp4` | HUD has the broadest search intent of the three. |
| 2 | `rpforge-hud-howto.mp4` | |
| 3 | `shorts/rpforge-convert-short.mp4` | Converter is our least-contested differentiator. |
| 3 | `rpforge-convert.mp4` | |
| 4 | `shorts/rpforge-mdt-short.mp4` | |
| 4 | `rpforge-mdt-howto.mp4` | |
| 5 | `shorts/rpforge-deploy-short.mp4` | Deploy has narration already — no music needed. |
| 5 | `rpforge-deploy.mp4` | |
| 6 | `rpforge-how-it-works.mp4` + short | The overview. Best as the channel trailer once the others exist. |

Remaining `-broll` variants: hold as re-uploads or A/B tests. Per
`promo/YOUTUBE.md`, upload the b-roll version **or** the plain one, never both.

---

## Reminders carried over from promo/

- **Add music before uploading.** Every cut except the two deploy videos is
  silent. Silent Shorts get pushed less. Use YouTube's own Add sound to stay
  clear of copyright claims.
- **Upload Shorts from desktop**, not the phone app — custom thumbnails can
  only be set on desktop, after publishing, under Content → Shorts.
- **Audience: "No, it's not made for kids"** on every upload.
- **Synthetic content disclosure**: the `-broll` cold opens are photorealistic
  AI footage, so YouTube's "altered or synthetic content" setting applies to
  those uploads. The plain cuts are real screen capture and don't need it.
- **Pin the honesty comment on every video**, but use the corrected wording
  below. The version in `promo/YOUTUBE.md` says the resources are "Lua and JS
  syntax-checked … server logic and the NUI both exercised". That's true of
  *these specific resources* — they went through `backend/tools/`'s lint and
  harnesses — but under a product video it reads as what the product does to
  *your* generation, and it isn't. Nothing parses or executes code on the
  production path. See [[CLAIMS-AUDIT]].

  Corrected pinned comment — one word ("These", scoped explicitly) does it:

  ```
  The resources in this video were checked before recording: linted, manifest
  verified, and the server logic and NUI actually exercised on a test harness.
  That's more than a generation gets automatically — every generation is
  statically validated and gated for completeness, but nothing is executed for
  you. They have not been run on a live FiveM server here either. Test on your
  own dev server before going live.
  ```

  This is a feature of how we sell, not a disclaimer to bury.

# RP Forge — marketing workspace

Everything for selling the product. Built to be picked up cold by a session
with no memory of the last one.

## Files

| File | What it's for |
|---|---|
| `MORNING-BRIEF.md` | **Owner starts here.** Decisions needed, what's ready, what's blocked. |
| `PLAYBOOK.md` | Read before writing copy. Verified claims, ICP, differentiators, objection handling, tone. Never make a product claim that isn't in here. |
| `RESEARCH.md` | Competitive intel and channel research. Dated entries — append, don't rewrite. |
| `BACKLOG.md` | Ranked growth work, including product changes. |
| `CALENDAR.md` | 14-day posting running order. |
| `LOG.md` | What each session did. Append at the top. |
| `content/x-twitter.md` | Ready tweets and threads. |
| `content/reddit-forum.md` | Ready Reddit / Cfx.re / Discord posts. |
| `content/youtube-updated.md` | Corrected descriptions for the finished `promo/` videos. |
| `content/comparison-article.md` | Honest competitor round-up, drafted. |
| `content/guide-server-side-security.md` | Educational guide, drafted. |
| `OUTPUT-AUDIT.md` | What the generated output actually demonstrates — including where it failed. |
| `CLAIMS-AUDIT.md` | **Read before any validation claim.** Which words are licensed to mean what. |

## Ground rules

1. **Nothing posts automatically.** There is no posting access — no X, Reddit,
   Discord or YouTube credentials. Everything here is prepared for a human to
   copy-paste. Do not claim anything was published.
2. **Verify claims against code before writing them.** `backend/model_tiers.py`
   for tiers and credit costs, `backend/stripe_handler.py` for pack pricing.
   Marketing that overstates the product is worse than no marketing.
3. **Honesty is the positioning.** Volunteer limitations before anyone asks.
   This is why a paid tool gets trusted in a community full of Tebex pages.
4. **Append to `LOG.md` every session** so the next one doesn't redo the work.

## Overnight sessions

A Routine fires hourly during the owner's overnight window
(00:00–06:59 Bulgarian time = 21:00–03:59 UTC). Each firing should:

1. Read `LOG.md` to see what's already done.
2. Pick the highest-value unfinished item from `BACKLOG.md` or `CALENDAR.md`.
3. Do one substantial thing — new content, deeper research, a corrected asset.
4. Append to `LOG.md` and commit.

Don't produce volume for its own sake. One well-researched post beats ten
generic ones, and the owner has to read all of it in the morning.

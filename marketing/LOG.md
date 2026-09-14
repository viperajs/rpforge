# Session log

Newest first. One entry per session. Keep entries short and factual —
what was produced, what was found, what's blocked.

---

## 2026-09-14, 03:05 UTC — shift 7: morning brief, window closing

Final shift of the window (00:00-07:00 Bulgarian). Wrote
`marketing/MORNING-BRIEF.md` — the handover page. Six shifts produced ~17,000
words across 13 files; the brief reduces that to three decisions only the owner
can make, what's ready to use today, and a suggested order.

Leads with the three blockers: the GTA 6 headline, the unverifiable Reddit
rules, and the missing blog route. States both claim errors plainly rather than
burying them, since the owner should hear them from me.

Updated `README.md` to point new sessions at the brief and the two audits.

### Night summary

**Verified:** Cfx.re rules (Releases closed to us — Tebex mandatory, resources
only), real 2026 FiveM price anchors, FiveM YouTube ecosystem (store-owned,
sponsorship dropped).

**Produced:** playbook, research, backlog, calendar, 11 tweets + 3 threads, 5
Reddit/forum/Discord posts, corrected YouTube descriptions + upload order, a
1,550-word comparison article, a 1,375-word security guide, an output audit and
a claims audit.

**Corrected:** two false claims of my own, plus an unverified price figure.
Found one genuine product finding (the money dupe static validation missed) and
one strong product idea (run the harness during generation).

**Unblocked nothing that needed publishing** — there is no posting access, by
design. All output is copy-paste ready.

**Higgsfield: 24.55, untouched all night.**

---

## 2026-09-14, 02:15 UTC — shift 6: claims audit

After last shift's false claim, I checked **every** validation claim in the
folder against the code that runs it. Found another one.

### 🔴 Nothing parses or executes code on the production path

`script_validator.py`'s own docstring: *"Pure string analysis: no model calls,
no I/O."* There is no Lua parser, no JS parser, no `node --check`, nothing.

`backend/tools/` does contain `fivem_lint.py`, `fivem_harness.lua` and
`nui_harness.js` — but `main.py` and `ai_generator.py` contain **no reference to
`tools/`**. They're dev-time verification used on the promo demos, not
per-generation validation. Conflating the two is how both errors happened.

**Tweet B1 said** "every generation gets statically validated — Lua and JS
syntax…". Wrong, fixed. The completeness check catches files that stop
mid-construct, which overlaps with but is not syntax validation.

**The pinned video comment** ("Lua and JS syntax-checked … server logic and the
NUI both exercised") is *true of the resources in those videos*, but under a
product video it reads as what the product does to your generation. Not false,
so not urgent — corrected wording written into `content/youtube-updated.md` that
scopes it explicitly.

Wrote `marketing/CLAIMS-AUDIT.md`: what runs per generation vs. what was run once
by hand, the claims that check out, and a table of which words are licensed to
mean what. "Syntax-checked", "tested" and "runs" are **not** available for
product copy until BACKLOG #4a ships.

### 🟢 We've been underselling something real

The validator has two economy checks nobody in our copy mentions:
`find_non_atomic_decrements` (a SQL `SET bal = bal - ?` with no `bal >= ?`
guard — the read-check-write race that drives balances negative) and
`find_unchecked_remove_then_add` (a reward granted without checking the removal
succeeded — two racing requests both get paid).

Both are specific, real money-dupe classes, and no competitor claims anything
equivalent. Added to B1 in place of the false syntax claim, which is a better
tweet than the one it replaces.

### ⭐ Added tweet A11 — the money dupe, told straight

Our own exploit, with the figures, and why reading code can't find that class.
Probably the strongest single post in the folder. Nobody else in this market
publishes their own failure.

Also rewrote the playbook's "AI scripts are garbage" objection to lead with it.
Admitting a real exploit makes a technical buyer trust everything else more.

### The pattern worth naming

Two claim errors in two nights, same cause both times: plausible copy assembled
from what the product *should* do rather than what the code *does*. The buyer
here is technical and can check every one of these by signing up.

Rule now written into the playbook and memory: **open the file before writing
the sentence.**

**No Higgsfield credits spent** (24.55). **Nothing posted anywhere.**

---

## 2026-09-14, 01:30 UTC — shift 5: output audit, and a correction to shift 4

### 🔴 I was wrong last shift. Correcting it plainly.

Shift 4 credited the `grabsLeft` loot counter to the generator and praised it
for "doing the safe thing for the stated reason". **It is a hand patch**
(commit `d6528af`), not model output.

The generated heist had a **money-duplication exploit**. Its loot-grab event had
a 300ms debounce and passed every static check. Loaded on a FiveM runtime stub
and fired 200 times — respecting the debounce — it paid **$978,400** against a
**$40,000** legitimate maximum. Unbounded, linear in call count.

I wrote that praise without checking the file's git history. The claim also went
into the security guide as "real generated output". Both are now fixed.

### ✅ Full audit instead — `marketing/OUTPUT-AUDIT.md`

Four resources, nine checks each. All pass: manifest correctness, no missing
declared files, real ox_lib/oxmysql stack, no invented ox_lib APIs, no SQL
concatenation, parameterised queries throughout, and **19/19 server entry points
validate the caller**.

Provenance pinned per commit `d6528af`: three of four resources are pure model
output; the heist differs in exactly one documented place.

**My own audit had a blind spot too.** The first pass only looked for
`RegisterNetEvent`/`RegisterServerEvent` and reported the MDT as having zero
server entry points — implausible for an MDT, which is what prompted a re-check.
It uses `lib.callback.register`, just as reachable from a client, and my regex
missed the class entirely. Recorded, because a checklist that misses a whole
class of entry point produces false confidence, which is worse than no checklist.

### The story is better told honestly

The money dupe is now **section 3 of the security guide**, written up as our own
failure, with the payout figures. Deliberate: a post about exploits that implies
our generator never produces one is exactly the dishonesty the playbook says we
win by avoiding. "Here's the bug my own tool shipped, and how I found it" is a
stronger credibility signal than a clean example.

The guide's closing now says the real thing too — nothing that checks code
without executing it, ours included, can find a bug like that one.

### 🟢 Product idea this surfaced (BACKLOG #4a)

`backend/tools/fivem_harness.lua` already loads a resource and fires its
handlers. It found what static validation couldn't. If it ran as part of
generation, the claim becomes **"we execute your resource before you're
charged"** — no competitor claims anything near that; they all check text. It
also upgrades the billing guarantee from "complete" to "complete and it ran".
Needs scoping: coverage and cost per generation are unknown.

### Standing limit on all of this

Four resources, all built as promo demos — not a random sample, and demos are
the ones most likely retried until good. **Nothing here supports "always" or a
pass rate.** The honest line is "read these four, including the one that
shipped a money dupe", which is more persuasive than a percentage anyway.

**No Higgsfield credits spent** (24.55). **Nothing posted anywhere.**

---

## 2026-09-14, 00:30 UTC — shift 4: educational guide + first quality evidence

### ✅ Wrote the security guide (`content/guide-server-side-security.md`)

~1,375 words: "Five ways your FiveM script can be exploited, and how to close
each one."

**Deliberately not a beginner-Lua tutorial.** The store blogs all publish
near-duplicate "FiveM Lua Scripting Tutorial for Beginners" posts — a crowded
query full of people who never buy. This targets the same audience one step
later: someone about to put a script on a live server. Thinner competition,
much higher intent, and it's where we actually have authority, since catching
these patterns is literally what our validator does.

Covers: client-as-source-of-truth, client-only job/rank checks, debounces that
limit speed but not total, distance checks (and the latency margin), SQL
concatenation — plus a copy-pasteable five-minute grep audit.

Every code example is real, from `generated/rpf_bankheist/` or
`backend/script_validator.py`. Nothing illustrative was invented.

It sells nothing until three lines at the end. That makes it the strongest
forum post we have — pure value with a disclosure is exactly what Cfx.re's
Development category tolerates. It may be a better R1 than R1.

### ✅ BACKLOG #4b, first pass — we meet the Overextended bar

Inspected `generated/rpf_bankheist/` against the community's stated quality
standard.

Manifest declares and uses the real stack — `@ox_lib/init.lua`,
`@oxmysql/lib/MySQL.lua`, correct `dependencies` — rather than reinventing it or
inventing ox_lib functions that don't exist. `fx_version 'cerulean'` and
`game 'gta5'` both correct.

Server-side posture is real: distance check with a latency margin, police count
testing `onduty` as well as job name, a `grabsLeft` budget *on top of* a
debounce, and server-derived payout shares. The generated source even comments
its reasoning about modded clients.

**Honest limit, recorded in RESEARCH:** this is **one** resource. It's a good
sample, not a measured rate. Do not let this become "always" in any copy. To
make it a real claim, sample 5-10 generations across tiers and count how many
clear each check.

### The thing worth noticing

The playbook says our biggest gap is **no public proof**. It turns out the proof
was already in the repo. The strongest asset we have isn't a claim about
quality — it's a real generated resource a sceptic can read line by line.
Suggested in RESEARCH: publish `generated/rpf_bankheist/` as a browsable sample.

**No Higgsfield credits spent** (24.55). **Nothing posted anywhere.**

---

## 2026-09-13, 23:15 UTC — shift 3: YouTube / sponsorship research

**Result: a negative finding that redirects the plan.**

### 🔴 Paid sponsorship dropped — structural, not budgetary

Nearly every FiveM channel and blog with reach is the content-marketing arm of a
Tebex script store: Quasar Direct, fivem-store.com/blog, ybnlimax.com,
your-script.com/guides, plus the "TOP SCRIPTS" affiliate channels.

Their business is selling finished scripts for $5-80. We let their audience
generate a bespoke one for €0.50. **We substitute for the product they sell**,
so we're not a complementary advertiser — asking them to take our money is
asking them to advertise their own undercutting. No independent FiveM dev
channel with real reach surfaced.

BACKLOG #10 dropped with the reasoning recorded, so nobody re-proposes it.

### ⚠️ Also flagged: most FiveM marketing advice doesn't apply to us

The circulating growth writing is about advertising a **server** to **players**.
We sell a tool to **owners and devs**. "Partner with streamers for in-game
perks" is meaningless here. Noted in RESEARCH so future sessions don't import it
uncritically.

One idea does transfer: channels that **compound** (clips, forum presence,
owned content) build an asset you keep; channels you **rent** buy a spike that
ends with the spend. Our 20+ videos and the comparison article are compounding
assets — and there's nothing worth renting in this niche anyway.

Its sharpest warning applies directly to us: **don't advertise while you have a
retention problem.** We have no free tier and no public proof, so paid traffic
would hit a €5 wall with nothing establishing trust. Fix the funnel first.

### 🟢 The opening: educational SEO

The most useful finding is what the store blogs are *doing* — publishing volumes
of beginner content ("FiveM Lua Scripting Tutorial for Beginners 2026") to
capture people learning to build their own scripts. **Those readers are exactly
our ICP**, and the stores funnel them to pre-made scripts. We could funnel them
to a tool that writes one.

The incumbent content is weak — fivem-store.com alone runs several near-duplicate
tutorial posts, which is volume-over-quality SEO. Beatable with one good guide.

### Consequence: the blog route is now P0

Promoted BACKLOG #4 from "publish the comparison article" to **"ship a blog
route — this is the primary channel"**. With Cfx.re closed, Reddit unverified
and YouTube structurally hostile, owned media is what's left — and we can't
publish any because the frontend has no blog route. That's now the single
biggest thing standing between the finished content and an audience.

Also added #4b: check generated output against Overextended's resources (ox_lib,
oxmysql), which the community repeatedly cites as the quality bar. If ours reads
like theirs that's a defensible claim; if not, better we find out first.

**No Higgsfield credits spent** (still 24.55). **Nothing posted anywhere.**

---

## 2026-09-13, 22:00–23:00 UTC — shifts 1+2 (caught up together)

Both scheduled shifts (21:05 and 22:03 UTC) queued while the session was idle
and were run together at 22:54.

### 🔴 Cfx.re Releases is closed to us — post R5 cancelled

Read the official Releases Rules and FAQ. Two hard blockers:
- *"All paid releases must be sold through **Tebex**"* — we sell via Stripe.
  Mandatory, not preferred. No compliant route exists.
- The category is scoped to FiveM **resources** (scripts, maps, vehicles).
  RP Forge is a web SaaS tool, out of scope regardless of payment method.

R5 cancelled in `content/reddit-forum.md` and struck from the calendar. Also
recorded the moderators' stated posture — they keep rules deliberately blunt
because scoping exceptions is "nearly impossible", so borderline posts get
removed rather than judged. R1 now carries a note suggesting it be posted
**without a URL**, letting people ask in replies instead.

One useful carve-out found: a **support website link is explicitly permitted**
on the forum (alongside Discord and YouTube). So rpforge.co isn't banned
forum-wide — the Releases category's Tebex requirement is the specific blocker.

### 🔴 Reddit rules — could NOT be verified, owner action needed

Reddit is unreachable from this environment. `www.reddit.com` is blocked by the
fetch tool; `old.reddit.com/r/FiveM/about/rules.json` and `/about.json` both
return an empty shell. I did not guess.

**This stays blocking for R2 and R3.** Open both sidebars by hand and check for:
a self-promo ratio rule, a commercial-link ban, account age/karma gates, flair
requirements. `RESEARCH.md` has the checklist.

### ✅ Price anchors verified — tweet A8 was wrong, now fixed

Old draft claimed "Tebex pre-made €15-40, freelance €50-150". Real 2026 figures:

| | Real range |
|---|---|
| Pre-made store script | $5-80 |
| Small custom work (Fiverr) | $80-90 |
| Large system (heist, economy core, dispatch) | hundreds to a few thousand USD |

A8 rewritten with sourced numbers, and reframed to compare against **custom**
work rather than pre-made store scripts — comparing a bespoke generated resource
to a generic pre-built one would have been dishonest, and the custom comparison
is more favourable anyway.

### ✅ Wrote the comparison article (BACKLOG #4)

`content/comparison-article.md`, ~1,550 words. Honest round-up of all 8 tools
that explicitly recommends competitors where they're better — SwisserAI for its
free tier and API grounding, RPForger for steady high-volume use, PixelPilot for
zero-commitment trial — and states plainly that our lack of a free tier is worse
than several of them.

Marked draft: competitor claims come from their marketing, not from testing, so
they're phrased as "they say" and need a fact-check before publishing.

**Strategic note:** with Cfx.re Releases closed and Reddit unverified, owned
media matters more than planned. This article is now the highest-value asset in
the folder — it's the one piece that can be linked anywhere without a moderator
deciding whether it counts as advertising, and it's the right reply when someone
asks "which of these is good?". Publishing it needs a blog route, which the
frontend doesn't have yet.

### Channel mix has shifted

YouTube is now the primary channel, not a secondary one: it's unblocked, we own
20+ finished assets, and Cfx.re explicitly permits YouTube links as "platforms
hosting your marketing materials". The 20+ unposted videos went from "nice to
have" to the main lever.

**No Higgsfield credits spent.** Balance untouched at 24.55.

**Nothing was posted anywhere.** All output is copy-paste ready.

---

## 2026-09-13, 21:00 UTC — setup session

**Built the workspace.** `marketing/` created with playbook, research, backlog,
calendar, session log and three content files.

**Research done (first pass):**
- Mapped 8 direct competitors. **All are monthly subscriptions ($9.99–$39.99).**
  RP Forge is the only prepaid-credit model found → primary positioning lane.
- No competitor claims completeness-gated billing ("not charged for broken
  output"). Our strongest trust differentiator and it's invisible in our own
  marketing.
- No competitor found offers deploy-to-server.
- RP Forge is absent from the competitor-authored comparison round-ups that
  rank for the main buying query.

**Findings that need the owner's decision:**
1. 🔴 **Live site headline says "AI Tools for GTA 6 Roleplay Servers".** Product
   is FiveM; buyers search FiveM + framework names. Top backlog item.
2. 🔴 **All 20+ finished promo videos are unposted**, and their descriptions in
   `promo/YOUTUBE.md` still say "launching soon" with a `[YOUR LINK]`
   placeholder. Corrected copy written to `content/youtube-updated.md`.
3. 🟡 **No free tier** — the one thing freemium competitors have that we don't,
   and our weakest objection answer.

**Content produced:** 10 single tweets, 3 threads, 3 engagement replies,
5 Reddit/forum/Discord posts, corrected YouTube descriptions + upload order.

**Also:** rewrote `memory/project_rpforge.md`, which was badly out of date — it
described a $9/mo subscription model and four generators, with no mention of
ScriptForge, the converter, deploy, credits or the live site. Added
`memory/marketing_rpforge.md`.

**Blocked:** subreddit and Cfx.re self-promo rules unverified — must happen
before any posting. Higgsfield balance is 24.55 credits (~2 clips), so no new
video generation; existing `promo/` footage covers current needs.

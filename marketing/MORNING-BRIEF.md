---
tags: [brief, decisions]
summary: Start here. Decisions needed, what is ready, what is blocked.
updated: 2026-09-14
---

# Morning brief — 14 Sep 2026

Six overnight shifts, 00:00–07:00. Everything is committed and pushed to
`claude/happy-mccarthy-12i98n`. **Nothing was published anywhere** — there's no
posting access, so all of it is copy-paste ready and waiting on you.

There are ~17,000 words across 13 files. This page exists so you don't have to
read them. Start here.

---

## Three decisions only you can make

### 1. 🔴 The site headline is aimed at the wrong market

Live site says **"AI Tools for GTA 6 Roleplay Servers"**. The product is a FiveM
tool. Nobody searches "GTA 6 roleplay" — buyers search *"FiveM script
generator"*, *"QBCore script AI"*, *"ESX to QBCore converter"*. Every competitor
leads with FiveM and the framework names.

This is the cheapest high-impact change available, and it should ship **before**
you drive any traffic — otherwise arrivals land on a GTA 6 page.

Suggested: **"Describe a FiveM script. Get the whole resource — Lua, NUI, SQL."**
sub: *"No subscription. Not charged if it comes out broken."*

→ [[BACKLOG]] #1

### 2. 🔴 Reddit rules — I could not check these, and they block two posts

Reddit is unreachable from my environment (`www.reddit.com` blocked;
`old.reddit.com/.../rules.json` returns an empty shell). I didn't guess.

**Five minutes of your time**, opening two sidebars:
- reddit.com/r/FiveM/about/rules
- reddit.com/r/FiveMServers/about/rules

Look for: a self-promo ratio rule ("1 in 10"), an outright commercial-link ban,
account age/karma gates. Any of the first two changes the posts materially.

→ blocks posts R2 and R3 in [[reddit-forum]]

### 3. 🟡 The blog route — now the primary channel, and it needs code

Every community route is constrained: **Cfx.re Releases is closed to us**
(their rules mandate Tebex for paid releases; we're Stripe, and the category is
for FiveM resources, not SaaS). **Reddit is unverified.** **FiveM YouTube is
structurally hostile** — nearly every channel with reach is a Tebex store's
marketing arm, and we substitute for the product they sell.

What's left is owned media, and the frontend has no blog route, so none of it
can go anywhere. Two finished pieces are waiting on it.

→ [[BACKLOG]] #4

---

## What's ready to use today, no decisions needed

| Asset | Where | Note |
|---|---|---|
| 10 tweets + 3 threads | [[x-twitter]] | **A11 is the best one** — see below |
| 4 Reddit/forum/Discord posts | [[reddit-forum]] | R2/R3 blocked on decision #2 |
| Comparison article, ~1,550 words | [[comparison-article]] | Fact-check competitor claims first |
| Security guide, ~1,375 words | [[guide-server-side-security]] | Our strongest forum post |
| Corrected YouTube descriptions | [[youtube-updated]] | + upload order |
| Sales playbook | [[PLAYBOOK]] | Read before writing any copy |

### The fastest win available

**Your 20+ finished videos are unposted.** Six promo cuts, four walkthroughs,
nine Shorts, covers, thumbnails, a channel banner — all built, all earning
nothing. Their descriptions still said *"launching soon"* with a `[YOUR LINK]`
placeholder; corrected versions and an upload order are in
[[youtube-updated]].

That's the single largest pile of completed work in this project generating zero
return. Add music to the silent ones and start uploading.

---

## The one thing to read in full

**[[OUTPUT-AUDIT]].** Your generated bank heist shipped a **money-duplication
exploit**. A 300ms debounce on the loot grab that passed every static check;
fired 200 times on a runtime stub it paid **$978,400** against a **$40,000**
legitimate maximum.

Two things follow.

**Product:** `backend/tools/fivem_harness.lua` found that, and static validation
never could. It isn't wired into generation today. If it were, the claim becomes
*"we execute your resource before you're charged"* — nobody in this market
claims anything close; they all check text. That's [[BACKLOG]] #4a and it may
be the strongest idea in the folder.

**Marketing:** publish it. Tweet **A11** tells the story straight, with the
figures. No competitor publishes their own exploit, and a technical buyer who
sees a vendor admit one trusts everything else more. It's also now the opening
of the "AI scripts are garbage" objection in the playbook.

---

## Two things I got wrong, and fixed

I'd rather you hear these from me.

**Shift 4:** I credited the heist's `grabsLeft` loot counter to the generator
and praised it. It's a **hand patch** — the generated code is what had the
exploit. I wrote that without checking the file's git history. It had reached
the security guide as "real generated output". Corrected in both places, and the
honest version turned out to be the better story.

**Shift 6:** a tweet claimed every generation is "Lua and JS syntax-checked".
**Nothing parses or executes code on the production path** — `script_validator.py`
is pure string analysis, and `backend/tools/` is dev-time only, never in the
request path. Corrected, and [[CLAIMS-AUDIT]] now records which words are
licensed to mean what.

Same cause both times: copy assembled from what the product *should* do rather
than what the code *does*. The rule is now in the playbook and in memory —
**open the file before writing the sentence.** Your buyer is technical and can
check every claim by signing up.

That audit also found something we'd been *under*-claiming: the validator has two
real economy checks (`find_non_atomic_decrements`, `find_unchecked_remove_then_add`)
that catch specific money-dupe races. No competitor claims anything equivalent
and our copy never mentioned them. They're in the tweets now.

---

## Your strongest position, in one line

Every direct competitor — RPForger, SwisserAI, bldr.chat, PixelPilot,
Intelliscripts — is a **monthly subscription** ($9.99–$39.99). You're the only
prepaid-credit model found. FiveM servers get built in bursts, so subscriptions
charge people through the quiet months.

**"Pay for scripts, not for months."** Nobody can take that lane without
breaking their own revenue model.

Your second-strongest, currently invisible in the product: **you don't charge
for broken output.** It's implemented (`_incomplete_reasons` →
`UnusableOutputError`) and appears nowhere a buyer can see it — not on pricing,
not at generation time.

---

## Suggested order for today

1. Read this page and [[OUTPUT-AUDIT]]. (15 min)
2. Check the two Reddit sidebars. (5 min — unblocks two posts)
3. Fix the headline. (30 min — biggest free win)
4. Start uploading videos, two a day, order in [[youtube-updated]].
5. Decide on the blog route and the runtime-harness idea (#4 and #4a).

---

## Housekeeping

- **Higgsfield: 24.55 credits, untouched.** That's ~2 clips. You said I could
  generate, but `promo/` already covers current needs and I'd rather not burn
  your last credits on speculative b-roll. Say the word if you want new ones.
- The overnight Routine (`trig_01F3mwsj5vZrfaWu7KmVh9pT`) fires hourly
  00:00–07:00 Bulgarian and will run again tonight. Tell me to stop it if you'd
  rather it didn't.
- Every session appends to [[LOG]], newest first, so nothing is redone.

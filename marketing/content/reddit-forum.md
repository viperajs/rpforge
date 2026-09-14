---
tags: [content, reddit, forum, discord]
summary: Ready Reddit / Cfx.re / Discord posts.
updated: 2026-09-14
---

# Reddit + Cfx.re forum + Discord — ready to post

**Read this before posting anywhere.** Reddit and the Cfx.re forum both kill
straight promo. Every post below leads with something useful and mentions the
product once, at the bottom, as a disclosure. That's not modesty — it's the
only version that survives moderation.

**Status of rule verification (2026-09-13):**
- ✅ **Cfx.re** — verified. Releases category is closed to us (Tebex mandatory,
  resources only), so R5 is cancelled. Development/Discussion is the only route.
- 🔴 **Reddit** — still unverified. Reddit is unreachable from the research
  environment; `old.reddit.com/r/FiveM/about/rules.json` returns an empty shell.
  **You must read the sidebars by hand before posting R2 or R3.** Details and
  what to look for: [[RESEARCH]].

---

## Targets

| Where | Notes |
|---|---|
| r/FiveM | Main target. Read rules on self-promotion first. |
| r/FiveMServers | Smaller, more owner-heavy, usually friendlier to tools. |
| ~~Cfx.re forum → Releases~~ | 🔴 Closed to us — paid releases must sell via Tebex, and the category is for FiveM resources, not SaaS tools. |
| Cfx.re forum → Development | Better fit for the teardown/technical posts. |
| Discord: Mods & Bases FiveM | Dev-heavy, has a self-promo channel. |
| Discord: DevNEXUS | FiveM development hub, resource sharing. |

Rule for all Discords: post in the designated self-promo channel only, and be
present in the server for a week before you post anything.

---

## R1 — Cfx.re forum, Development category (post this FIRST, no hard sell)

> ⚠️ **Posting note added 2026-09-13.** Cfx.re moderators keep advertising
> rules deliberately blunt — they've stated publicly that it's "nearly
> impossible to scope what is and what isn't allowed", so they'd rather be
> strict than judge case by case. A borderline post gets removed, not debated.
>
> This post's value is the technical content; the product is one line at the
> end. **Consider posting it with the disclosure but no URL** and letting people
> ask in replies — it costs nothing and removes the only thing a moderator could
> object to. If it stays up and people engage, the link can go in a reply.

**Title:** `Four things I keep seeing break generated FiveM resources`

```
I've spent the last few months building a tool that generates FiveM resources,
which means I've read a very large amount of machine-written Lua. These four
mistakes come up constantly, including from general-purpose models people are
already pasting into their servers. Sharing in case it saves someone a bad night.

**1. Invented APIs.**
The classic is ox_lib.notify_player(). It doesn't exist and never has. General
models hallucinate FiveM's API surface because FiveM is a tiny fraction of their
training data, and they do it with total confidence. Always grep a generated
script for exports you don't recognise before you run it.

**2. Manifest declares files that were never produced.**
fxmanifest.lua lists client/main.lua, the file isn't there. FXServer doesn't
always complain loudly — the resource starts, the file silently doesn't load,
and you get a bug somewhere that looks unrelated. Cross-check the manifest
against the actual file list.

**3. Bare SetTimeout in a per-player loop.**
Fine with one player on a dev server. At 60 players that's 60 timers and your
tick rate suffers. This one only shows up in production, which is the worst
place for it to show up.

**4. Trusting the NUI.**
If a callback doesn't re-check job and rank server-side, a modded client can
fire that event directly. I've seen a generated MDT where a civilian could mark
a warrant as served, and a HUD where the client could push arbitrary values into
the settings table.

For anyone generating scripts with anything: validate the manifest against the
files, grep for unknown exports, and assume every NUI message is hostile.

(Disclosure, since it's relevant to how I ran into all of these: I build
rpforge.co, which generates FiveM resources and runs these checks
automatically. Happy to talk about the validation side specifically — that's
the part I find interesting.)
```

---

## R2 — r/FiveM, the framework-conversion post

**Title:** `Converted a full 8-file QBCore resource to ESX in one pass — here's what actually has to change`

```
Framework conversion is the most tedious job in server development, so I mapped
out everything that has to change when moving a whole resource. Posting the list
because I couldn't find a complete one anywhere.

Core object:
  exports['qb-core']:GetCoreObject()  →  exports['es_extended']:getSharedObject()

Inventory:
  player.Functions.GetItemByName(item)  →  xPlayer.getInventoryItem(item)

Money:
  player.Functions.AddMoney('black_money')  →  xPlayer.addAccountMoney('black_money')

Manifest:
  dependencies { 'qb-core' }  →  dependencies { 'es_extended' }

The SQL schema doesn't need to change at all — it's framework-agnostic.

The part people underestimate: it's not the individual calls, it's consistency
across files. Event names have to match between client and server. Job grades
are strings in one framework and numbers in another (this one bites on Qbox
specifically). If you convert file by file you will get one of these wrong and
it fails silently.

If you're doing it by hand, convert with all files open at once and grep the
whole resource for the old framework's name when you're done. If there's a
single 'qb-core' string left anywhere, you're not finished.

(Disclosure: I built this into rpforge.co because I got tired of doing it
manually. But the list above is the same whether you use a tool or not.)
```

---

## R3 — r/FiveMServers, the honest-tool post

**Title:** `I built an AI FiveM script generator — including the parts that don't work`

```
I've been building rpforge.co for a few months. Rather than post a feature list,
here's what it does and where it falls short, because you'll find the limits
anyway and I'd rather you hear them from me.

**What it does:**
Describe a script in plain English, get the complete resource — fxmanifest,
config, client, server, SQL schema, a working html/css/js NUI, and a README.
Usually around 9 files. ESX, QBCore, Qbox and standalone.

It also converts whole resources between frameworks, and it can push a
generation straight to your server if you pair it once.

**What I did about trust:**
Generated code gets statically validated before it reaches you — Lua and JS
syntax, the manifest cross-checked against the files actually produced, and the
common FiveM failure patterns caught. And if the output comes back truncated or
incomplete, you aren't charged for it. Credit-based tools taking your credits
for broken output is the reason I didn't trust any of them.

**Where it falls short:**
- No free tier yet. €5 for 10 generations is the cheapest way in. I know this
  is the main reason people bounce, and I'm working on it.
- Deploy's last step is manual — you move the folder and run `ensure`. FiveM's
  server sandbox won't let one resource write into another's folder at runtime,
  so nobody can make that part one-click, me included.
- You should test on a dev server before going live. I say this in every video.
  Anyone telling you otherwise about generated code is selling you something.

**Pricing:** prepaid credits, no subscription. €5/10, €18/50, €48/150. They
don't expire. Every competitor I found charges $10-40 a month whether you build
anything or not, which seemed wrong for how server owners actually work — you
build in bursts.

Happy to answer anything, including sceptical questions. Especially those.
```

---

## R4 — Discord self-promo channel (short format)

```
Built a FiveM script generator — rpforge.co

Describe it in plain English → complete resource. fxmanifest, config, client,
server, SQL, working NUI, README. ESX / QBCore / Qbox / standalone.

Also converts whole resources between frameworks (one charge for the resource,
not per file) and deploys to your server from the browser.

Prepaid credits, no subscription — €5 for 10 generations, no expiry.

Two honest notes: the last deploy step is manual because of FiveM's sandbox,
and you should test on a dev server first. If the output comes back broken or
truncated you're not charged for it.

Happy to take questions.
```

---

## ~~R5 — Cfx.re Releases category~~ 🔴 CANCELLED — rules make it impossible

**Do not write this post. It cannot be posted compliantly.**

The official Releases Rules and FAQ state:

> "All paid releases must be sold through **Tebex** and abide to their
> Acceptable Use Policy."

RP Forge sells through Stripe. There is no compliant route — Tebex is mandatory
for any paid release, not merely preferred.

Separately, the Releases category is scoped to FiveM *resources* (scripts, maps,
vehicles, assets). RP Forge is a web SaaS tool, not something you drop into
`resources/`. It's out of scope for the category regardless of payment method.

**What replaces it:** nothing, for now. The Cfx.re route runs through R1 in the
Development/Discussion category only — a genuine technical post where the
product is a footnote. See the revised note on R1 above.

Full rule text and sources: [[RESEARCH]], entry 2026-09-13 22:00.

---

## Posting discipline

1. **R1 first**, on the Cfx.re Development category. It's pure value with a
   disclosure. If it goes well you have standing for everything else.
2. Wait for R1 to settle. **Do not post R2–R5 the same day.**
3. Never post the same text in two places. Reddit cross-posting detection and
   human moderators both catch it.
4. Answer every reply, including hostile ones, in the tone of the playbook —
   concede the real point, then give the real answer.
5. If someone finds a genuine bug in a generated script, **thank them publicly
   and fix it.** That thread becomes the best marketing asset we own.

---
tags: [audit, evidence, product]
summary: What the generated output actually demonstrates, including where it failed.
updated: 2026-09-14
---

# Generated output — audit of what we can actually claim

Run 2026-09-14. Supersedes the looser claims in [[RESEARCH]] (2026-09-14 00:30).

The playbook says our biggest gap is no public proof. This is an attempt to
build some — by auditing real generated resources rather than asserting quality.

---

## What was audited

Four complete resources in `generated/`, nine files each:

| Resource | Framework | Provenance |
|---|---|---|
| `rpf_bankheist` | QBCore | Model output **plus one hand patch** — see below |
| `rpf_bankheist_esx` | ESX | Pure model output (Framework Converter) |
| `rpf_hud` | QBCore | Pure model output |
| `rpf_mdt` | QBCore | Pure model output |

Per commit `d6528af`: *"That patch is the only place the shipped resources
differ from model output."* So three of four are untouched, and the fourth
differs in exactly one documented place.

---

## Results

| Check | 4/4 |
|---|---|
| `fx_version 'cerulean'` | ✅ |
| `game 'gta5'` (not the build-breaking `'gtav'`) | ✅ |
| No file declared in the manifest that doesn't exist | ✅ |
| Declares and uses `oxmysql` | ✅ |
| Declares and uses `ox_lib` | ✅ |
| No invented `ox_lib.*` calls (the canonical hallucination) | ✅ |
| No SQL built by string concatenation | ✅ |
| SQL uses `?` placeholders | ✅ |
| Every server entry point validates the caller | ✅ **19/19** |

**19 server entry points** across the four resources — 11 `RegisterNetEvent`
and 8 `lib.callback.register` — and every one resolves and checks the player
before doing work. The MDT's seven callbacks each call
`getAuthorisedOfficer(source, Config.MinRank)` and bail early, which is exactly
the job-and-rank-on-the-server pattern that goes wrong most often.

### A blind spot in the first version of this audit

The first pass only looked for `RegisterNetEvent`/`RegisterServerEvent` and
reported the MDT as having **zero** server entry points. An MDT with no server
entry points is not plausible, which is what prompted a second look.

It uses `lib.callback.register` — an entry point every bit as reachable from a
client, and one the first script missed entirely. Recorded because the same
blind spot would silently weaken any future audit, and because a checklist that
misses a whole class of entry point is worse than no checklist: it produces
false confidence.

---

## 🔴 The finding that matters most: static validation missed a money dupe

The generated bank heist contained a **real economy exploit**.

Its loot-grab event had a 300ms debounce. It reads as correct. Every static
check above passes on the original file. But loaded onto a FiveM runtime stub
and fired 200 times — respecting the debounce throughout — it paid out
**$978,400** of dirty money against a **$40,000** legitimate maximum. Unbounded,
and linear in call count.

The debounce limited how *fast* the event could fire. Nothing limited how
*often*. Those are different problems and only one was solved.

Fixed by a per-player claim counter granted when loot spawns and spent down per
grab (`grabsLeft`), cleared on `playerDropped`. The same 200 calls now pay six
stacks and stop.

### Correction to the previous session's claim

The 2026-09-14 00:30 [[RESEARCH]] entry credited `grabsLeft` and its reasoning
comment to the generator, and called it "doing the safe thing for the stated
reason". **That was wrong.** `grabsLeft` is the hand patch. The generated code
is what had the exploit.

This audit exists partly because that claim went out without checking the file's
git history first. Provenance before praise.

---

## What we can and cannot say publicly

**Claimable, with evidence:**
- Four complete generated resources pass every static check above.
- 19 of 19 server entry points validate the caller.
- Generated output builds on the real ox_lib/oxmysql stack and does not invent
  ox_lib APIs.
- SQL is parameterised throughout; no concatenation anywhere.

**NOT claimable:**
- Anything with "always" or "every generation" in it. **Four resources**, all
  produced as demos for the promo videos. That is not a random sample, and
  demo resources are the ones most likely to have been retried until good.
- That generated output is free of economy exploits. We have a documented
  counter-example, and it was in the flagship demo.
- That static validation is sufficient. It demonstrably isn't — that's the
  whole lesson of the money dupe.

**The honest line, which is also the better one:**

> Here are four resources it produced. Read them. One of them shipped with a
> money dupe that our static checks passed and only running it caught — that's
> in the write-up too.

That beats a percentage. A sceptical server owner trusts a tool that publishes
its own failure far more than one that publishes a pass rate.

---

## Actions this suggests

1. **Publish the four resources as browsable samples.** The proof already exists
   and costs nothing to expose.
2. **Publish the money-dupe story.** Drafted into
   [[guide-server-side-security]] section 3.
3. **Product:** the runtime harness (`backend/tools/fivem_harness.lua`) found a
   class of bug static validation cannot. If it ran as part of generation,
   "we execute your resource before charging you" would be a claim no
   competitor could match. Raised in [[BACKLOG]].
4. **Widen the sample** before any number is used in marketing — 5-10 fresh
   generations across tiers and resource types, unretried.

# Credits v2 announcement — DRAFT, not posted

Nothing here has been sent or posted. Post it only after the cost basis is
measured on production (`credits-v2-rollout.md`, step 2) and the placeholders
are filled from the final tables.

## Placeholders

| Placeholder | Meaning | Provisional value |
|---|---|--:|
| `{FACTOR}` | new credits for one old credit | 10 |
| `{STD}` | Standard build | 10 |
| `{PLUS}` | Pro build | 12 |
| `{PRO}` | RPForge 2.0 build | 39 |
| `{STARTER_CREDITS}` | Starter pack | 90 |
| `{BASIC_CREDITS}` / `{PRO_CREDITS}` / `{MAX_CREDITS}` | credits a month | 190 / 530 / 1170 |

The provisional values are from a modelled cost basis and will change. Three
statements below depend on them and must be re-checked against the final
table before posting: that Pro and RPForge 2.0 builds cost less than
before, that long single-file conversions and Standard screenshot builds cost more, and
that a Standard build costs more per build on the plans than on the old
Builder pack and the old plan. If the measured basis says otherwise, change
the sentence, not the number.

Since 2026-12-25 "Pro" is also a model tier (it replaced Advanced), and a v2
monthly plan has the same name. Say "Pro build" and "Pro plan" wherever the
two could be mixed up, or rename the plan before v2 goes live.

`tools/check_claims.py` reads this file: every euro price must be one of
`pricing.CREDITS_V2_PACKS` / `CREDITS_V2_PLANS`, and no line may announce a
reduction (no "was / now", no percentages off).

## Discord

**Credits change on 1 January**

From 1 January 2027, credits follow what each build really costs.

Until now one credit was one Standard build, and everything else was a fixed
multiple of that. Some things were priced too high (an RPForge 2.0 build, a
small fix, a Design mode edit) and some too low. From 1 January a credit is a
smaller unit, and every action costs what it actually takes to run.

What stays the same for you:
- **You see the price before you build.** Every paid action says "This will use ~N credits" next to your balance before you press the button.
- **A build that fails costs nothing.** Same as today.
- **Credits you already have are converted so you lose nothing.** Every credit becomes {FACTOR} new credits, and a Standard build costs {STD}. Whatever you could build on 31 December, you can build on 1 January. Pack credits still never expire.

What changes:
- A Standard build is {STD} credits, Pro {PLUS}, RPForge 2.0 {PRO}. Out of a converted balance, Pro and RPForge 2.0 builds cost less than before.
- Fix my script and the Converter show the most they can cost, then charge what the run really used. Never more than the number you saw.
- Converting one long file and building from a screenshot on Standard cost more than before, because they cost more to run.
- The Builder pack is no longer sold. The Starter pack stays: €4.99 for {STARTER_CREDITS} credits that never expire.
- Monthly plans are now Basic (€9.99, {BASIC_CREDITS} credits a month), Pro (€24.99, {PRO_CREDITS}) and Max (€49.99, {MAX_CREDITS}). Unused credits roll over once, up to one month's amount.
- To be straight about it: per Standard build, the new plans cost more than the Builder pack and the old monthly plan did. Per Pro or RPForge 2.0 build they cost less.

Already on a monthly plan? Nothing changes for you until 31 March 2027: same price, the same number of builds, the same carry-over. You'll get an email with what happens after that.

The full table of what each action costs is on the pricing page from 1 January. Questions, ask here.

## X

**1/3**
From 1 January, RP Forge credits follow what each build really costs.

You see the price before you build. A build that fails costs nothing. Credits you already have are converted so you lose nothing.

**2/3**
Until now 1 credit = 1 Standard build and everything else was a multiple of it. That priced RPForge 2.0 builds, small fixes and UI edits too high. From 1 January each action costs what it takes to run.

**3/3**
Every credit you hold becomes {FACTOR}. A Standard build costs {STD}, so your balance builds exactly what it did. Starter stays at €4.99, and monthly plans start at €9.99.

Existing subscribers keep their terms until 31 March.

## Instagram

Credits change on 1 January.

From 1 January 2027, RP Forge credits follow what each build really costs.

→ You see the price before you build
→ A build that fails costs nothing
→ Credits you already have are converted so you lose nothing

One credit used to mean one Standard build. Now a credit is a smaller unit and every action costs what it actually takes to run: {STD} for a Standard build, {PLUS} for Pro, {PRO} for RPForge 2.0. Every credit you hold today becomes {FACTOR}.

Starter stays at €4.99. Monthly plans are Basic €9.99, Pro €24.99 and Max €49.99, and unused credits roll over once.

Already subscribed? Your plan keeps its terms until 31 March 2027.

Full table on rpforge.co/pricing from 1 January.

## Email

Send as a service notice to every verified account that holds credits or has
a plan (a change to what they bought), and to the rest only where account
emails are not turned off. Plain text, with the usual unsubscribe footer.
Subscribers also get the separate notice in `credits-v2-subscriber-notice.md`.

**Subject:** RP Forge credits change on 1 January

Hi,

From 1 January 2027, RP Forge credits follow what each build really costs.

Until now one credit was one Standard build, and every other action was a fixed multiple of that. From 1 January a credit is a smaller unit and each action costs what it takes to run.

What this means for you:

- You see the price before you build. Every paid action shows "This will use ~N credits" next to your balance.
- A build that fails costs nothing, as before.
- Credits you already have are converted so you lose nothing. Every credit becomes {FACTOR} credits and a Standard build costs {STD}, so your balance builds exactly what it did. Pack credits still never expire.

What costs what:

- Standard build {STD} credits, Pro {PLUS}, RPForge 2.0 {PRO}. Pro and RPForge 2.0 builds cost less out of your converted balance than before.
- Fix my script and the Converter show the most they can cost and charge what the run really used, never more.
- Converting one long file and a Standard build from a screenshot cost more than before.

What you can buy from 1 January:

- Starter pack: €4.99 for {STARTER_CREDITS} credits that never expire.
- Monthly plans: Basic €9.99 ({BASIC_CREDITS} credits a month), Pro €24.99 ({PRO_CREDITS}), Max €49.99 ({MAX_CREDITS}). Unused credits roll over once, up to one month's amount.
- The Builder pack is no longer sold. Credits you bought with it stay yours.

Per Standard build, the new plans cost more than the Builder pack and the old monthly plan did; per Pro or RPForge 2.0 build they cost less.

You don't need to do anything. The conversion happens by itself on 1 January.

The full table is at https://www.rpforge.co/pricing from that day. Reply to this email if anything is unclear.

RP Forge

# Notice to existing subscribers — DRAFT, not sent

For every account with a live monthly plan started before 1 January 2027.
Nothing has been sent. Send it with the announcement, and in any case at
least 30 days before `CREDITS_V2_LEGACY_PLANS_UNTIL` (31 March 2027), since it
changes the terms of something they pay for. It is a service notice: it goes
to subscribers whether or not their account emails are on.

Who gets which ending is what `backend/tools/move_subscribers_v2.py` prints in
its dry run (account ids, plans and prices, no emails); the Account page shows
each subscriber the same sentence.

## Placeholders

| Placeholder | Meaning |
|---|---|
| `{OLD_CREDITS}` | their plan's credits a month today |
| `{PRICE}` | what they pay a month today |
| `{FACTOR}` | new credits for one old credit (10 on the provisional basis) |
| `{NEW_MONTHLY}` | `{OLD_CREDITS}` × `{FACTOR}` |
| `{STD}` | credits of a Standard build (10 on the provisional basis) |
| `{PLAN}`, `{PLAN_CREDITS}`, `{PLAN_PRICE}` | the plan theirs becomes: the largest of Basic €9.99, Pro €24.99 and Max €49.99 that costs no more than `{PRICE}` |

Where an old plan goes, by what it costs today: under €9.99 a month it ends
(version B); from €9.99 it becomes Basic; from €24.99 Pro; from €49.99 Max.

## Version A: a plan that moves to Basic, Pro or Max

**Subject:** Your RP Forge plan: what changes on 1 January and after 31 March

Hi,

You have an RP Forge monthly plan: {OLD_CREDITS} credits for {PRICE} a month. Two things are changing, and you don't need to do anything for either.

**1 January 2027: credits become a smaller unit.**
From 1 January, credits follow what each build really costs instead of one credit being one Standard build. Every credit you hold becomes {FACTOR} credits, and a Standard build costs {STD}, so you can build exactly what you could before.

Your plan keeps its terms until 31 March 2027:
- the same price, {PRICE} a month;
- {NEW_MONTHLY} credits a month, which is your {OLD_CREDITS} in the new unit;
- the same carry-over as today: unused credits carry over for one month, up to half your plan.

**After 31 March 2027: your plan becomes {PLAN}.**
The plan sizes you chose from are no longer sold. From its first renewal after 31 March 2027, your plan becomes {PLAN}: {PLAN_CREDITS} credits a month for {PLAN_PRICE}. That is the largest current plan that costs no more than you pay now, so your price does not go up. Unused credits then roll over once, up to one month's amount.

{PLAN_CREDITS} credits a month is fewer than the {NEW_MONTHLY} you get until then. If you'd rather have a bigger plan, or none, you can pick another plan or cancel in your account at any time, before or after the change: https://www.rpforge.co/dashboard#subscription

The month you have already paid for is never touched, and credits you bought in packs never expire.

If you have questions, reply to this email.

RP Forge

## Version B: a plan cheaper than Basic

**Subject:** Your RP Forge plan ends after 31 March unless you pick a new one

Hi,

You have an RP Forge monthly plan: {OLD_CREDITS} credits for {PRICE} a month. Two things are changing.

**1 January 2027: credits become a smaller unit.**
From 1 January, credits follow what each build really costs instead of one credit being one Standard build. Every credit you hold becomes {FACTOR} credits, and a Standard build costs {STD}, so you can build exactly what you could before.

Your plan keeps its terms until 31 March 2027: the same price, {NEW_MONTHLY} credits a month (your {OLD_CREDITS} in the new unit), and the same carry-over as today.

**After 31 March 2027: your plan ends.**
The plan sizes you chose from are no longer sold, and the smallest plan now, Basic at €9.99 a month, costs more than you pay. We won't raise your price without you choosing it. So at its first renewal after 31 March 2027 your plan ends instead of renewing: you keep its credits until the end of the month you paid for, and nothing more is charged.

If you want to keep a monthly plan, you can pick Basic, Pro or Max in your account at any time: https://www.rpforge.co/dashboard#subscription

Credits you bought in packs never expire and are not affected.

If you have questions, reply to this email.

RP Forge

# 2027 prices — notice drafts

**Drafts. Nothing here has been sent or posted.** Post only after `PRICES_2027_ENABLED` is on and Admin → Overview → 2027 prices says *Scheduled* ([2027-rollout.md](2027-rollout.md), step 5) — before that the server would not raise anything and the notice would be untrue.

Rules for every line about this:

- Say **pack credits** never expire. Monthly-plan credits do expire (they carry over once, up to half the plan), so a bare "credits never expire" is not true.
- Name **no new price** before 1 January. The site shows the new prices only once the server charges them; a post should not get ahead of it.
- No crossed-out prices and no "was €X, now €Y" anywhere, before or after (EU Omnibus: a "was" price must be the lowest of the last 30 days and is only for announcing a reduction — this is a rise).
- The date is **1 January 2027, 00:00 Bulgarian time (EET)**. West of Bulgaria that is still 31 December; where a channel is international, say the time zone.
- "What a script costs in credits does not change" is true as built (1 / 4 / 8). **Delete that line** if you decide to change RPForge 2.0's credit cost.

## 1. Christmas "last days" copy (28–31 December) — corrected

The Christmas notes (product brief, section 3b) plan "last days" wording from 28 December, and the posts say "Same prices on both credit packs, extra credits on top. All of December." and "Credits never expire". Two things are wrong for the last days once the 2027 prices are scheduled:

- "Same prices" next to "last days" reads as *prices stay as they are*. They do not: they go up the moment the bonus ends.
- "Credits never expire" must be "Pack credits never expire".

Use instead (with the 2027 flag on):

> **Last days of the Christmas bonus.** Until 31 December, 23:59 EET: Builder 50 + 5 credits, Starter 10 + 1. On 1 January credit prices go up. Pack credits you buy now never expire.

Short form (story / image text):

> Christmas bonus ends 31 Dec, 23:59 EET
> Builder 50 + 5 · Starter 10 + 1
> Prices go up on 1 January
> Pack credits never expire

If you decide **not** to raise prices (flag stays off), drop the price sentence and keep the rest:

> **Last days of the Christmas bonus.** Until 31 December, 23:59 EET: Builder 50 + 5 credits, Starter 10 + 1. Pack credits never expire.

Never write that prices "stay the same" after Christmas, in either case.

The site itself needs no change: its only Christmas line is "Christmas bonus on credit packs until December 31" (shown while the server says the bonus is live), and nothing on it says prices stay the same afterwards. The posts artifact ("RP Forge — Christmas 2026 posts") still carries "Credits never expire" on its images — change it to "Pack credits never expire" before reusing them.

## 2. Price notice

The line to build on: *"Prices go up on 1 January. Pack credits you buy before then keep working, they never expire."*

### Discord (announcement channel)

> **Prices go up on 1 January 2027**
>
> From 1 January, 00:00 Bulgarian time (EET), credit packs and new monthly plans cost more. We set the new prices from what generations cost us to run.
>
> What does not change:
> • Pack credits you have now, and any you buy before then, keep working. They never expire.
> • What a script costs in credits stays the same.
> • Already on a monthly plan? Your price stays as it is until 31 March 2027, and we will email you before it changes.
>
> Until 31 December, 23:59 EET, packs still come with the Christmas bonus: Builder 50 + 5 credits, Starter 10 + 1.
>
> https://www.rpforge.co/pricing

### X

Main post (no link, per the brief; 226 characters):

> RP Forge prices go up on 1 January.
>
> Pack credits you buy before then keep working. They never expire.
>
> Until 31 Dec, 23:59 EET, packs also come with the Christmas bonus: Builder 50 + 5 credits, Starter 10 + 1.
>
> #FiveM #QBCore

Reply:

> Current prices: https://www.rpforge.co/pricing
> On a monthly plan already? Your price stays as it is until 31 March 2027.

### Instagram

On the image:

> Prices go up on 1 January
> Pack credits bought before then never expire

Caption:

> Prices go up on 1 January.
>
> Pack credits you buy before then keep working, they never expire. And until 31 December, 23:59 EET, packs still come with the Christmas bonus: Builder 50 + 5 credits, Starter 10 + 1.
>
> If you already have a monthly plan, your price stays as it is until 31 March 2027.
>
> Link in bio.
>
> #fivem #fivemscripts #qbcore #esx #gtarp

### Email (Resend broadcast)

To: the contacts segment. A broadcast goes only to contacts who have not unsubscribed, and must carry Resend's unsubscribe link — this is an announcement, not an account notice. Plain text.

Subject: `RP Forge prices go up on 1 January`

> Hi,
>
> From 1 January 2027, 00:00 Bulgarian time, RP Forge credit packs and new monthly plans cost more. We set the new prices from what generations cost us to run.
>
> What does not change:
>
> - Pack credits you already have, and any you buy before 1 January, keep working. They never expire.
> - What a script costs in credits stays the same.
> - If you have a monthly plan, it keeps its current price until 31 March 2027. We will email you before that changes.
>
> Until 31 December, 23:59 Bulgarian time, packs also come with the Christmas bonus: Builder 50 + 5 credits, Starter 10 + 1.
>
> Today's prices: https://www.rpforge.co/pricing
>
> RP Forge
>
> Unsubscribe: {{{RESEND_UNSUBSCRIBE_URL}}}

## 3. Notice to existing subscribers (before their price changes)

Required before `backend/tools/move_subscribers_2027.py --apply` — the Terms promise it, and the tool asks for the day it was sent (`--notice-sent`, at least 30 days before). With the grace ending on 31 March 2027, send it by **1 March 2027** at the latest; the last week of February leaves room.

- To: every account with a live plan started before 1 January 2027 that will renew. This is a notice about their contract, so it goes to all of them, whatever their email preferences.
- The amounts come from the tool's dry run (subscription id, size, € old → € new). One email per subscriber; send them one by one or as a Resend batch with the three values filled in.

Subject: `Your RP Forge plan: new price from your first renewal after 31 March 2027`

> Hi,
>
> You have an RP Forge monthly plan: {credits} credits for {old_price} a month.
>
> New plans have cost more since 1 January 2027. Yours kept its price. From your first renewal after 31 March 2027 it will be {new_price} a month, for the same {credits} credits. Your renewal date does not change and nothing extra is charged before it.
>
> You do not need to do anything to keep the plan. If you would rather not continue at the new price, cancel it in your account before that renewal: https://www.rpforge.co/dashboard#subscription. The plan and its credits then last until the end of the month you have paid for. You can also change the plan's size there.
>
> Pack credits you hold are not affected and never expire.
>
> RP Forge

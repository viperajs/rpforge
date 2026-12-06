# Credits v2: every place that states the old pricing

Where the site, the emails, the tools and the project notes say "1 credit =
1 Standard build", "no subscription" or a fixed price per action, and what
happens to each under credits v2. Line numbers are as of this branch.

The rule this branch follows: **the old copy stays in the source** (a server
with the flag off still shows it) and the v2 copy has **no number of its own**:
every price and credit count comes from `GET /credits/packs`,
`GET /credits/prices` or `GET /models/tiers`. `tools/check_claims.py`
(`check_credits_v2`) fails on a price or credit count typed into the v2 page.

## Site: switched behind the flag

| Where | Old copy | Under v2 |
|---|---|---|
| `lib/i18n.tsx:53` `home.hero.note` (BG `:297`) | "1 free credit when you verify your email." | `signupNote(signup_credits)`: "N credits free when you verify your email: enough for one Standard build." |
| `pages/Home.tsx:285` CTA, `lib/i18n.tsx:64` `pricing.faq.trial.a` (BG `:307`) | "Start with one free credit"; "1 free credit … one Standard build, one single-file conversion or one small fix" | `freeStart(signup_credits)`; the v2 Pricing FAQ's own answer |
| `pages/Home.tsx` pricing section | Starter and Builder cards, "Pack credits never expire" | Basic / Pro / Max and Starter from the catalog; "Starter pack credits never expire. Monthly credits roll over once." |
| `components/home/Tools.tsx:35,47,53` | Converter "a single file 1 credit · a whole resource 4"; Design mode "Paid per edit"; Screenshot "No extra credits." | `toolPrices(actions)`: the table's rows, "up to" for metered ones; a screenshot build has its own price |
| `pages/Pricing.tsx` | Starter + Builder, the 20–500 slider, "Which model for which script" with 1 / 4 / 8 | `pages/PricingV2.tsx`: three plans, Starter, the "What actions cost" table, its own FAQ |
| `lib/seo.ts` `/pricing`, `lib/structuredData.ts` offers | Pack prices in the meta description; one Offer per pack | `pricingDescription(catalog)`; Starter plus three monthly offers (`billingDuration: P1M`) |
| `lib/landingPages.ts:611` converter CTA | "Verify your email for 1 free credit and convert a single file with it" | `landingCta(body, signup_credits)` |
| `lib/landingPages.ts:536` and the landing FAQs | Tier prices read from `/models/tiers` | unchanged code, new numbers |
| `lib/handling.ts` `TUNE_PRICE`, `HANDLING_FAQ` | "1 credit" from `HANDLING_CREDITS` | `tunePrice(prices.handling)`, `handlingFaq(n)`; the constant stays the v1 value `check_claims` compares |
| Composer, plan card, Design mode, Handling Tuner | The button names its price | plus "This will use ~N credits (balance: M)."; metered actions add "You pay for what the run really uses, never more than N." |
| `components/SubscriptionCard.tsx` | Slider to change the size, "up to half" carry-over | Plan picker by name, the legacy-plan note, the server's rollover figure |
| `pages/Legal.tsx` Terms: "RPForge Credits", "Monthly plans" | Packs never expire; plan credits carry over "up to half of that month's plan size" | `termsV2(…)`, Terms version `2027-01-01`, with the server's switch date and grace date |

## Site: reads the server already, nothing to change

- Tier prices in the composer, the model tooltips, the "≈ N generations" lines
  (`/models/tiers`, `generationsText`).
- The not-enough-credits dialog (`upgrade.needs`: "This costs {required}").
- Fix my script's size brackets and the Converter's price (`/models/tiers`).
- `lib/i18n.tsx:158` `upgrade.noExpiry` "Pack credits never expire": still true.

## Site: left as it is (decide)

- `lib/antiFarming.ts:7,67,70` and `backend/main.py:133` `BONUS_WITHHELD_MESSAGE`:
  "The free credit was already claimed from this network or device." Singular;
  under v2 the bonus is several credits. The two sides are held equal by a
  test, so it is one edit in both when you want it.
- `lib/i18n.tsx:167,170` `dash.stat.costValue` "1–8 credits / gen" and
  `dash.balance.note` "Standard: 1 credit · Advanced: 4 credits · RPForge 2.0:
  8 credits": no component renders them (BG copies `:406,:408`). Delete, or
  leave for the returning BG dictionary.
- The BG dictionary as a whole still states v1 (the UI is English-only since
  the 2026-10 redesign).
- Admin copy: `components/admin/UserReview.tsx` "free credit", `Overview.tsx:350`
  "€0.30 per credit" (the v1 cost alerts; Admin → Credits is the v2 view).

## Emails

| Where | Old copy | Under v2 |
|---|---|---|
| `lifecycle_emails.py:378-383` `credits_out`, `leads.py:415-420` pricing email | "Credit packs: 10 credits for €4.99, 50 for €19.99 … Monthly plan: from 20 credits … A script costs 1 credit on Standard, 4 on Advanced and 8 on RPForge 2.0." | The same sentences from `pricing` facts at send time: Starter alone, plans from Basic, the tiers' v2 prices |
| `lifecycle_emails.py:352` `plan_expiring`, `leads.py` plan line | "at most half of your N-credit plan"; "Unused credits carry over for one month, up to half the plan." | v2 plans: "credits carry over once, up to one month's amount"; plans from before keep "half" until the grace date |
| `lifecycle_emails.py:420-423` `inactive` | "(1 credit on Standard) … (1 credit for a single file on Standard, 4 for a whole resource)" | The v2 build price and `convert_text`, the converter's quote by size |
| `main.py:1509` verification page | "N free credit(s) added to your balance." | Plural already follows the number |
| Verification email (`email_sender.py:66`) | "Confirm your email address to activate your credits" | no number, unchanged |

## Tools and tests

- `tools/check_claims.py`: `check_free_claims` ("N free credits" = `SIGNUP_FREE_CREDITS`),
  `check_tier_costs` (1 / 4 / 8), `check_pack_prices` (€ prices in Home / Pricing),
  `check_subscription_claims` ("no subscription", unqualified "credits never
  expire", Studio), `check_handling_price`. All of them guard the copy a server
  with the flag off shows and stay as they are. New: `check_credits_v2`.
- `backend/main.py:124` `SIGNUP_FREE_CREDITS = 1`, `model_tiers.py:88-90` tier
  credits 1 / 4 / 8, `:376-377` Design mode 1 / 2, `:488` `HANDLING_CREDITS = 1`,
  `FIX_TIERS` 1 / 2 / 4 / 6: the v1 values. Under v2 `credits_v2.py` prices
  every one of them from the basis; the constants are what "1 old credit" means.
- `backend/pricing.py:53` `COST_FLOOR_PER_CREDIT = 0.30` and the v1 floor tests
  (`test_pricing.py`, `test_black_friday.py`, `test_christmas.py`,
  `test_subscriptions.py`): unchanged; the v2 floors are in `test_credits_v2.py`.
- `admin_metrics.COST_ALERTS` (Standard over €0.30 per credit, RPForge 2.0 over
  €1.20 per generation): v1 thresholds. Admin → Credits compares credits
  charged with real cost per action instead.

## Project notes (not changed by the flag; update when v2 ships)

- `CLAUDE.md`: line 10 ("Standard … 1 credit (must stay 1)", "Advanced … 4
  credits", "8 credits", `FIX_TIERS` 1 / 2 / 4 / 6, "Screenshot → script costs
  no extra credits"), line 64 (converter tiering as a price), line 71 (Design
  mode 1 and 2 credits), line 75 (the slider's €0.35 / €0.32 / €0.31), line 85
  (`SIGNUP_FREE_CREDITS = 1`), line 112 (the credit system, Starter and Builder
  prices, the floor), line 145 (`check_claims` rules). This branch adds a
  "Credits v2" section and leaves those as the v1 description. `main` also
  describes the 2027 prices there (`PRICES_2027*`): the other way to change
  prices on 1 January, in the old unit.
- `README.md:18,25,28,40-41`: tiers 1 / 4 / 8, converter and Design mode
  prices, "10 credits for €4.99, 50 for €19.99", the 20–500 plan.
- `DEPLOY.md:178`: "Advanced 4, RPForge 2.0 8 … a convert held 1 credit".
- `docs/ai-overview.md:251-256,567-577`: per-endpoint credit costs and the fix
  price rows.
- `docs/superpowers/specs/*` and `plans/*` (subscriptions, Fix my script, UI
  preview, Handling Tuner, abuse guard): dated design records, left as written.
- `~/Desktop/rpforgemarketing` (the marketing vault, outside the repo): the
  offer files and `CLAIMS-AUDIT.md` state the pack prices and "1 credit";
  not touched from this branch.
- Scheduled or pinned posts on Discord, X and Instagram that quote "1 credit"
  or the Builder pack: yours to check by hand.

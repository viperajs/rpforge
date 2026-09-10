# Delivery resource audit

Original attachment copied into original/ without source corrections. Assessment:
5/10 production readiness; useful starting point, not ready for an untrusted server.
No paid model calls, no live multiplayer exploitation, no real SQL database or
payment system used in the tests.

## Verification

- All four Lua files passed luac -p (Lua 5.5 parser; not FiveM runtime).
- Original browser JS passed node --check.
- test_server.lua: 8 pass / 4 fail using an isolated QBCore/OneSync/MySQL mock.
- test_ui.cjs: 8 pass / 0 fail using original JS and a small DOM/frame mock.
- In-app browser: original HUD rendered 0/3, 1/3, 3/3, $1100, depot return state;
  cancellation hid the panel. The preview mocks the NUI-ready callback only.
- No full FiveM client/native, vehicle key/fuel, MySQL or multiplayer integration test.

## Findings

1. HIGH: server/main.lua registers QBCore:Server:OnPlayerUnload as a network event
   and trusts its src argument. Simulated player 1 successfully removed player 2's
   shift/van. Use the server-only lifecycle event and validate identity; do not expose
   arbitrary target cleanup to clients. See https://docs.fivem.net/docs/developers/server-security/.
2. MEDIUM: begin/completeDelivery do not check whether the player is on foot.
   Modified clients can request progression from inside the assigned van. The
   server checks location and elapsed time, not all conditions enforced by the UI.
3. MEDIUM: startShift yields while spawning, but does not revalidate player/session
   after the yield. Disconnect during spawn was simulated; a van and stale shift
   were created after the cleanup event had already run.
4. MEDIUM: returnVehicle deletes the van and shift before AddMoney. When mocked
   AddMoney returned false, the player received nothing and could not retry/recover
   the completed shift. No durable compensation record is created.
5. SPEC: adds oxmysql, sql/install.sql and lifetime stats against the original prompt's
   explicit no-SQL/no-database requirement. Config adds a completion bonus too.
6. DOCS: generated README uses create_a_complete_fivem_qbcore_delivery_ while its
   notes require audit_delivery_job. Unify folder and ensure command.

Successful checks include full route/payout once, distinct locations, duplicate
shift prevention, rejecting no-begin/early/distant completion, cancellation and
normal disconnect cleanup. These do not prove security against all possible inputs.

## Unit economics

Public /credits/packs checked: Starter EUR5/10, Builder EUR18/50, Studio EUR48/150.
Six paid credits allocate EUR3.00 / EUR2.16 / EUR1.92 of revenue respectively.
Illustrative Stripe BG standard EEA-card fee: 1.5% + EUR0.25 per PACK purchase;
allocate fee proportionally to 6 credits, not a fresh fixed fee per generation.
Source: https://stripe.com/en-bg/pricing . Custom/non-EEA cards may cost more.

| Pack | Revenue / 6 credits | Allocated card fee | Contribution if API EUR0.72 | If API EUR0.0072 |
| --- | ---: | ---: | ---: | ---: |
| Starter | 3.00 | 0.1950 | 2.0850 | 2.7978 |
| Builder | 2.16 | 0.0624 | 1.3776 | 2.0904 |
| Studio | 1.92 | 0.0388 | 1.1612 | 1.8740 |

Contribution is before VAT/tax treatment, hosting, refunds, promotional credits,
foreign-exchange costs and previous failed API calls. It is not net business profit.
With EUR0.72 API cost, contribution/revenue margins are 69.50%, 63.78%, 60.48%.
Free/admin-issued credits create no sales revenue; their generation is an expense.
The user's phrase '0.72 euro cents' is ambiguous: EUR0.72 is 72 euro cents, while
literally 0.72 euro cents is EUR0.0072, hence both calculations above.

Run from this directory: lua test_server.lua; node test_ui.cjs.
Preview: python3 -m http.server 5513 --bind 127.0.0.1, open http://127.0.0.1:5513.

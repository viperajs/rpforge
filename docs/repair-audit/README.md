# Repair station audit

Original attachment preserved under original/; no source corrections applied.

## Executed checks

- Four Lua files: luac -p passed (local Lua parser, not FiveM runtime).
- node --check original/html/script.js: FAILED at line 195, missing ')' after
  argument list. The keydown callback contains an extra closing brace and no
  Escape condition. JS cannot execute: no ready callback, menu or progress.
- lua test_server.lua: 15 passed / 3 failed in isolated QBCore/entity mocks.
- lua test_client.lua: ready replies once, but fails to restore an open menu.
- Current validate_script_files returns [] on this exact resource despite the
  JS syntax error. Its completeness scan is not a JavaScript syntax parser.

## Findings

1. BLOCKER: invalid JavaScript stops all NUI behavior. Lua may capture focus when
   E opens the menu, while the hidden panel never opens and close callbacks fail.
2. Affordability uses cash + bank, but payment takes the entire amount from one
   account. Cash 300/bank 300 admits repair then fails. Choose one-account payment
   consistently in both checks, or implement a safe split with compensation.
3. Server checks eligibility only at start/completion. A modified client can leave
   and return during progress; even the cleanup sweep ignores this. Honest clients
   cancel locally, but that does not enforce the server-side requirement.
4. Completion has no upper time bound. A request after Duration + 15000 is accepted
   before the periodic cleanup sweep. Add an explicit expiry check in completion.
5. NUI-ready sends config but not open when menuOpen is already true, leaving a
   reloaded/late UI hidden despite captured focus. Restore visibility and progress.

Passes include correct repair/wash amounts, duplicate-charge rejection, passenger,
insufficient-total-funds, early/remote/changed-vehicle completion, cancellation,
disconnect/source reuse, resource stop, failed RemoveMoney, cross-player cancel,
non-network lifecycle hooks and abandoned-operation cleanup.

No real FiveM, network ownership, vehicle effects or live QBCore integration was
executed. No paid model request or database mutation was used. Static validators
are not a security/runtime certification. The original UI cannot be demonstrated
functionally until the syntax error is corrected.

## Cost illustration

Assuming EUR0.85 API cost and 6 PAID credits, previously checked pack prices give
revenue EUR3.00 / EUR2.16 / EUR1.92 (Starter/Builder/Studio). Revenue minus API only:
EUR2.15 / EUR1.31 / EUR1.07, before processing fees, tax, hosting, promotional
credits, refunds and prior failed calls. Free/admin credits yield no sales revenue.

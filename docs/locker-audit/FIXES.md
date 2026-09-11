# Locker corrections

Original attachment remains under original/. Installable corrected resource is
rp_personal_locker/ (also rp_personal_locker_fixed.zip).

- Declare/validate local UI mode; reject inherited object property names.
- Correct expired/refused request mode transitions.
- Bind asynchronous responses to panel lifetime; discard replies after close/reopen.
- Enable JavaScript strict mode.
- Declare dependency /onesync instead of custom onesync metadata.
- Clean the truncated README heading. No SQL or new persistence.

Verification: 7 UI initialization/mode checks plus 5 response/keyboard tests pass
in a Node VM DOM mock. node --check passes, all four Lua files pass luac -p.
These are not the 87/41 checks quoted in the supplied third-party report.
Server logic is unchanged and no real FiveM/QBCore session was run.

Run from this directory:
node test_ui.cjs rp_personal_locker
node test_responses.cjs

OneSync reference: https://docs.fivem.net/docs/scripting-reference/resource-manifest/#runtime-constraints

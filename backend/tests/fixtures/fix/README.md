Fixtures for Fix my script (backend/fix_input.py, fix_edits.py, ai_generator.stream_fix_script).

- `qb-broken-shop/` — a small QBCore resource with two real bugs: `client.lua`
  doesn't compile (an `if` block is never closed, Lua 5.4: `client.lua:16:
  unexpected symbol near ')'`) and `server.lua` asks qb-core for an export
  that doesn't exist (`GetCoreObjects`).
- `qb-broken-shop.console.txt` — what FXServer prints for it.

Used by tests/test_fix_chat.py and by the live check
tests/manual_verify_fix_and_image.py.

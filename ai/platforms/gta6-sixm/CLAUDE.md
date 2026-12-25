# GTA VI (SixM) - read this before touching anything here

This folder is the only source for GTA VI generation. FiveM knowledge does not apply:
no fxmanifest.lua, no natives, no client scripts, no SQL, no ESX/QBCore/Qbox.

| File | What it is | Edit by hand? |
|---|---|---|
| `system.md` | The build prompt | Yes |
| `planner.md` | The free Plan step's prompt | Yes |
| `api_index.md` | Every `msix.*` function on one line each | No: `backend/tools/sync_sixm.py` |
| `source/api/*.json` | SixM's own API catalogue, unchanged | No: same tool |
| `source/SOURCE.json`, `source/LICENSE` | Which commit it came from, its licence | No |

- Never copy text, code or API names from here into the FiveM prompts, and never the other
  way round. The SixM licence allows this material only for things that work with SixM.
- A new SixM version: clone PlaySixM/sdk and PlaySixM/docs, run
  `python3 backend/tools/sync_sixm.py <folder>`, read the added/removed list, then run
  `backend/tests/test_platforms.py` and `backend/tests/test_sixm_check.py`.
- The site never says RP Forge is SixM, or made or endorsed by SixM, Rockstar or Take-Two.
  Allowed wording: "for SixM", "works with SixM".

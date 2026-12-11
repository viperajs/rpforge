# Design variety — contact sheets (2026-12-11)

Written by `backend/tools/render_ui_kit_gallery.py <dir> --sheets <png dir>` (Playwright's
Chromium, every page at 1920×1080 scaled down), then reduced to 256 colours for the repo.
Spec: `docs/handoff/design-variety.md`, section 9.

| Sheet | What it shows |
| --- | --- |
| `hud.png` | every HUD layout (badges, bars, rings, pills, strip, arc, bare) in all 18 themes, each with its speedometer |
| `panel.png` | every menu layout (grid, catalog, list, drawer, sheet, showcase, compact, dashboard, dialog) in all 18 themes |
| `app.png` | every tablet layout (sidebar, tabs, dock, window, mdt) in all 18 themes |
| `accents.png` | each theme's own colour, then every accent it allows (LUXURY allows none) |
| `states.png` | per theme: selected, locked, loading, empty, error, disabled; hover, pressed and keyboard focus |
| `resolutions.png` | seven pages at 1280×720, 1920×1080, 2560×1080 and 3440×1440 |

396 pages; the tool also measures every page at the four sizes for any element off the screen
and any text wider than its box: 0.

## Review pass 1 (all sheets)

- DEPARTMENT read as NEON at sheet size (navy panels under a blue gradient head). Now steel-grey
  panels under a flat navy head, square corners.
- RUSTIC read as LUXURY (dark, gold, serif capitals). Now stitched leather: a dashed brass seam
  inside each panel, headings in title case.
- PAPER read as MEDIC (both light with a red accent). PAPER's own colour is navy ink now; red is
  one of its accents.
- On the light themes (PAPER, MEDIC, BRUTAL) the bare HUD and the digital speedometer, which sit
  straight on the game with no card, drew dark ink on the game. They draw white there now.

## Review pass 2 (all sheets again, then the states page per theme)

- The loading spinner of a default (not primary) button was drawn in the accent's text colour and
  vanished on light and TACTICAL buttons. It uses the button's own text colour now.
- The focus row showed no ring: the gallery focused another element before tabbing (a tool bug,
  not the kit). Fixed in the tool; every theme's focus ring shows.
- The accent strips of themes with ten accents were squeezed into one row; they wrap now.

No look was cut: after pass 1 every theme was told apart from its nearest neighbour at sheet size,
and the states page shows every state drawn in all 18.

## Live builds (2026-12-11, Standard, real plan → build through the chat routes)

The "before" builds come from main, built by the same script with the same ideas. Every screenshot is the delivered page at 1920×1080, played with the messages its own Lua sends. A shop page opens through a server event, so it was played with that event's payload, filled from the build's own `config.lua`. The limits are the 2026-12-03 figures: $0.063 / $0.106 / $0.173. A build that went over its limit was built once more, and both runs are listed.

| Idea | Before (main) | After (this branch) |
| --- | --- | --- |
| QBCore HUD | NEON ESPORTS (kit 1) — $0.0709 over, cold cache / $0.0500 | CLEAN MINIMAL + CYAN · PILLS, digital speedometer — $0.0831 over, cold cache write / $0.0550 |
| QBCore HUD, second run on the same account | — | NEON · BARS, linear speedometer — $0.0631 (over by $0.0001) / $0.0535 |
| QBCore 24/7 shop | CLEAN MINIMAL — $0.1078 over / $0.0932 | CLEAN MINIMAL + CYAN · CARD GRID — $0.1068 (over by $0.0008, cold cache write) / $0.0822 |
| Try another look on that shop | — | FROST · COMPACT MENU, 2 credits, $0.0568; Lua unchanged and the message/callback contract kept |
| ESX garage | CLEAN MINIMAL — $0.2266 over / $0.1819 over | LUXURY · LIST + DETAIL — $0.1407, no correction retry |

![before HUD](live/before-hud.jpg) ![after HUD round 1](live/after-hud-round1.jpg) ![after HUD round 2](live/after-hud-round2.jpg)
![before shop](live/before-shop.jpg) ![after shop](live/after-shop.jpg) ![another look](live/after-shop-another-look.jpg)
![before garage](live/before-garage.jpg) ![after garage](live/after-garage.jpg)

The shop failed twice on this branch before the run above, and neither failure came from the kit:

- **Run 1.** LUXURY · CATALOG was not delivered and nothing was charged ($0.2729). Its security stage was still failing after the correction retry: "grants money/items after a Remove call without checking the removal's return value".
- **Run 2.** CLEAN MINIMAL + CYAN · CARD GRID was delivered after a retry ($0.2335). The finding behind that retry is a verifier false positive: the price comes from Config inside a local helper, `parseCart(cart)`, which returns `(lines, total)`. Fixing it touches the verification pipeline, so it belongs on a separate branch. The run was built once more for the comparison: all stages passed with no retry, $0.1138.

The owner chose to continue within the $3 limit, so the second runs of the shop and the garage were not done. Second-run variety is shown live on the HUD and covered by `test_ui_kit` and `test_chat`.

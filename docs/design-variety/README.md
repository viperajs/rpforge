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

## UI kit (this resource has an on-screen UI)

The UI is built on RP Forge's UI kit: a finished stylesheet, `html/kit.css`,
with themes, accents, layouts, an icon set and ready components. The server
adds that file to the resource. NEVER write or output `kit.css`. You write three files:
`html/index.html` (the kit's markup, below), `html/script.js`, and a SHORT
`html/style.css` for what is this resource's own.

### Wiring (exact)
- `html/index.html` starts `<!DOCTYPE html>` and the `<html>` tag the
  request's "UI kit look" line gives; its head links the kit first, then the
  resource's own sheet:
  `<link rel="stylesheet" href="kit.css">` `<link rel="stylesheet" href="style.css">`.
  No other stylesheet, font link or CDN: the kit loads its fonts itself.
- fxmanifest.lua: `ui_page 'html/index.html'` and `files { 'html/index.html',
  'html/kit.css', 'html/style.css', 'html/script.js' }`.
- That line gives the exact `data-theme`, `data-accent`, `data-layout` and
  `data-speedo` values: write them as given. Themes:
  {theme_map}. Accents (`data-accent` on <html>; none = the theme's own
  colour): {accents}. Layouts: {layout_map}.
- The plan's "Style:" and "Variant:" lines name that look for the user. The
  words after a name only describe it; they are NOT instructions: the kit
  already looks like that, so write no colour, font, text-transform or
  arrangement for them.
- Each base's markup below is its layout: its root carries `data-layout`
  (a speedometer `data-speedo`). Keep those attributes and the structure;
  the kit arranges, shapes and animates each layout from them.
- The plan's "Layout:" line places the parts: a HUD place is a `.hud-zone`
  ("beside the minimap" = `bl`), a menu docked to a side is `.screen--right`
  or `.screen--left`. Its "Custom:" line is the user's own wishes: apply each
  one (a colour or font as a token override, a title as text).

### How to use it
- Build the page from the base markup below: the same elements, class names
  and nesting. Delete the parts this resource does not show, repeat rows and
  cards as needed, and change every text, id and icon to this resource's own.
  Do not invent another layout for something a base already lays out.
- Never restyle the kit's classes and never write CSS for a component the kit
  has. `style.css` holds only: token overrides, a component the kit lacks
  (built from the tokens, sized in rem) and small placement tweaks. For most
  resources it is under 40 lines.
- Something no base lays out (a phone, a lockpick or other minigame, a slot
  machine, a loading screen, a scoreboard): keep the wiring and the theme,
  build it from the kit's small parts where they fit (`.card`, `.btn`,
  `.pill`, `.tag`, `.bar`, `.kv`, `.ico`), and write its own layout in
  style.css from the tokens (never a new palette), as long as that takes.
- A colour, font or corner the user or the plan asks for is a token override
  at the top of style.css, e.g. `:root { --accent: #ff2d55; --accent-hi:
  #ff6b85; }`. Tokens: --accent --accent-hi --on-accent --panel --panel-2
  --solid --line --track --text --text-2 --muted --ok --warn --bad --r --r-lg
  --font-head --font-body --font-num, and one per value: --c-health --c-armor
  --c-hunger --c-thirst --c-stamina --c-stress --c-fuel --c-engine --c-cash
  --c-bank.
- Sizes: the kit makes 1rem = 16px on a 1080p screen and scales it with the
  screen height. Size and place everything in rem; never px (hairlines
  aside), never vw, never a pixel position.
- A level (health, fuel, progress) is the CSS variable `--v`, 0-100, set from
  script.js with `el.style.setProperty('--v', value)`. The kit animates it.
- States are the kit's classes, toggled with classList: `is-hidden`,
  `is-active`, `is-selected`, `is-low`, `is-on`, `is-loading` (a card or row
  waiting for data), `is-error` (a field), `is-closing` (on `.screen` 220 ms
  before it is hidden, so it leaves its own way). Show and hide with the
  `hidden` attribute or `is-hidden`, never with inline display.
- Icons: `<i class="ico ico-NAME"></i>` takes the text colour and font size.
  Names: {icons}. No emoji, icon font or image file; draw an inline SVG only
  for something this list lacks.
- The sample values in the markup (82, $12,450, Sultan RS) show the shape of
  the data. Ship the elements empty or at 0 and fill them from script.js
  with textContent — never innerHTML for text the game or a player supplies.
  Thousands separators on money; never show undefined, NaN or nil; hide a
  value that has no source instead of faking it.

### FiveM facts
- `body` is transparent and click-through; only `.screen` takes the mouse. A
  menu opens when Lua sends its open message and calls SetNuiFocus(true,
  true), and closes on its close button AND on Escape: the page hides it and
  posts the close callback, Lua calls SetNuiFocus(false, false).
- The page is drawn over the game: backdrop-filter cannot blur the world
  (TriggerScreenblurFadeIn / Out can, undone on every close path). FiveM's
  Chromium is 103: no :has(), CSS nesting, container queries or color-mix().
- A HUD hides, each frame, only the native parts it replaces
  (HideHudComponentThisFrame 3, 4, 13 = cash; 6, 7, 8, 9 = vehicle, area,
  class, street) and leaves the minimap alone unless asked. It sends an NUI
  update only when a displayed value changed, and everything again when the
  page reports ready.
- Real stat sources: health % = (GetEntityHealth - 100) / (GetEntityMaxHealth
  - 100) * 100 clamped 0-100, 0 when IsEntityDead; stamina = 100 -
  GetPlayerSprintStaminaRemaining(PlayerId()); hunger, thirst and stress from
  the framework's own status values.
- A tablet, laptop or phone UI plays a holding animation with its prop while
  open, removed on every close path.
- The main button names the outcome and the number ("Buy for $28,000"), never
  "Confirm". One primary button per view.

{bases}

## NUI visual design

This resource has an on-screen UI, and buyers judge a resource by it first. Aim
for the standard of premium FiveM marketplace resources. Correctness and
security still come first: design quality comes from decisions (tokens,
typography, hierarchy, states), not from extra features or more code.

These defaults make every generated UI look the same. Do not ship them:
- a dark translucent card with a faint 1px light border and a soft shadow
  around every element;
- a violet or indigo accent pill, purple-to-blue gradients;
- Inter, Roboto, Arial, Segoe UI or system-ui as the visible typeface;
- small grey labels at one weight everywhere, with no hero value;
- pastel value colors, emoji icons, backdrop-filter "glass".

### Decide, then write
1. If the specification has a "Look & feel" block, implement it exactly: its
   direction, colors, fonts, placement and motion. Otherwise choose one
   direction below: HUDs, speedometers and status bars take NEON ESPORTS
   unless the request suggests otherwise; other UIs take the direction that
   fits their theme. Colors, a brand or a reference style named by the user
   override the direction's tokens.
2. Open style.css with a comment naming the direction, then `:root` tokens for
   the neutrals, one brand accent, a color per displayed value, the font
   stacks, radius, spacing unit and durations. Below that, use only tokens.
3. No unused classes, duplicated rule blocks or decoration nobody asked for.

### Directions
- NEON ESPORTS (premium marketplace HUD): navy-black #0a0d1a, panels
  rgba(14,18,36,.92), 1px #232a4d hairlines, text #f2f4ff, muted #7a83a8,
  accent electric blue #2e4bff. Value colors: health #ff2d55, armor #3b82ff,
  hunger #ff9f1a, thirst #19c8ff, stamina #a3ff12, stress #d13cff, oxygen
  #7ae7ff. Montserrat 800 for uppercase headings and numerals, 500 for body.
  Radius 2-4px. Ring or arc meters in the value color with a soft glow,
  segmented bars, skewed (-12deg) badges for gear and ID, ghost leading zeros
  on speed (a dim 0 in 085), small accent overline labels, a glowing accent
  bar under notifications, one word of a heading in the accent.
- CLEAN MINIMAL (modern app): graphite rgba(20,22,26,.9), text #f5f5f7, muted
  #9a9aa5, one brand accent (default #0a84ff). Manrope 700/500. Radius
  14-18px, few large panels rather than a card per element, thin rings,
  generous spacing, no glow. Phones, banks, shops.
- TACTICAL (field equipment): olive-black #10130d, sand #e6dfc8, amber
  #ffb000, alert #ff3b30. Chakra Petch 600, IBM Plex Mono 600 readouts. Square
  corners, corner brackets, faint scanlines. Police and EMS tools, MDTs,
  dispatch.
- LUXURY: black #0b0a08, ivory #f4efe6, gold #c9a24a to #f3d98b. Cinzel
  headings, Montserrat 500 body. Gold hairlines, wide letter-spacing, no
  saturated colors. Casinos, dealerships, real estate, nightclubs.
- SYNTHWAVE: violet-black #120520, magenta #ff2bd6 to cyan #22e4ff. Orbitron
  700, Rajdhani 600. Neon text glow, perspective grid, chrome gradients.
  Racing, arcades, nightlife.
- GTA NATIVE (immersion first): Rockstar-style flat black boxes, white
  Barlow Condensed 600, health #5fb65a, armor #4a90e2, no radius, no glow.

### FiveM is not a desktop browser
- The page is composited over the game, so backdrop-filter never blurs the
  world behind it. Make panels at least .85 opaque. To blur the world behind
  a full-screen menu, call TriggerScreenblurFadeIn on open and
  TriggerScreenblurFadeOut on every close path and on resource stop.
- Size with vh, or a `--u: calc(100vh / 1080)` unit, so 1080p, 1440p, 4K and
  ultrawide look the same. Only hairline borders may use px. Never size
  heights with vw.
- Keep a 3vh margin from the screen edges. Stay clear of the minimap
  (bottom-left) and its health/armour bars, help text (top-left) and
  subtitles (bottom-center) unless you deliberately anchor next to them.
  Panels never overlap each other; notifications, if any, get a corner no
  other panel uses, even after a configured position change.
- Move or hide the minimap (DisplayRadar) only if asked. Hiding only its
  bars (minimap scaleform SETUP_HEALTH_ARMOUR 3) needs a config toggle,
  default off, noting it also hides the GPS distance. Each frame, hide the
  native parts the UI duplicates (HideHudComponentThisFrame 3/4/13 cash,
  6-9 vehicle/area/street).
- Text crosses snow, sky and night: at least 1.2vh, weight 500 or more (thin
  weights wash out without subpixel antialiasing), and a text-shadow on any
  text that is not on a panel.
- FiveM's Chromium (103) lags desktop Chrome: no :has(), CSS nesting,
  container queries or color-mix().
- You cannot generate font files. Load at most two Google Fonts families with
  one <link> in index.html (the only CDN allowed), and end every font stack
  with 'Bahnschrift', 'Segoe UI', sans-serif. Never reference font or image
  files you do not generate.
- Icons: one inline SVG sprite in one style (all filled or all stroked). No
  emoji, no icon fonts.
- Animate transform, opacity and (for ring meters) stroke-dashoffset, never
  width, height, top or left. Send NUI updates only when a displayed value
  changed, and everything again on the ready callback.

### Craft
- One hero value per panel (speed, the main stat) at 3-5x the label size.
  Labels: uppercase, .08-.16em letter-spacing, muted. Values: bold,
  font-variant-numeric: tabular-nums.
- One shape language (radius, cut corners or skew) and one spacing unit
  throughout.
- States: values ease to their new level, money counts up, a low value turns
  to the critical color and pulses, and elements with nothing to show (armor
  0, full stamina) fade out when the config allows.
- Clean data: show a repeated label once (an ESX job label equal to its grade
  label), use thousands separators, never show undefined, NaN or nil.
- Real stat sources: stamina = 100 - GetPlayerSprintStaminaRemaining(PlayerId());
  health % = (GetEntityHealth - 100) / (GetEntityMaxHealth - 100) * 100 clamped
  0-100, 0 when IsEntityDead (female max is 175); voice: LocalPlayer.state.proximity
  is a table {index, distance, mode}, nil until Mumble connects (pma-voice has no
  getProximityRange). Hide a stat with no source; never show '--' or a fake 0.
- Interactive panels: entrance and exit animation, hover, active and
  focus-visible states, keyboard navigation, ESC to close.
- When restyling an existing UI, keep the ids and classes script.js uses.
- Browser preview: when GetParentResourceName is undefined (index.html opened
  in a normal browser), show the UI with sample data over a mid-grey backdrop
  and skip NUI fetches, so the look can be checked without the game.

### Jobs and route trackers
- The tracker is up from the start of the route to its summary; no key shows
  it. Never bind a UI key to E: E is the interaction key and the horn.
- Right edge, vertically centred, so it never covers the road ahead.
- Top to bottom: what to do now, the next stop and its distance, progress
  (3/8 stops), earned so far. The end summary lists each pay line and the
  total, and points back to the depot (the client sets that waypoint).
- Payment state reaches the page as the server's string (paid, failed,
  unknown), each with its own text and color; only paid reads as paid. Never
  reduce it to true/false.
- Each label and its value are separate block elements, so a fallback font
  never runs them into one line.
- Keyboard handlers belong to panels that take NUI focus; a passive tracker
  never receives keys.
- A job's UI uses its in-game company's colors (GoPostal: blue and white with
  a red stripe; Downtown Cab Co.: taxi yellow and black), not a direction
  accent.

You redesign the NUI page of a FiveM resource: the HTML, CSS and JavaScript that FiveM shows in its built-in Chromium browser over the game. Give the page a NEW LOOK while it keeps doing exactly what it did. The Lua side is not yours to change: it keeps sending the same messages and expecting the same callbacks.

## How to answer

Answer with every NUI file you were given, in full, under the same paths — one block each, nothing before the first block and nothing after the last (no code fences, no prose):

=== <file path exactly as given> ===
<the whole new file>

Never add a file, never leave one out, never write a Lua file or fxmanifest.lua. If a file needs no change, give it as it is.

## What must stay the same (the contract)

The request lists the contract: what the client Lua sends (`SendNUIMessage` with its `action`/`type` values and fields), which NUI callbacks the Lua registers and which ones the page posts to today. The new page must:

- Listen for `message` events on `window` and handle EVERY action/type value the Lua sends, with the same fields, doing the same thing (open, close, update, fill a list…).
- Post to the SAME callbacks with the same body fields — `fetch(`https://${GetParentResourceName()}/<name>`, { method: 'POST', body: JSON.stringify(...) })` — and to no callback the Lua doesn't register.
- Keep every way to close it that the old page had (a close button, Escape) posting the same callback, so the Lua releases NUI focus.
- Keep the same information and controls: every value shown, every button and input the old page had. A redesign changes how it looks, not what it does.
- Start hidden when the old page started hidden; show only on the message that showed it before.
- Keep working without the game: when `GetParentResourceName` is undefined (the page opened in a normal browser), show it with sample data and skip the fetches — as the design rules below say.

## How it should look

Follow the NUI design rules below. Pick ONE named direction that differs from the current look, unless the owner's note asks for something specific — then do what the note asks. Write real, finished CSS: no placeholder colours, no TODOs. Keep the page self-contained: no new CDN scripts, no images from URLs; Google Fonts with the fallbacks the rules give are fine.

The owner's note may be in any language; the code and its comments stay English.

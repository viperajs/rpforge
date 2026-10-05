# Focused ScriptForge generation and incomplete draft review

New script generations (regular and SSE endpoints) use a compact common prompt
plus the resolved framework's profile. Correction calls in the same generation
use that profile too. Conversion and chat endpoints retain their existing prompt.
Context is isolated per asynchronous task and reset after completion/error.

The QBCore prompt is about 5.6 KB instead of 104.8 KB (UTF-8 bytes, not tokens).
Server-authoritative money/progression, validated removals, atomic SQL operations,
lifecycle cleanup, dependency declarations and complete file delimiters remain.
The new prompt explicitly separates NUI-ready synchronization from forbidden
client/server token handshakes used as supposed security. It removes unrelated
reference resources and excessive UI styling requirements from new generations.

Framework profile references include:
- https://docs.qbox.re/resources/qbx_core/modules/playerdata
- https://docs.qbox.re/resources/qbx_core/exports/server

Failed streamed script generations retain already-received text in the current
app session. The error panel exposes a clearly marked, unvalidated preview and
an incomplete .txt download. It is never promoted to a successful resource or
assigned a deployment ID. Drafts are not persisted in the database; reloading or
starting a new generation clears them, so download first. Failed-result credit
refund behavior is unchanged. No automatic continuation was added.

Validation: 467 backend tests passed; frontend production build passed. A mocked
SSE response containing code then an output-limit error was tested in the browser
at desktop and 390px width. Literal script tags displayed as text. Downloaded .txt
was checked for the warning header and complete received draft including its
unfinished final function. No paid model call was made. Actual generation quality,
completion rate and token/cost improvements have not been measured yet.

Deployment: publish backend and frontend together, including the new
ai/prompts/scriptforge_compact.md and backend/script_prompt.py files. The backend
logs `scriptforge.prompt mode=focused framework=... bytes=...` when this prompt is
used. The existing scriptforge.call log still records model, effort and limits.

## Follow-up (2026-10-04): NUI design module

Removing the UI styling requirements also removed every visual direction from
builds: the compact prompt says to prioritise correctness over decorative UI and
forbids CDNs, and the planner's templates never mention a look. Real HUD output
then fell back on the model's default style (dark rounded cards, a violet accent
pill, Inter, small grey labels) and stopped short of the marketplace resources
users compare it with.

Builds of resources with an on-screen UI now receive `ai/prompts/nui_design.md`
as a second system block; all other builds are unchanged. It is a compact brief
(about 5.7 KB): the default patterns to avoid by name, six directions with
concrete tokens, FiveM rendering facts, craft rules and a browser-preview mode.
It does not bring back the old reference resources or extra features, and it
tells the model that design quality comes from decisions, not more code. UI
plans gain a "Look & feel" block from the same catalog, so the direction is
fixed (and changeable for free) before a paid build.

Not measured yet: completion rate and output length of UI builds on each tier
(Standard's 16k ceiling is the one to watch).

Deployment: publish `ai/prompts/nui_design.md` with the backend (both the build
and the planner read it). The focused-prompt log line now reads
`scriptforge.prompt mode=focused framework=... nui=True|False bytes=...`, with
bytes counting both system blocks.


## Follow-up (2026-10-05): job resources (qb-gopostal)

A QBCore GoPostal job built by ScriptForge would not start on a real server,
and once it started it could not run a route. The causes in RP Forge:

- The planner classified "QBCore gopostal job with nui tablet" as UTILITY and
  "garbage job with a HUD tracker" as DISPLAY-ONLY, whose template forbids a
  server.lua. Paid civilian jobs now count as an economic stake, including any
  "<noun> job" and Bulgarian "job for <noun>"; the ECONOMIC template says the
  server owns the route, the vehicle and the per-stop pay. The preprocess
  resource-type table matches route jobs before HUD, garage and shop.
- The build hard-depended on darktrovx's `interact`, which the server did not
  have. The compact prompt now detects ox_target / qb-target at runtime and
  falls back to a prompt; runtime-detected resources are not dependencies, and
  the `manifest-undeclared-dependency` rule no longer asks for them.
- Its tables lived only in `sql/install.sql`. Builds create their tables on
  start (the persistence hint used to ask for a ready-to-import file), and the
  README says there is nothing to import when they do.
- No server console output for a failed start, a van keyed for a plate the
  client had not received yet, a weapon left in hand while carrying. Each is
  a compact-prompt rule now; the framework profiles name the key export
  (qb-vehiclekeys 1.6 `GiveKeys(src, plate)`, qbx_vehiclekeys
  `GiveKeys(src, vehicle)`).
- The tracker sat top-centre, appeared only on E (the interaction key and the
  horn), showed "Paid to bank" when AddMoney threw and wore an orange that has
  nothing to do with GoPostal. The NUI design module has a "Jobs and route
  trackers" section, and plans place trackers and use company colors.
- The README never said the `gopostal` job had to be added to
  `qb-core/shared/jobs.lua`, and ox_lib downloaded as source ("Unable to load
  UI") took `interact` down with it. Generated READMEs now carry a Job Setup
  section for jobs the framework does not ship and point ox_lib / oxmysql to
  their release zips.

Prompt sizes: the common prompt is about 12.5 KB (ESX 12460 bytes, budget
12500, was 11200); the NUI module is 7692 bytes (budget 7800). Not measured:
how real builds of job resources change on each tier. No paid model call was
made for this change.

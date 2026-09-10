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

# Handling Tuner — design (2026-11-26)

`/fivem-handling-tuner`: a server owner uploads a vehicle resource's `handling.meta`, says how one
vehicle should drive, and gets the same file back with new values plus a table of what changed and why.

## The rule everything else follows

**The model never writes the file.** It is sent one vehicle's numbers, the request and a field table, and
answers with JSON (`{"changes": [{"field", "old", "new", "reason"}], "notes": []}`). The backend decides
what of that is used and writes it. A model that answers badly can therefore produce a refused tune, never
a broken file.

## Flow

1. **Input.** Upload or paste a `handling.meta` (≤ 300,000 bytes), optionally the `vehicles.meta` beside
   it (≤ 1,000,000 bytes). Both travel as base64 of their bytes, because a `.meta` is not always UTF-8 and
   the tuned file must be the upload byte for byte but for its new values.
2. **Free check** (`POST /handling/check`: no account, no model, no credits, nothing stored).
   `handling_meta.check` answers with the vehicles the file holds and its findings:
   - errors: XML that does not parse (with the line of the tag that was never closed), a DTD or entity
     (refused), not a handling file, no items, a missing or duplicate `handlingName`, a missing value, a
     value that is not a number, and — with a `vehicles.meta` — a `handlingId` that matches no
     `handlingName` while the file holds an item nothing uses (the usual "my changes do nothing");
   - warnings: a value outside the range stock cars and bikes use, `fTractionCurveMin` above
     `fTractionCurveMax`, suspension limits crossed, a field written twice, an item no vehicle uses, an
     unmatched `handlingId` when nothing is orphaned;
   - a note: a `handlingId` that is a base-game vehicle's (it uses the game's own handling).
3. **Pick.** Several `CHandlingData` items → the owner picks one by `handlingName`. Cars and bikes can be
   tuned; a boat, aircraft, submarine or trailer is listed with why not.
4. **Form.** A preset (Realistic RP, Sport, Super, Drift, Drag, Off-road, Police, Heavy), five
   less / same / more choices (acceleration, grip, braking, suspension stiffness, ride height), the
   drivetrain (keep / RWD / AWD / FWD), an optional top speed target in km/h or mph (40–400 km/h), and a
   note of at most 500 characters.
5. **Tune** (`POST /handling/tune`, a paid stream): Standard tier, 1 credit, held first and charged only
   when the tuned file is delivered.
6. **Result.** The download, the diff table (value, before, after, why), every value that was held to a
   limit, every proposed change that was not used, and the install notes.

## What the model gets and what happens to its answer

- System prompt: `ai/prompts/handling_tuner.md` plus the field table generated from
  `handling_meta.FIELDS` (about 8 KB, cached). Not `scriptforge_system.md`.
- User turn (`handling_tune.build_message`): the vehicle's name and kind, the preset's one line, the
  form's choices, the top speed target already converted to the setting it aims at, the note between
  delimiters, and the current value of each of the 40 editable fields. Nothing else of the file.
- The answer is asked for as JSON in the prompt and as a JSON schema in `output_config.format`. An API
  that refuses the schema (a 400 — nothing ran) gets the same request without it; the prompt alone is
  enough, since `parse_answer` reads the object either way.
- `handling_tune.plan`:
  - a field outside the table (flags, `nInitialDriveGears`, `handlingName`, AI or sub-handling data, an
    invented name) is **dropped** and listed;
  - each value is **clamped** to the one range table in `handling_meta.FIELDS`, and each clamp is listed;
  - `fTractionCurveMin` ≤ `fTractionCurveMax` and lower ≤ upper suspension limit are restored, and listed;
  - the form's drivetrain is carried out whatever the model said (RWD = 0, FWD = 1, AWD inside 0.1–0.9),
    and "keep" drops any change to it;
  - reasons and notes are cut to 300 characters and get "approx." before any speed figure; one that
    claims a test, a guarantee or perfection is not shown.
- `handling_meta.apply` replaces only the `value="…"` / `x= y= z=` attribute text of the picked item, in
  the number format the file already used. `handling_meta.verify` then re-parses the result and proves
  that exactly those values changed and every other byte — comments, formatting, BOM, line endings, the
  other vehicles — is identical.
- **One retry**, for an answer that is not the JSON asked for or holds no usable change, within the
  tune's cost cap. Still unusable → a failed generation, nothing charged. Also never charged: an answer
  with nothing to change, a file that fails its own check, a model error, a refusal.

## Ranges

One table (`handling_meta.FIELDS`) is both the free check's "outside the usual range" and the tuner's
clamp. It was calibrated on the full base-game `handling.meta`
(github.com/jgscripts/fivem-base-vehicle-handling at a pinned commit, game build 3570: 800 items, 689 of
them cars and bikes): every stock item passes with zero errors. The brief's ranges were widened only where
a stock value failed them — steering lock from 70 to 85 (twenty stock drift cars sit above 70,
DRIFTYOSEMITE at 80.5) and brake force from 3 to 5 (the trains at 5.0, INDUCTOR at 3.1); biases 0–1,
traction curve 0.5–4.0 and drive force 0.05–1.0 hold as given, and the ranges the brief left open follow
the stock envelope. The one warning left on the stock file is true:
BULLDOZE ships `fTractionCurveMin` 1.2 above `fTractionCurveMax` 1.1, which is why that rule is a warning
and not an error.

Rockstar's file is not committed. `backend/data/handling_vanilla.json` holds what was derived from it (the
envelope per field and the 800 handling names, for the `vehicles.meta` check);
`backend/tools/handling_corpus.py fetch` clones the pinned commit, and CI does that before the suites.

## Honesty

- The result says the values are a starting point and were not tested in-game.
- No exact top speed is ever promised. Speeds come from the rule of thumb
  `fInitialDriveMaxFlatVel × 1.2 ≈ km/h` and every figure says "approx."; the page adds that drag, mass
  and gearing decide what the car really reaches.
- No "realistic physics", "perfect handling" or "tested" in the copy, the prompt's output or the reasons
  (`handling_tune.claims`, `tests/handling.test.mjs`).

## Money and limits

- `model_tiers`: `HANDLING_TIER` standard, `HANDLING_CREDITS` 1, `HANDLING_MAX_TOKENS` 8000 (thinking
  shares it), `HANDLING_COST_CAP_EUR` 0.15. The worst first call is about $0.10 and the retry only gets
  the output tokens that keep both calls under the cap (`handling_retry_max_tokens`); a request's parts
  are bounded (`HANDLING_REQUEST_MAX_BYTES`, `HANDLING_SYSTEM_MAX_BYTES`) so that worst case holds.
- Credits, holds, refunds, the commit point, spend recording: `_reserve_credits` → `_sse_response`, as
  Fix my script. A trial credit can pay (Standard).
- Abuse guard: `check_inputs` (`handling_meta` bytes, `handling_note` characters), `admit(…, "paid")`.
  The free check has its own per-network limit (`RL_HANDLING_MAX` 30 per `RL_HANDLING_WINDOW` hour) and
  runs two at a time in a worker thread.
- Admin: generation type `handling`; `/admin/costs` and the Overview have a "Handling · Standard" row with
  a per-generation alert at €0.15; the Generations tab filters on it.

## What is stored

A check stores nothing. A tune is a generation: the form, the note, the file's name and size, how many
vehicles it holds, the vehicle's name and kind; a delivered one also keeps the tuned file, the changes,
what was held or dropped and the raw answer, so it can be opened again (`GET /handling/tunes`,
`/handling/tunes/{id}`, the page's Recent tunes, the Account history). Only the picked vehicle's name
and numbers go to Anthropic. The Privacy Policy's Handling Tuner section says so and
`test_handling_api.PrivacyPolicyTest` ties it to what the endpoint sends and keeps.

## Not in v1

Flags (`strModelFlags`, `strHandlingFlags`, `strDamageFlags`), `nInitialDriveGears`, `AIHandling`,
`SubHandlingData`, `handlingName`; boats, aircraft, submarines and trailers; several vehicles in one
tune; editing `vehicles.meta`.

## Tests

`tests/test_handling_meta.py` (reading, positions, checks, apply/verify, byte identity, the stock file,
cost bounds), `tests/test_handling_tune.py` (the request, the prompt, parsing, the plan's drops and
clamps, the stream with a faked client), `tests/test_handling_api.py` (both endpoints, credits, refunds,
caps, the admin rows, the policy), `frontend-react/tests/handling.test.mjs` (the page's pure half and its
parity with the backend). Fixtures: a single car, a pack (two cars, a bike, a boat), a file with comments,
BOM and CRLF, one with `SubHandlingData`, malformed XML, a `vehicles.meta`.

`tests/manual_verify_handling_tuner.py` runs one real tune against the live Anthropic API (about $0.02)
and prints the diff. **It has not been run yet**: the session that built this had no working API key, so
the model call is covered by faked clients only. Run it once before relying on the feature.

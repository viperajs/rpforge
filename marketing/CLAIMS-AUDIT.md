---
tags: [audit, claims]
summary: Read before any validation claim. Which words are licensed to mean what.
updated: 2026-09-14
---

# Claims audit — what the pipeline actually does

Run 2026-09-14 02:15, after a false claim slipped into a draft the night before.
Every marketing claim about validation was checked against the code that runs it.

**Read this before writing any copy about validation.** The words "validated",
"checked" and "tested" each mean something different here, and the difference is
what makes a claim true or false.

---

## The distinction that matters

There are **two separate things**, and conflating them is how the errors happened.

### 1. What runs on every generation (production path)

`backend/script_validator.py`, called from `ai_generator.py`. Its own docstring:
**"Pure string analysis: no model calls, no I/O."**

| It does | It does not |
|---|---|
| Lexical/pattern checks for known FiveM failure patterns (`game 'gta5'`, bare `SetTimeout`, duplicate framework locals) | Parse Lua |
| Cross-check the manifest against files actually produced | Parse JavaScript |
| Completeness — files that end mid-construct, unterminated strings/braces | Execute anything |
| `find_non_atomic_decrements` — SQL `SET bal = bal - ?` with no `bal >= ?` guard | Reason about game economy |
| `find_unchecked_remove_then_add` — a reward granted without checking the removal succeeded | |
| `find_comment_only_if_blocks`, `find_reasoning_leak_comments`, Qbox-specific checks | |

Worth knowing: the last two economy checks are **genuinely good and specific**,
and nothing in competitor marketing claims anything equivalent. They're
underused in our copy, not overused.

### 2. What was run once, by hand, on the demo resources

`backend/tools/` — `fivem_lint.py`, `fivem_harness.lua`, `nui_harness.js`.

**None of these are wired into the request path.** `main.py` and
`ai_generator.py` contain no reference to `tools/`. They are dev-time
verification, used to check the promo demos, not per-generation validation.

---

## 🔴 Correction 1 — tweet B1 overstates the pipeline

**Was:** *"every generation gets statically validated after the fact — Lua and
JS syntax, the manifest checked against the files actually produced…"*

**Wrong.** Nothing parses Lua or JS on the production path. The completeness
check catches a file that stops mid-construct, which overlaps with but is not
syntax validation — a file can be complete and still not parse.

Fixed in [[x-twitter]].

## 🟡 Correction 2 — the pinned video comment is true, but reads as more

`promo/YOUTUBE.md`'s pinned comment: *"These resources are generated and
statically validated — Lua and JS syntax-checked, manifest verified, server
logic and the NUI both exercised."*

That is **accurate about the resources in those videos** — they were linted and
run through the harnesses. But it sits under a product video, so a viewer reads
it as what the product does to their generation. It doesn't.

Not false, so not urgent — but one word fixes the ambiguity. Corrected wording
in [[youtube-updated]].

## ✅ Claims that check out

| Claim | Verified against |
|---|---|
| Not charged for truncated/incomplete output | `_incomplete_reasons` → `UnusableOutputError`; charge only when `output is not None` |
| Standard 1 credit / Advanced 4 / RPForge 2.0 6 | `model_tiers.py` |
| €5/10cr, €18/50cr, €48/150cr | `stripe_handler.py` `CREDIT_PACKS` |
| One charge for a whole-resource conversion regardless of file count | `main._run_convert` |
| Deploying is free | `deploy.py` touches no credits |
| Manifest cross-checked against files produced | `find_missing_manifest_files` |
| Catches `game 'gta5'`, bare `SetTimeout`, duplicate framework locals | `validate_script_files` |

---

## Words to use, and what each one is licensed to mean

| Say | When |
|---|---|
| **"statically validated"** | The per-generation pipeline. Safe and accurate. |
| **"checked against known FiveM failure patterns"** | Better than "validated" — says what it does. |
| **"complete — no truncated or missing files"** | The completeness gate. Accurate, and tied to billing. |
| **"syntax-checked"** | ⚠️ Only about the demo resources, never about the pipeline. |
| **"tested" / "executed" / "runs"** | ⚠️ Only about the demos. Nothing executes per generation today. |

If BACKLOG #4a ships — the runtime harness running as part of generation — the
last two become available for product copy. Until then they are not.

---

## Why this file exists

Two claim errors in two nights, both from writing confident copy without opening
the file first. The pattern is the same each time: a plausible claim, assembled
from what the product *should* do rather than what the code *does*.

Marketing that overstates a developer tool fails in the worst possible way — the
buyer is technical, checks, and tells a forum. Every one of these claims is
checkable by anyone who signs up.

The rule: **open the file before writing the sentence.**

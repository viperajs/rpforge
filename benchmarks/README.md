# ScriptForge benchmark

Answers one question honestly: does ScriptForge produce better FiveM resources
than asking a model directly — and at what cost?

## What it compares

| System | What runs |
|---|---|
| `rpforge-standard` — **RPForge Basic** | The production ScriptForge pipeline on the site's Standard tier (`claude-sonnet-5-5`): system prompt, request preprocessing, static validation + verification, one correction retry |
| `rpforge-2.0` — **RPForge 2.0** | The same pipeline on RPForge 2.0 (`claude-opus-5-6`; `claude-opus-5-5` until 2026-12-25) |
| `claude-raw` — **Claude Opus 5.6 (raw)** | `claude-opus-5-6` — the RPForge 2.0 model, same 128k output budget, no effort parameter (the API default) — with the prompt as the only message: no system prompt, no retry |
| `openai-raw`, `gemini-raw`, `mistral-raw`, `deepseek-raw`, `xai-raw` | The prompt as the only message, through each provider's OpenAI-compatible API |

A system runs only when its key is set (`ANTHROPIC_API_KEY` for the first
three). Non-Anthropic systems additionally need `BENCH_<PROVIDER>_MODEL` and
`BENCH_<PROVIDER>_USD_PER_MTOK_IN/OUT` — no model name or price is guessed.
Missing systems are listed in the report with the reason.

## Tasks

`tasks.jsonl` — 35 tasks: QBCore 10, ESX 10, Qbox 7, Standalone 8; 10 easy, 10
medium, 15 hard. Each line stores the exact `prompt` string every system
receives (one shared template + the task description). Three tasks are flagged
`"smoke": true`.

## Scoring

Every output goes through `backend/verify_pipeline.py`, the same checks
ScriptForge runs on its own generations:

- Lua 5.4 compile check (FiveM's CfxLua extensions rewritten first), selene
  lints when installed, `node --check` on NUI JavaScript;
- the security rules in `docs/security_rules.md` and the manifest/framework checks;
- a headless FXServer boot when `RPFORGE_FXSERVER_BOOT=1`, `FXSERVER_IMAGE` and
  `FXSERVER_LICENSE_KEY` are set (local container, stub dependencies).

**works** = usable and complete (fxmanifest + ≥2 files, nothing truncated, every
manifest-referenced file present), Lua compiles, NUI JS parses, valid `game`,
no FXServer console error when the boot ran. **pass** = works and no
critical/high finding. RPForge's own style validator is recorded but never
decides pass/fail.

Metrics per system: first-try pass rate, pass rate after retry (equal to first
try for systems without a retry loop), works rates, critical+high findings per
script, cost per working script (EUR), total cost, retries, tokens, time.

The report opens with a headline table — Model | Tasks solved | Pass@1 |
Estimated cost for 35 tasks — where solved = the delivered resource passes,
pass@1 = solved ÷ tasks (one delivered answer per task; RPForge's internal retry
is part of it), and the cost is the run's real API spend extrapolated per
difficulty. API errors are left out and listed separately.

## Running

```bash
python3 benchmarks/run_benchmark.py --estimate-only   # cost estimate for all 35 tasks, no calls
python3 benchmarks/run_benchmark.py                   # 3-task smoke run
python3 benchmarks/run_benchmark.py --full            # all 35 tasks (real money)
python3 benchmarks/run_benchmark.py --systems rpforge-standard,claude-raw
python3 benchmarks/run_benchmark.py --render benchmarks/results/<date>  # re-render report.md, no calls
python3 benchmarks/run_benchmark.py --rescore benchmarks/results/<date> --note "why"  # after a scorer fix
```

`--rescore` re-scores the saved raw outputs with the current scorer. It never calls a model: usage,
cost, time and what each system delivered stay as they happened, and the report gets a
"Re-scored after the run" section listing every changed verdict with the reason.

`BENCH_MAX_USD` (default 15) is a hard stop: before each model call the runner
reserves that call's worst case (its full output ceiling, plus a retry for
RPForge) and stops for good if the reservation would cross the budget. Spend is
settled from real token usage.

Results land in `results/<date>/`: `raw/` (every model response — `*.first.txt`
is the first response, `*.final.txt` what an RPForge retry delivered instead),
`scores.json` and `report.md`.

## Ground rules

- Same prompt for every system; the report prints each prompt's sha256 prefix.
- Every task is shown, including the ones RPForge loses ("Where RPForge loses").
- The report states its limitations — most importantly that RPForge's rules and
  system prompt come from the same team (home-field bias), that static analysis
  is not proof, and that one sample per task is not significance.
- Nothing runs against a live game server or anyone else's resources.

## Comparing the tiers on real prompts

`tier_comparison.py` builds the same ten real prompts on four configurations —
Standard, Pro, RPForge 2.0 on the model before 2026-12-25 and on the one now —
through the site's own pipeline, and reports cost, failures and checks passed.

```bash
# 1. The prompts, from the production database (read-only; your own terminal).
#    The folder holds users' words: it stays outside the repo.
cd backend && DATABASE_URL='<External Database URL>' .venv/bin/python tools/failed_generations_export.py
# 2. What it would cost. Calls no model.
.venv/bin/python ../benchmarks/tier_comparison.py ~/Desktop/rpforge-failed-generations/builds.jsonl
# 3. The run. Spends real money, never more than --max-eur; run again to go on.
.venv/bin/python ../benchmarks/tier_comparison.py ~/Desktop/rpforge-failed-generations/builds.jsonl --run --max-eur 40
```

`REPORT.md` lands in `tier-comparison/` beside the export and holds numbers
only. Its last row, the share of code in each tier's output, is what
`build_size.CODE_OF_OUTPUT["plus"]` still assumes.

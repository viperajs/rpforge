# RP Forge benchmark — smoke (3 tasks) run, 2026-10-03

Commit `55ae528` · tasks file `benchmarks/tasks.jsonl` · 3 task(s): qb-fishing-job, esx-coffee-shop, qbx-hunting

## Method

- Every system received the **identical prompt string** stored in `benchmarks/tasks.jsonl` (sha256 prefixes in the task table). RPForge systems run the production ScriptForge pipeline (system prompt, request preprocessing, static validation + verification, one correction retry). Raw systems receive the prompt as the only message: no system prompt, no retry.
- Every output is scored by the same verification pipeline (`backend/verify_pipeline.py`): Lua 5.4 compile check (FiveM's CfxLua extensions rewritten first), selene when installed, `node --check` for NUI JavaScript, the security rules in `docs/security_rules.md`, manifest/framework checks, and a headless FXServer boot when configured.
- **works** = a usable, complete resource (fxmanifest + ≥2 files, not truncated, no file cut off mid-construct, every manifest-referenced file present), Lua that compiles, NUI JS that parses, a valid `game`, and no FXServer console error when the boot ran. **pass** = works and zero critical/high findings. RPForge's own style validator is recorded but never decides pass/fail, so raw models are not graded on RPForge's house style.
- First try = the first model response. After retry = what the system finally delivers (identical to first try for systems without a retry loop).
- Cost uses each provider's list price per token from the recorded usage, converted at USD→EUR 0.86. Budget hard stop: $15.00 (each call reserves its worst case before it starts).
- No live game server or third-party resource is touched. The FXServer boot (when enabled) is a local container with stub dependencies.

## Systems

| System | Model | Status |
|---|---|---|
| RPForge Standard | `claude-sonnet-5-5` | skipped — ANTHROPIC_API_KEY not set |
| RPForge 2.0 | `claude-opus-5-5` | skipped — ANTHROPIC_API_KEY not set |
| Raw Claude (claude-opus-5-5, no system prompt) | `claude-opus-5-5` | skipped — ANTHROPIC_API_KEY not set |
| Raw OpenAI | `—` | skipped — OPENAI_API_KEY not set |
| Raw Gemini | `—` | skipped — GEMINI_API_KEY / GOOGLE_API_KEY not set |
| Raw Mistral | `—` | skipped — MISTRAL_API_KEY not set |
| Raw DeepSeek | `—` | skipped — DEEPSEEK_API_KEY not set |
| Raw xAI | `—` | skipped — XAI_API_KEY not set |

Pipeline on this machine: lint = Lua 5.4 compiler (lupa), selene 0.31.0; FXServer boot = skipped (no Cfx.re license key configured — FXServer will not start without one).

## Results

**No system was run**, so this report contains no model results and supports no comparison between systems. The harness, the identical prompts, the budget guard and the scoring pipeline were exercised; supply the keys listed above to collect data.

## Every task

| Task | Framework | Difficulty | Prompt | RPForge Standard | RPForge 2.0 | Raw Claude (claude-opus-5-5, no system prompt) | Raw OpenAI | Raw Gemini | Raw Mistral | Raw DeepSeek | Raw xAI |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `qb-fishing-job` | QBCore | medium | `5ed53cb64d21` | not run | not run | not run | not run | not run | not run | not run | not run |
| `esx-coffee-shop` | ESX | easy | `aff44693a880` | not run | not run | not run | not run | not run | not run | not run | not run |
| `qbx-hunting` | Qbox | hard | `051f8b9a13b8` | not run | not run | not run | not run | not run | not run | not run | not run |

Cell: verdict; findings Critical/High/Medium/Low on the delivered output; cost; wall time.

## Where RPForge loses

Not measurable: no system ran.

## Limitations (read before quoting any number)

- Static analysis: the security rules flag known patterns; they can miss vulnerabilities and can misfire. A clean scan is not proof of a secure script.
- Home-field bias: the rules and RPForge's system prompt were written by the same team and target the same failure patterns. Expect RPForge to score better on these rules than on an independent audit. The per-rule IDs are in scores.json so others can re-weigh them.
- One sample per task and system; LLM output varies between runs.
- Without an FXServer license key the boot stage is skipped, so "works" means compiles and is structurally complete — not "starts on a server".
- Client scripts and event handlers are never executed; behaviour is not tested.

## Full-run cost estimate

For all 30 tasks — **an estimate from assumed token counts, not a measurement** (no run with real usage exists yet):

| System | Expected (no retries) | Worst case | Available now |
|---|---|---|---|
| RPForge Standard | $3.31 | $11.19 | no |
| RPForge 2.0 | $6.95 | $85.23 | no |
| Raw Claude (claude-opus-5-5, no system prompt) | $6.62 | $38.42 | no |
| Raw OpenAI | — | — | no |
| Raw Gemini | — | — | no |
| Raw Mistral | — | — | no |
| Raw DeepSeek | — | — | no |
| Raw xAI | — | — | no |

Total for the priced systems: expected **$16.88**, worst case $134.84 (≈ €14.52 expected). Budget: $15.00.

Assumptions: output tokens per task {'easy': 5000, 'medium': 10000, 'hard': 18000} (capped by each system's ceiling, thinking included), list price, no prompt-cache discount (conservative); expected = no correction retry; worst = every call hits its output ceiling; RPForge also retries once. Raw OpenAI/Gemini/Mistral/DeepSeek/xAI are not estimated until their model and price are configured.

The expected full-run cost exceeds the $15.00 budget: with BENCH_MAX_USD unchanged the run would hard-stop part-way. Raise BENCH_MAX_USD or run fewer systems/tasks.

## Scorer self-check (not benchmark data)

The scoring pipeline run on resources already committed under `generated/` (earlier RPForge outputs whose prompts are not in this benchmark). It shows the scorer works end to end; it is not evidence about any model.

| Resource | Works | Compile errors | Critical | High | Medium | Low | Boot |
|---|---|---|---|---|---|---|---|
| `generated/rpf_bankheist` | yes | 0 | 0 | 0 | 1 | 2 | skipped |
| `generated/rpf_bankheist_esx` | yes | 0 | 0 | 0 | 1 | 1 | skipped |
| `generated/rpf_hud` | yes | 0 | 0 | 0 | 2 | 1 | skipped |
| `generated/rpf_mdt` | yes | 0 | 0 | 0 | 0 | 1 | skipped |

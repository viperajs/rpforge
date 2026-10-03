# RP Forge benchmark — smoke (3 tasks) run, 2026-10-03

Commit `e75b450` · report re-rendered by `e75b450` · tasks file `benchmarks/tasks.jsonl` · 3 task(s): qb-fishing-job, esx-coffee-shop, qbx-hunting

## Headline

| Model | Tasks solved | Pass@1 | Estimated cost for 30 tasks |
|---|---|---|---|
| Claude Opus 5.5 (raw) | 3/3 | 100.0% | $12.68 (API list price) |
| **RPForge 2.0** | **3/3** | **100.0%** | **$31.14 (API list price)** |
| **RPForge Basic** | **1/3** | **33.3%** | **$5.05 (API list price)** |

Solved = the one resource the system delivered works (complete, Lua compiles, NUI JS parses, valid manifest; boots when the FXServer check runs) and has no critical or high security finding. Pass@1 = solved ÷ tasks, one delivered answer per task; RPForge's internal correction retry is part of producing that answer. Cost = the API list price of this run's real token usage, extrapolated per difficulty to all 30 tasks. On rpforge.co a build costs 1 credit (RPForge Basic, the site's Standard tier) or 8 credits (RPForge 2.0), and failed builds are never charged.

**3-task smoke run: too few tasks to rank the systems.** Read the method, every task and the limitations below before quoting any number.

## Method

- Every system received the **identical prompt string** stored in `benchmarks/tasks.jsonl` (sha256 prefixes in the task table). RPForge systems run the production ScriptForge pipeline (system prompt, request preprocessing, static validation + verification, one correction retry). Raw systems receive the prompt as the only message: no system prompt, no retry.
- Every output is scored by the same verification pipeline (`backend/verify_pipeline.py`): Lua 5.4 compile check (FiveM's CfxLua extensions rewritten first), selene when installed, `node --check` for NUI JavaScript, the security rules in `docs/security_rules.md`, manifest/framework checks, and a headless FXServer boot when configured.
- **works** = a usable, complete resource (fxmanifest + ≥2 files, not truncated, no file cut off mid-construct, every manifest-referenced file present), Lua that compiles, NUI JS that parses, a valid `game`, and no FXServer console error when the boot ran. **pass** = works and zero critical/high findings. RPForge's own style validator is recorded but never decides pass/fail in scoring, so raw models are not graded on RPForge's house style. Inside the RPForge pipeline the same validator drives the correction retry and can refuse delivery — that is product behaviour and is measured as such.
- First try = the first model response. After retry = what the system finally delivers (identical to first try for systems without a retry loop).
- Cost uses each provider's list price per token from the recorded usage, converted at USD→EUR 0.86. Budget hard stop: $15.00 (each call reserves its worst case before it starts).
- No live game server or third-party resource is touched. The FXServer boot (when enabled) is a local container with stub dependencies.

## Systems

| System | Model | Request settings | Status |
|---|---|---|---|
| RPForge Basic | `claude-sonnet-5-5` | site tier "Standard"; RPForge system prompt + request preprocessing; max_tokens 16384; effort low; verification + one correction retry | ran 3 task(s) |
| RPForge 2.0 | `claude-opus-5-5` | site tier "RPForge 2.0"; RPForge system prompt + request preprocessing; max_tokens 64000; effort medium; verification + one correction retry | ran 3 task(s) |
| Claude Opus 5.5 (raw) | `claude-opus-5-5` | the prompt as the only message; max_tokens 64000; no effort parameter (API default); no retry | ran 3 task(s) |
| Raw OpenAI | `—` | the prompt as the only message; max_completion_tokens 32000; no retry | skipped — OPENAI_API_KEY not set |
| Raw Gemini | `—` | the prompt as the only message; max_tokens 32000; no retry | skipped — GEMINI_API_KEY / GOOGLE_API_KEY not set |
| Raw Mistral | `—` | the prompt as the only message; max_tokens 32000; no retry | skipped — MISTRAL_API_KEY not set |
| Raw DeepSeek | `—` | the prompt as the only message; max_tokens 32000; no retry | skipped — DEEPSEEK_API_KEY not set |
| Raw xAI | `—` | the prompt as the only message; max_tokens 32000; no retry | skipped — XAI_API_KEY not set |

Pipeline on this machine: lint = Lua 5.4 compiler (lupa), selene 0.31.0; FXServer boot = skipped (not enabled on this server).

## Results

Spent: $4.89 (≈ €4.20) of the $15.00 budget.

| System | Tasks | First-try pass | Pass after retry | Works after retry | Critical+high / script | Cost / working script | Total cost | Retries | Avg time |
|---|---|---|---|---|---|---|---|---|---|
| RPForge Basic | 3 | 33% | 33% | 33% | 0.67 | €0.43 | €0.43 | 1 | 103.3s |
| RPForge 2.0 | 3 | 67% | 100% | 100% | 0.0 | €0.89 | €2.68 | 3 | 377.5s |
| Claude Opus 5.5 (raw) | 3 | 100% | 100% | 100% | 0.0 | €0.36 | €1.09 | 0 | 188.9s |

Sample size: 3 task(s), one run each. Differences of a task or two are noise at this size; no statistical significance is claimed.

## Every task

| Task | Framework | Difficulty | Prompt | RPForge Basic | RPForge 2.0 | Claude Opus 5.5 (raw) | Raw OpenAI | Raw Gemini | Raw Mistral | Raw DeepSeek | Raw xAI |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `qb-fishing-job` | QBCore | medium | `5ed53cb64d21` | fails; C0/H1/M0/L0; €0.15; 121.8s | pass; C0/H0/M0/L0; €1.05; 457.4s | pass; C0/H0/M0/L0; €0.47; 247.1s | not run | not run | not run | not run | not run |
| `esx-coffee-shop` | ESX | easy | `aff44693a880` | pass; C0/H0/M0/L0; €0.14; 75.8s | pass; C0/H0/M0/L0; €0.38; 151.6s | pass; C0/H0/M0/L0; €0.07; 32.7s | not run | not run | not run | not run | not run |
| `qbx-hunting` | Qbox | hard | `051f8b9a13b8` | fails; C0/H1/M0/L2; €0.15; 112.2s | pass (first try: no); C0/H0/M0/L0; €1.25; 523.6s | pass; C0/H0/M0/L1; €0.55; 287.0s | not run | not run | not run | not run | not run |

Cell: verdict; findings Critical/High/Medium/Low on the delivered output; cost; wall time.

## Where RPForge loses

- `qb-fishing-job`: Claude Opus 5.5 (raw) beat RPForge Basic — passed while RPForge did not (RPForge Basic delivered nothing: the model reached its output token limit before completing the resource. No automatic retry was made)
- `qbx-hunting`: Claude Opus 5.5 (raw) beat RPForge Basic — passed while RPForge did not (RPForge Basic delivered nothing: the model reached its output token limit before completing the resource. No automatic retry was made)

## Limitations (read before quoting any number)

- Static analysis: the security rules flag known patterns; they can miss vulnerabilities and can misfire. A clean scan is not proof of a secure script.
- Home-field bias: the rules and RPForge's system prompt were written by the same team and target the same failure patterns. Expect RPForge to score better on these rules than on an independent audit. The per-rule IDs are in scores.json so others can re-weigh them.
- One sample per task and system; LLM output varies between runs.
- Without an FXServer license key the boot stage is skipped, so "works" means compiles and is structurally complete — not "starts on a server".
- Client scripts and event handlers are never executed; behaviour is not tested.

## Full-run cost estimate

**From this run's real spend:** each system's measured cost for a task of each difficulty, applied to all 30 tasks. One measured task per difficulty, so treat it as rough.

| System | Measured cost per task (easy / medium / hard) | Full run |
|---|---|---|
| RPForge Basic | $0.16 / $0.17 / $0.17 | $5.05 |
| RPForge 2.0 | $0.44 / $1.22 / $1.45 | $31.14 |
| Claude Opus 5.5 (raw) | $0.08 / $0.55 / $0.64 | $12.68 |

Total: **$48.87** (≈ €42.03).

The pre-run estimate from assumed token counts, for comparison:

| System | Expected (no retries) | Worst case | Available now |
|---|---|---|---|
| RPForge Basic | $3.31 | $11.19 | yes |
| RPForge 2.0 | $6.95 | $85.23 | yes |
| Claude Opus 5.5 (raw) | $6.62 | $38.42 | yes |
| Raw OpenAI | — | — | no |
| Raw Gemini | — | — | no |
| Raw Mistral | — | — | no |
| Raw DeepSeek | — | — | no |
| Raw xAI | — | — | no |

Total for the priced systems: expected **$16.88**, worst case $134.84 (≈ €14.52 expected). Budget: $15.00.

Assumptions: output tokens per task {'easy': 5000, 'medium': 10000, 'hard': 18000} (capped by each system's ceiling, thinking included), list price, no prompt-cache discount (conservative); expected = no correction retry; worst = every call hits its output ceiling; RPForge also retries once. Raw OpenAI/Gemini/Mistral/DeepSeek/xAI are not estimated until their model and price are configured.

A full run needs BENCH_MAX_USD of about $51.71 or more: the expected $48.87 plus $2.84, the largest single-call reservation (the guard reserves each call's worst case before it starts). With $15.00 it would hard-stop part-way. Raise BENCH_MAX_USD or run fewer systems/tasks.

## Scorer self-check (not benchmark data)

The scoring pipeline run on resources already committed under `generated/` (earlier RPForge outputs whose prompts are not in this benchmark). It shows the scorer works end to end; it is not evidence about any model.

| Resource | Works | Compile errors | Critical | High | Medium | Low | Boot |
|---|---|---|---|---|---|---|---|
| `generated/rpf_bankheist` | yes | 0 | 0 | 0 | 1 | 2 | skipped |
| `generated/rpf_bankheist_esx` | yes | 0 | 0 | 0 | 1 | 1 | skipped |
| `generated/rpf_hud` | yes | 0 | 0 | 0 | 2 | 1 | skipped |
| `generated/rpf_mdt` | yes | 0 | 0 | 0 | 0 | 1 | skipped |

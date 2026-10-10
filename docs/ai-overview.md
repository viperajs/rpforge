# RP Forge AI overview

A map of RP Forge's two AI backends: the self-hosted model under `ai/` and the Anthropic Claude side under `backend/`. It covers what each one runs, which product feature reaches which model, how one request of each kind travels from the browser to the model and back, where credits are held, charged and refunded, and what looks broken, dead or drifted.

- **Pinned to** commit `9dcd17b` on branch `feature/fix-and-image`, written 2026-10-10. Every `path:line` is relative to the repo root and was checked against that tree.
- **The code is the truth.** Where `CLAUDE.md`, `README.md` or a comment disagrees with the code, the disagreement is listed in [Part C](#part-c--looks-broken-or-dead).
- **Labels.** *ESTIMATE*: arithmetic, not a measurement. *inference*: a conclusion the repo does not prove. *machine observation*: read on the developer's Mac outside the repo (`~/.ollama`), read-only. *external*: behaviour of a library or tool outside the repo, which can change with its version.
- **Nothing here called a model.** No training, no download, no server, no API call. Prompt sizes and token budgets were measured by calling the pure helper functions offline (`backend/.venv`, Python 3.12). Token counts for the training data were measured with the locally cached Llama 3.1 tokenizer, offline.

## Contents

- [1. The two backends at a glance](#1-the-two-backends-at-a-glance)
- [Part A — the self-hosted model](#part-a--the-self-hosted-model)
  - [A1 Training data](#a1-training-data) · [A2 train.py](#a2-trainpy) · [A3 From weights to the Ollama model rpforge](#a3-from-weights-to-the-ollama-model-rpforge) · [A4 serve.py](#a4-servepy) · [A5 Prompt drift](#a5-prompt-drift) · [A6 evaluate.py](#a6-evaluatepy) · [A7 How a retrain would be done](#a7-how-a-retrain-would-be-done)
- [Part B — the Claude side](#part-b--the-claude-side)
  - [B1 ai/ files Claude uses and never uses](#b1-ai-files-claude-uses-and-never-uses) · [B2 Shared machinery](#b2-shared-machinery) · [B3 Traces](#b3-traces) · [B4 prompt_builder_spec.py and serve.py](#b4-prompt_builder_specpy-and-servepy)
- [Part C — looks broken or dead](#part-c--looks-broken-or-dead)
- [Appendix](#appendix)

---

## 1. The two backends at a glance

| Product feature | Backend and model | Backend entry | Does the web app call it? |
|---|---|---|---|
| ScriptForge chat **plan** (free) | Claude `claude-sonnet-4-6` (`PLAN_MODEL`, `backend/ai_generator.py:304`) | `POST /chat/conversations/{id}/message`, `action: "plan"` (`backend/main.py:2560-2585`) | Yes |
| Chat **build / update / screenshot build** | Claude tier model: Standard `claude-sonnet-5-5`, Advanced `claude-opus-4-8`, RPForge 2.0 `claude-opus-5-5` (`backend/model_tiers.py:87-91`) | same route, `action: "build"` (`backend/main.py:2586-2587`) | Yes |
| Chat **convert** | Claude, Standard for one file, Advanced for a whole resource (`backend/main.py:1788-1792`) | same route, `action: "convert"` (`backend/main.py:2590`) | Yes |
| Chat **Fix my script** | Claude, Standard or RPForge 2.0 (`backend/model_tiers.py:259-262`) | same route, `action: "fix"` (`backend/main.py:2588-2589`) | Yes |
| Legacy ScriptForge routes: `/generate/script`, `/generate/script/stream`, `/generate/script/chat`, `/generate/convert`, `/convert/stream`, `/generate/convert/zip`, `/generate/expand-prompt` | Claude (`backend/main.py:1577-1699`, `backend/main.py:1754-1885`) | — | No (no `/generate/` or `/convert/stream` string in `frontend-react/src`; grep) |
| Creative generators: `/generate/lore`, `/mission`, `/npc`, `/business`, `/from-prompt` | **Self-hosted**: `ai/serve.py` at `AI_SERVER_URL`, default `http://localhost:8001` (`backend/ai_generator.py:63`) | `backend/main.py:1493-1574`, `backend/main.py:1732-1751`, marked DEPRECATED (`backend/main.py:1482-1491`) | No |
| `/generate/classify`, `/generate/build-prompt` | serve.py, but pure Python there: no model call (`ai/serve.py:634-646`, `ai/serve.py:661-690`) | `backend/main.py:1704-1729` | No |

```
 Browser (frontend-react)                                           Anthropic API
 ─────────────────────────                                          ─────────────
 POST /uploads/images  (screenshots)                                 claude-sonnet-4-6  (plans)
 GET  /models/tiers    (prices)                                      claude-sonnet-5-5  (Standard)
 POST /chat/conversations/{id}/message                               claude-opus-4-8    (Advanced)
        │ action = plan | build | convert | fix                      claude-opus-5-5    (RPForge 2.0)
        ▼                                                                   ▲
 backend/main.py  chat_send ──┬─ plan ───► _chat_plan ──► stream_expand_script_prompt ──┤
                              ├─ build ──► _chat_build ─► stream_generate_script /       │
                              │                           stream_edit_script ───────────┤
                              ├─ convert ► _chat_convert ► stream_convert_script ────────┤
                              └─ fix ────► _chat_fix ───► stream_fix_script ─────────────┘
                                               │  (paid streams: _sse_response, hold → commit point → keep/refund)
                                               └─► verify_pipeline (build/convert/fix): validation, lint, security, nui, manifest, boot

 (no UI caller)  POST /generate/lore|mission|npc|business|from-prompt|classify|build-prompt
        ▼
 backend/ai_generator._post ──► AI_SERVER_URL (default http://localhost:8001) = ai/serve.py
                                   ├─ --ollama : POST http://localhost:11434/api/chat  model = --model (e.g. "rpforge")
                                   └─ default  : HF/Unsloth weights from ./rpforge_model
```

Three things to know before reading further:

1. **Every AI request the shipped web app sends goes to Claude.** The self-hosted model is reachable only through deprecated backend routes that no frontend code calls ([A4](#a4-servepy)).
2. **The blueprint deploy has no AI server.** `render.yaml` provisions the database and the backend only and sets no `AI_SERVER_URL` (`render.yaml:25-76`), so unless the Render dashboard sets it, those legacy routes post to `http://localhost:8001` and fail with a refund ([Part C](#part-c--looks-broken-or-dead)).
3. **The local Ollama model named `rpforge` is not a fine-tune.** It is stock `qwen2.5-coder:14b` plus the repo-root `Modelfile` prompt (machine observation, [A3](#a3-from-weights-to-the-ollama-model-rpforge)).

---

## Part A — the self-hosted model

The intended pipeline is `generate_dataset.py → train.py → serve.py` (`README.md:89-101`, `CLAUDE.md:118`). `evaluate.py` scores a trained model offline.

### A1 Training data

**What `ai/generate_dataset.py` makes**

- **27 hand-written examples in 5 categories**, one `make_example(...)` call each (system prompt constant + literal user string + literal assistant string). There are no templates, no random combinations and no model or network calls; the imports are stdlib only (`ai/generate_dataset.py:10-17`), plus `rich` under `__main__` (`ai/generate_dataset.py:1483`).
- The docstring promises "200+ hand-crafted training examples across all 4 generator types" and lists 4 output files (`ai/generate_dataset.py:4`, `ai/generate_dataset.py:7`); `README.md:98` repeats "200+". Both are wrong: the script writes 5 categories × 3 files (`ai/generate_dataset.py:1487-1505`). The first commit `97b6959` padded the lists with template variations to 146 examples; commit `3306468` (2026-07-29) removed the padding but kept the docstring and 15 now-unused attribute lists (`ai/generate_dataset.py:258-275`, `ai/generate_dataset.py:435-443`, `ai/generate_dataset.py:619-626`, `ai/generate_dataset.py:785-788`).
- Output goes to `ai/data/` next to the script (`ai/generate_dataset.py:19-20`). There is no argparse; the only entry is `python ai/generate_dataset.py` (`ai/generate_dataset.py:1482-1513`).
- Each builder copies its list and shuffles it with a fixed seed (gang_lore 11, missions 13, npcs 15, businesses 19, scripts 17: `ai/generate_dataset.py:278`, `ai/generate_dataset.py:446`, `ai/generate_dataset.py:629`, `ai/generate_dataset.py:791`, `ai/generate_dataset.py:1428`).
- Before writing it runs `validate_examples` (3 messages, non-empty content, assistant ≥ 100 chars), `dedup_check` (warns on duplicate user turns) and `print_stats` (`ai/generate_dataset.py:1438-1461`).

**Record format** (`make_example`, `ai/generate_dataset.py:69-78`; writer `ai/generate_dataset.py:1475-1479`): one `json.dumps(ex, ensure_ascii=False)` line per record, UTF-8, chat "messages" format.

```json
{"messages": [{"role": "system", "content": "<SYS_*>"}, {"role": "user", "content": "<request>"}, {"role": "assistant", "content": "<answer>"}], "tags": []}
```

`tags` is always `[]`: none of the 27 calls passes it. `ai/train.py:152-153` names both `messages` and `tags` in `remove_columns`, so the key cannot simply be dropped from `make_example` without changing `train.py` too (inference: `datasets.map` refuses to remove a missing column).

**Train/validation split** (`split_train_val`, `ai/generate_dataset.py:1464-1472`, called with `val_fraction=0.1, seed=42` at `ai/generate_dataset.py:1502`): a category with fewer than 10 examples holds out exactly one, the last element of a `Random(42)` reshuffle. Every category has fewer than 10, so `val_fraction` never takes effect.

- Worked example: gang_lore has n = 8, so 7 train + 1 val. If n were 25, `cut = int(25 × 0.9) = 22` → 22 train + 3 val. That branch never runs today.
- With seed 42 the held-out row is line 1 of the full file for n = 4 or 5 and line 2 for n = 8.

**Files written per category** (`ai/generate_dataset.py:1503-1505`): `<cat>.jsonl` (full set, commented "backwards-compat", read by nothing in the repo), `<cat>_train.jsonl` (read by `ai/train.py:123`) and `<cat>_val.jsonl` (read by `ai/train.py:123` and `ai/evaluate.py:199`).

**What is in `ai/data/`** (rows re-counted with `python3`; every row has exactly `messages` + `tags`, roles system/user/assistant; train + val = full for every category). Rebuilding the datasets from the script's syntax tree (without running it) gives all 15 files byte-identical to the committed ones; both the script and the data last changed in `3306468`.

| Category | Full / train / val rows | Source lines | System prompt (chars) | Llama 3.1 tokens per row, full file avg / max | Held-out val row |
|---|---|---|---|---|---|
| gang_lore | 8 / 7 / 1 | `ai/generate_dataset.py:84-254` | `SYS_LORE` 435 (`ai/generate_dataset.py:24-33`) | 646 / 686 | Los Muertos Rojos (= `ai/data/gang_lore.jsonl:2`) |
| missions | 5 / 4 / 1 | `ai/generate_dataset.py:288-433` | `SYS_MISSION` 370 (`ai/generate_dataset.py:35-44`) | 625 / 674 | Easy Delivery, 1 player — the only Easy, Delivery and 1-player example |
| npcs | 5 / 4 / 1 | `ai/generate_dataset.py:456-617` | `SYS_NPC` 371 (`ai/generate_dataset.py:46-55`) | 776 / 867 | Street Informant / Desperate |
| businesses | 4 / 3 / 1 | `ai/generate_dataset.py:639-783` | `SYS_BUSINESS` 409 (`ai/generate_dataset.py:57-66`) | 814 / 847 | Auto Shop — the only legitimate business; all 3 training rows are criminal fronts |
| scripts | 5 / 4 / 1 (3 builds + 2 conversions) | `SCRIPT_EXAMPLES` `ai/generate_dataset.py:932-1320`, `CONVERT_EXAMPLES` `ai/generate_dataset.py:1327-1424` | `SYS_SCRIPT` 7,830 (`ai/generate_dataset.py:801-900`), `SYS_CONVERT` 1,499 (`ai/generate_dataset.py:902-925`) | 2,111 / 3,092 | QBCore drug lab — the only QBCore build |
| **Total** | **27 / 22 / 5** | | | train 20,152 tokens, val 5,831; longest row 3,092 = the scripts val row (`ai/data/scripts_val.jsonl:1`); longest training row 2,934 (`ai/data/scripts_train.jsonl:2`) | |

Token counts use the Llama 3.1 chat template as `train.py` renders it; the template also injects "Cutting Knowledge Date / Today Date" lines into every system turn. No row reaches `train.py`'s default `--max-seq` of 4096 (`ai/train.py:39`). `SYS_SCRIPT` alone is 1,758 tokens.

**The embedded system prompts.** The four creative prompts all say "GTA 6" (`ai/generate_dataset.py:24`, `ai/generate_dataset.py:35`, `ai/generate_dataset.py:46`, `ai/generate_dataset.py:57`) and each fixes six `##` headers. `SYS_SCRIPT` has a one-question interaction protocol (`ai/generate_dataset.py:807-817`), a QBCore + ox stack default (`ai/generate_dataset.py:819-821`), the `=== file ===` output format (`ai/generate_dataset.py:823-839`), a manifest rule that says **`game 'gtav'`** (`ai/generate_dataset.py:841`), "NOT Citizen.CreateThread" (`ai/generate_dataset.py:849`), security rules (`ai/generate_dataset.py:865-874`) and an anti-tamper rule (`ai/generate_dataset.py:894-900`). `SYS_CONVERT` maps ESX ↔ QBCore (`ai/generate_dataset.py:902-925`).

**One short example per file** (fields cut at ~110 characters; exactly as the files write them):

`ai/data/gang_lore.jsonl:3`
```json
{"messages": [{"role": "system", "content": "You are an expert GTA 6 roleplay server writer and worldbuilder.\nCreate immersive, detailed gang/faction lore …[cut, 435 chars]"}, {"role": "user", "content": "Create lore for a Biker gang called 'Iron Cross MC' in Industrial. Tone: Gritty."}, {"role": "assistant", "content": "## Origin\nIron Cross MC was chartered in 1989 by **\"Diesel\" Ray Kowalski**, a former army mechanic who came ho…[cut, 2332 chars]"}], "tags": []}
```

`ai/data/missions.jsonl:1` (also the missions val row)
```json
{"messages": [{"role": "system", "content": "You are an expert GTA 6 roleplay mission designer.\nCreate thrilling, detailed missions for RP servers set in a…[cut, 370 chars]"}, {"role": "user", "content": "Design an Easy difficulty Delivery mission for 1 player. Setting: Port warehouse to Airport."}, {"role": "assistant", "content": "## Mission Briefing\nSimple enough on paper: pick up a sealed crate from Warehouse 7 at the South Port, sign no…[cut, 1862 chars]"}], "tags": []}
```

`ai/data/npcs.jsonl:3`
```json
{"messages": [{"role": "system", "content": "You are an expert GTA 6 roleplay character writer.\nCreate memorable, layered NPC characters for RP servers.\nAl…[cut, 371 chars]"}, {"role": "user", "content": "Create an NPC with the role of Shop Owner. Personality: Friendly. Backstory depth: Short."}, {"role": "assistant", "content": "## Character Profile\n**Name:** Gloria \"Glo\" Mendez\n**Age:** 52\n**Appearance:** Round-faced, silver streaks in …[cut, 2163 chars]"}], "tags": []}
```

`ai/data/businesses.jsonl:4`
```json
{"messages": [{"role": "system", "content": "You are an expert GTA 6 roleplay worldbuilder specialising in business lore.\nCreate detailed business profiles…[cut, 409 chars]"}, {"role": "user", "content": "Create a business profile for a Nightclub that is a criminal front, owned by the 'Iron Saints' gang."}, {"role": "assistant", "content": "## Business Overview\n**Name:** Arca Negra (The Black Arch)\n**Type:** Nightclub / Music Venue\n**Appearance:** A…[cut, 2932 chars]"}], "tags": []}
```

`ai/data/scripts.jsonl:4` (a conversion, the shortest scripts row)
```json
{"messages": [{"role": "system", "content": "You are the world's best FiveM Lua framework conversion expert.\nConvert Lua scripts perfectly between ESX, QBCore, and S…[cut, 1499 chars]"}, {"role": "user", "content": "Convert this ESX script to QBCore.\n\n```lua\nESX = nil\nTriggerEvent('esx:getSharedObject', function(obj) ESX = obj end)\n\nR…[cut, 619 chars]"}, {"role": "assistant", "content": "```lua\nlocal QBCore = exports['qb-core']:GetCoreObject()\n\nRegisterNetEvent('myshop:server:buyItem')\nAddEventHandler('mys…[cut, 1292 chars]"}], "tags": []}
```

`ai/data/scripts.jsonl:3` (the shortest script build)
```json
{"messages": [{"role": "system", "content": "You are the world's best FiveM Lua script developer for GTA roleplay servers, writing to 2026 production standards.\nFive…[cut, 7830 chars]"}, {"role": "user", "content": "Framework: ESX. Key features: MySQL, job check.\n\nScript description: A simple ATM script where players with the 'banker'…[cut, 219 chars]"}, {"role": "assistant", "content": "=== fxmanifest.lua ===\n-- fxmanifest.lua\nfx_version 'cerulean'\ngame 'gta5'\nlua54 'yes'\ndescription 'ESX Banker ATM Tool'…[cut, 3071 chars]"}], "tags": []}
```

Data-quality problems (Vice City settings against Los Santos serving prompts, script examples that break their own `SYS_SCRIPT`, a `config.lua` no manifest loads, an NUI `script.js` that does not parse, a conversion that trusts client prices) are listed in [Part C](#c1-training-data-and-the-fine-tune-pipeline).

### A2 train.py

`ai/train.py` (258 lines) runs a QLoRA fine-tune through Unsloth on the five `_train` files and evaluates on the five `_val` files.

| Setting | Value | Source |
|---|---|---|
| Base model (`--model`) | default `llama3` → `unsloth/Meta-Llama-3.1-8B-Instruct`; also `mistral` (mistral-7b-instruct-v0.3), `phi3` (Phi-3-mini-4k-instruct), `qwen-coder` (Qwen2.5-Coder-7B-Instruct), `qwen-coder-14b` (Qwen2.5-Coder-14B-Instruct) | `ai/train.py:26-28`, `ai/train.py:50-57` |
| Loading | `FastLanguageModel.from_pretrained(max_seq_length=--max-seq, dtype=None, load_in_4bit=True)` | `ai/train.py:87-92` |
| LoRA | r 32, alpha 64 (scale 2.0), dropout 0.05, bias none, rsLoRA off, targets q/k/v/o/gate/up/down, gradient checkpointing `"unsloth"`, random_state 42 | `ai/train.py:32-35`, `ai/train.py:96-109` |
| Trainable params (llama3, derived) | 83,886,080 ≈ 1.04 % of 8.03 B (32 layers × 2,621,440, from the cached `config.json`) | ESTIMATE |
| Batch | per-device 1 × grad-accum 8 = effective 8 | `ai/train.py:36-38`, `ai/train.py:159-160` |
| Epochs / LR / schedule | 3 / 1.5e-4 / cosine, warmup_ratio 0.05 | `ai/train.py:29-31`, `ai/train.py:41`, `ai/train.py:161-163`, `ai/train.py:169` |
| Optimizer / weight decay / seed | adamw_8bit / 0.01 / 42 | `ai/train.py:167-170` |
| Precision | bf16 if supported, else fp16 | `ai/train.py:164-165` |
| Sequence length | `--max-seq` 4096 (docstring example `--max-seq 4096` "for longer context" is already the default) | `ai/train.py:17`, `ai/train.py:39-40` |
| Logging / eval / save | logging 10 steps; eval and save every 50 steps; `save_total_limit` 3; `load_best_model_at_end` on `eval_loss`; `EarlyStoppingCallback(patience=3)` | `ai/train.py:42-43`, `ai/train.py:166`, `ai/train.py:172-188` |
| Data formatting | `tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)` → a `text` column. The comment says "ChatML"; for Llama it is the Llama 3 template | `ai/train.py:144-153` |
| Trainer | old-style `SFTTrainer(tokenizer=…, dataset_text_field="text", max_seq_length=…, dataset_num_proc=2, packing=False, args=TrainingArguments(…))` | `ai/train.py:190-201` |
| Output | `model.save_pretrained` + `tokenizer.save_pretrained` to `--output` (default `./rpforge_model`, relative to the **working directory**), plus `rpforge_meta.json`; checkpoints in `<output>/checkpoints` | `ai/train.py:44`, `ai/train.py:59`, `ai/train.py:171`, `ai/train.py:222-239` |
| GGUF | `--gguf` → `model.save_pretrained_gguf(<output>/gguf, tokenizer, quantization_method="q4_k_m")`, then only *prints* `ollama create rpforge -f <output>/gguf/Modelfile` | `ai/train.py:45-46`, `ai/train.py:244-252` |
| Requirements | `unsloth[colab-new]` from git HEAD, `torch>=2.1.0`, `transformers>=4.43.0`, `trl>=0.9.0`, `peft>=0.11.0`, `bitsandbytes>=0.43.0`, unpinned `xformers`; serve pins `fastapi==0.111.0`, `uvicorn[standard]==0.30.1` | `ai/requirements.txt:2-20` |

**Which settings are flags.** CLI flags (`ai/train.py:26-46`): `--model`, `--epochs`, `--lr`, `--lora-r`, `--lora-alpha`, `--lora-dropout`, `--batch-size`, `--grad-accum`, `--max-seq`, `--warmup-ratio`, `--eval-steps`, `--save-steps`, `--output`, `--gguf`. Hard-coded (change the file to change them): LoRA target modules, `bias="none"`, rsLoRA off and `random_state` 42 (`ai/train.py:96-109`); `logging_steps` 10 (`ai/train.py:166`); `adamw_8bit`, weight decay 0.01, cosine schedule, seed 42 (`ai/train.py:167-170`); `save_total_limit` 3 (`ai/train.py:174`); early-stopping patience 3 (`ai/train.py:188`); the 4-bit load (`ai/train.py:91`) and the GGUF quantisation `q4_k_m` (`ai/train.py:248`).

**What this data and these defaults produce** (derived; train.py was not run):

- 22 training rows ÷ effective batch 8 → 3 optimizer steps per epoch × 3 epochs = **9 steps** with the locally installed transformers 4.57.6, which rounds up; older releases floor-divide, giving 6 (external). Unsloth replaces the loop, so the exact count depends on versions.
- Warmup is 1 step. `logging_steps` 10, `eval_steps` 50 and `save_steps` 50 are never reached: no mid-training loss line, no evaluation during training, `EarlyStoppingCallback` cannot fire and `load_best_model_at_end` has nothing to load. transformers 4.57.6 still saves a checkpoint at `max_steps` (external). The only validation signal is the final `trainer.evaluate()` on 5 rows (`ai/train.py:217-219`).
- No completion-only collator: the loss covers system and user tokens too (inference from TRL's default). In the train split the assistant is 65.7 % of content tokens and the system prompts 30 %.
- `model.save_pretrained` on a PEFT model writes only the LoRA adapter (external).

**GPU, VRAM and time — ESTIMATES, default `llama3` base**

| | Value | Reasoning |
|---|---|---|
| Frozen 4-bit base | ≈ 5.7 GB | 16-bit embeddings + lm_head ≈ 2.1 GB, NF4 linear layers ≈ 3.6 GB |
| LoRA weights + grads + 8-bit Adam | ≈ 0.5–0.85 GB | 83.9 M params |
| Activations at the longest training row (2,934 tokens, `ai/data/scripts_train.jsonl:2`) | ≈ 1.5–3 GB | logits up to ≈ 1.5 GB in fp32; checkpointed inputs ≈ 0.8 GB. The 3,092-token val row (`ai/data/scripts_val.jsonl:1`) runs only in the forward-only final `trainer.evaluate()` at the default `--eval-steps 50` (`ai/train.py:217-219`) |
| **Peak** | **≈ 8–10 GB** (≈ 6.5–7.5 GB on typical rows) | 8 GB (the docstring minimum, `ai/train.py:7`) is borderline; 12 GB comfortable; `qwen-coder-14b` ≈ 13–16 GB |
| Repo's own VRAM claims (unverified, not ESTIMATES) | "NVIDIA GPU with 8+ GB VRAM (24 GB recommended for Qwen-Coder)" (`ai/train.py:7`); "Phi-3 Mini (4 GB VRAM)" (`ai/train.py:15`) | The docstring names no Qwen size; its usage line pairs `--model qwen-coder` with the 7B (`ai/train.py:13`). The 24 GB figure sits above this doc's 13–16 GB estimate for the 14B: plausible headroom, not a measured need |
| Training loop | T4 ≈ 4–8 min, RTX 4090 ≈ 1–1.5 min, A100 < 1 min | ≈ 2.9e15 FLOPs for 60,456 training tokens |
| End to end with `--gguf` | ≈ 10–25 min (4090/A100), ≈ 20–40 min (T4) | download, 16-bit merge, llama.cpp build, q4_k_m quantise (external) |

The repo's own figures are "10–90 minutes" (`ai/train.py:211`) and "15–60 minutes" (`README.md:104`). `train.py` checks nothing about the GPU; it only prints its name (`ai/train.py:203-207`).

### A3 From weights to the Ollama model rpforge

| Step | In the repo? | Where |
|---|---|---|
| Train LoRA adapter into `./rpforge_model` | Yes | `ai/train.py:222-239` |
| Export q4_k_m GGUF into `./rpforge_model/gguf` | Yes, with `--gguf` | `ai/train.py:244-249` |
| Write a Modelfile for that GGUF (TEMPLATE, stop tokens, `num_ctx`) | **MISSING.** `train.py` assumes Unsloth writes `gguf/Modelfile`; whether it does depends on the unpinned Unsloth version (external) | `ai/train.py:251`, `ai/requirements.txt:2` |
| Run `ollama create rpforge -f …/gguf/Modelfile` | **MISSING.** Only printed, by `train.py` and by serve.py's error message; no script runs it | `ai/train.py:250-252`, `ai/serve.py:347-350` |
| Evaluate the Ollama/GGUF model | **MISSING.** `evaluate.py` only loads through Unsloth | `ai/evaluate.py:159-171` |
| Pin the training stack | **MISSING.** Unsloth from git HEAD, TRL unbounded | `ai/requirements.txt:2-10` |
| Deploy the AI server | **MISSING.** No service in `render.yaml`, no `AI_SERVER_URL` | `render.yaml:25-76` |
| `rpforge_model/` and `*.gguf` | Gitignored; not present in the checkout | `.gitignore:32-33` |

The documented flow skips the `ollama create` step entirely: `README.md:97-101` goes from `train.py --gguf` straight to `serve.py --ollama --model rpforge`, and `CLAUDE.md:18` gives the same serve command.

**What the local `rpforge` actually is (machine observation).** The manifest `~/.ollama/models/manifests/registry.ollama.ai/library/rpforge/latest` has the model layer `sha256:ac9bc7a69dab…` (8,988,110,784 bytes) tagged `from: qwen2.5-coder:14b` — the same blob as stock `qwen2.5-coder:14b` — and no adapter layer. Its 8,840-byte system layer equals the `SYSTEM` block of the tracked repo-root `Modelfile` (`Modelfile:12-228`) and its params equal `Modelfile:3-10` (`num_ctx 16384`, temperature 0.2). A local model `fivem-expert` has exactly the same five layers. So the local `rpforge` is Qwen2.5-Coder-14B wrapped in a FiveM-scripting prompt, not train.py's output. The root `Modelfile` (`FROM qwen2.5-coder:14b`, `Modelfile:1`) is referenced by no script or doc.

**How today's `rpforge` is made.** Run at the repo root, `ollama pull qwen2.5-coder:14b && ollama create rpforge -f Modelfile` reproduces it (inference from identical layers: the manifest's model, template and license layers carry `from: qwen2.5-coder:14b` and match the stock `qwen2.5-coder:14b` manifest's; its system layer is `Modelfile:12-228` and its 129-byte params layer `Modelfile:3-10`). No script or doc runs this command. It is also the rollback for [A7](#a7-how-a-retrain-would-be-done) step 9.

When serve.py runs against it, serve.py sends its own system message and sampling options on every call (`ai/serve.py:356-371`), so only the Modelfile's `num_ctx 16384` still applies (external Ollama behaviour: a request's system message replaces the Modelfile `SYSTEM`).

`fivem-ai-bot/` is a different, standalone model named `fivem-bot`: `FROM qwen2.5-coder:14b`, temperature 0.3, `num_ctx 8192`, a QBCore prompt, built by `fivem-ai-bot/setup.sh:45`. It is prompt-only ("rewraps the system prompt + parameters", `fivem-ai-bot/README.md:101`) and not wired into the web app (`CLAUDE.md:121`).

**The docs disagree about which model runs.** `ai/serve.py:45-47` and `CLAUDE.md:9` say the live backend is Ollama `llama3.1`; the verify skill and `backend/tests/manual_verify_prompt_builder.py:7` use `llama3.1:latest`; `CLAUDE.md:18`, `README.md:61`, `README.md:100` and `AGENTS.md:18` start `--model rpforge`. Which one production runs cannot be told from the repo ([C5](#c5-uncertain--depends-on-the-live-server-or-external-versions)).

### A4 serve.py

`ai/serve.py` (869 lines) is a FastAPI app (`ai/serve.py:419`) started by `uvicorn.run(app, host="0.0.0.0", port=args.port)` (`ai/serve.py:869`). CORS allows every origin, method and header (`ai/serve.py:420`), and no route checks the caller. Its docstring still says it serves "the same 4 generator endpoints" on `localhost:8001` (`ai/serve.py:4-5`); it has 11 routes on all interfaces.

**Flags** (parsed at import time, `ai/serve.py:30-42`): `--model` (default `./rpforge_model`; an Ollama model name with `--ollama`), `--base-only`, `--ollama`, `--device auto|cuda|cpu`, `--port` (8001). The startup hook picks `OllamaBackend(args.model)` with `--ollama`, else `HuggingFaceBackend(args.model, args.base_only, args.device)` (`ai/serve.py:425-431`).

**Sampling per task** (`GEN_CONFIGS`, `ai/serve.py:189-241`; stop strings `ai/serve.py:243-246`):

| Task | temperature | top_p | top_k | repetition / repeat penalty | max new tokens | stop |
|---|---|---|---|---|---|---|
| script | 0.3 | 0.9 | 50 | 1.05 | 4096 | `=== END ===`, `\n\nHuman:`, `\n\nUser:` |
| convert | 0.2 | 0.9 | 50 | 1.05 | 3000 | `\n\nHuman:`, `\n\nUser:` |
| prompt (Prompt Builder) | 0.4 | 0.9 | 50 | 1.05 | 900 | none |
| lore / mission / npc / business | 0.8 | 0.92 | 60 | 1.15 | 1800 | none |

`/generate/from-prompt` overrides the length: brief 500, standard 1100, detailed 2000, extensive 2800 (`ai/serve.py:564`, `ai/serve.py:733`).

**The `--ollama` path** (`ai/serve.py:336-374`):

1. Startup probe `GET http://localhost:11434/api/tags` (timeout 3 s). Any exception raises "Ollama is not running…" and serve.py does not come up. The probe never checks that the named model exists (`ai/serve.py:343-350`).
2. Each call is `POST http://localhost:11434/api/chat` (hard-coded, no env override) with a 300 s timeout:
   ```json
   {"model": "<--model>", "messages": [{"role": "system", "content": "<system>"}, {"role": "user", "content": "<user>"}],
    "stream": false,
    "options": {"num_predict": N, "temperature": T, "top_p": P, "top_k": K, "repeat_penalty": R, "stop": [...]}}
   ```
   **No `num_ctx` is sent** (`ai/serve.py:363-370`), so the context size comes from the Ollama model or the host default.
3. The answer is `message.content.strip()` (`ai/serve.py:373-374`). Ollama applies the model's own chat template.

**The default HuggingFace path** (`ai/serve.py:255-333`): `--base-only` always loads `unsloth/Meta-Llama-3.1-8B-Instruct` and ignores `--model` (`ai/serve.py:260-263`); otherwise the `--model` path must exist (`ai/serve.py:264-270`). Unsloth loads with `max_seq_length=2048` (`ai/serve.py:276`) — training and evaluation use 4096 — with a transformers fallback (`ai/serve.py:282-295`). Stop strings are cut after decoding (`ai/serve.py:327-333`).

**Routes and their callers**

The backend reaches serve.py through `ai_generator._post` (`backend/ai_generator.py:69-83`; one shared `httpx.AsyncClient(timeout=300.0)`, `backend/ai_generator.py:66`), which has exactly seven callers (`backend/ai_generator.py:86-140`). LIVE would mean "a frontend page → backend → serve.py"; no route qualifies.

| Method + path | serve.py | Model call? | Caller chain | Class |
|---|---|---|---|---|
| POST `/generate/lore` | `ai/serve.py:475-490` | yes | `generate_gang_lore` (`backend/ai_generator.py:86-92`) ← POST `/generate/lore` (`backend/main.py:1493-1511`), 1 paid credit, refunded on failure | BACKEND-ONLY |
| POST `/generate/mission` | `ai/serve.py:493-508` (empty setting → `'Vice City'`, `ai/serve.py:497`) | yes | `generate_mission` (`backend/ai_generator.py:95-101`) ← `backend/main.py:1514`, 1 credit | BACKEND-ONLY |
| POST `/generate/npc` | `ai/serve.py:511-526` | yes | `generate_npc` (`backend/ai_generator.py:104-109`) ← `backend/main.py:1535`, 1 credit | BACKEND-ONLY |
| POST `/generate/business` | `ai/serve.py:529-543` | yes | `generate_business` (`backend/ai_generator.py:112-117`) ← `backend/main.py:1556`, 1 credit | BACKEND-ONLY |
| POST `/generate/classify` | `ai/serve.py:634-646` (keyword substring count) | **no** | `classify_description` (`backend/ai_generator.py:122-123`) ← `backend/main.py:1704-1715`, free, login + rate limit | BACKEND-ONLY |
| POST `/generate/build-prompt` | `ai/serve.py:661-690` (string template) | **no** | `build_optimized_prompt` (`backend/ai_generator.py:126-131`) ← `backend/main.py:1718-1729`, free | BACKEND-ONLY |
| POST `/generate/from-prompt` | `ai/serve.py:723-749` (`SYS_LORE`/`MISSION`/`NPC`/`BUSINESS`/`SYS_MIXED`) | yes | `generate_from_prompt` (`backend/ai_generator.py:134-140`) ← `backend/main.py:1732-1751`, 1 credit | BACKEND-ONLY |
| POST `/generate/expand-prompt` | `ai/serve.py:765-792` (Prompt Builder assembly, [B4](#b4-prompt_builder_specpy-and-servepy)) | yes | none in production since commit `8db2b9c` (2026-09-11) moved the backend's planner to Claude; reached only by `backend/tests/manual_verify_prompt_builder.py:47-54` (live) and `backend/tests/test_prompt_builder_spec.py:601-663` (stubbed backend) | TOOL-ONLY |
| POST `/generate/script` | `ai/serve.py:812-827` | yes | none; the backend's `/generate/script` uses Claude (`backend/main.py:1590`) | DEAD |
| POST `/generate/convert` | `ai/serve.py:830-852` | yes | none; the backend's converter uses Claude (`backend/main.py:1810`) | DEAD |
| GET `/health` | `ai/serve.py:855-857` (static; never probes Ollama) | no | none; the frontend warms up the backend's own `/health` (`backend/main.py:341-349`) | DEAD |

The four creative routes have one more problem: the last committed UI caller (`frontend/generator.html`) was deleted on 2026-07-07 (`4a68ea3`), and `backend/main.py:1482-1491` keeps them only "because existing history items reference them and external callers may still use them". The Dashboard only renders stored rows of those types (`frontend-react/src/pages/Dashboard.tsx:19-27`).

**When the local server is down.** `_post` turns a connection error into "Cannot reach local AI server at … Start it with: python ai/serve.py" and an HTTP error into "AI server error (…)" (`backend/ai_generator.py:76-83`). The charged routes catch any exception and call `_fail_no_charge`, which records a 0-credit row, refunds and answers HTTP 500 "AI generation failed. No credit was charged." (`backend/main.py:1501-1508`, `backend/main.py:1101-1116`). Classify and build-prompt answer 500 "Classification failed" / "Prompt build failed" (`backend/main.py:1711-1715`, `backend/main.py:1725-1729`), although their logic is pure Python in serve.py. These rows carry no `model`, so `/admin/costs` leaves them out.

### A5 Prompt drift

`generate_dataset.py` says its prompts "must match serve.py exactly" (`ai/generate_dataset.py:22`); serve.py says they "have drifted … on purpose (2026-07-08 quality fixes). That only matters if you re-run the fine-tune — the live backend is Ollama llama3.1" (`ai/serve.py:45-47`). `CLAUDE.md:118` and `README.md:106-107` repeat that. All six prompt pairs differ today:

| Prompt | Trained on (`ai/generate_dataset.py`) | Served (`ai/serve.py`) |
|---|---|---|
| Lore | "GTA 6 … fictional GTA 6-style city … Use invented names for people and places", 435 chars (`ai/generate_dataset.py:24-33`) | "GTA V … Los Santos … use only real GTA V locations" + `WORLD_RULES`, 1,635 chars (`ai/serve.py:59-68`) |
| Mission | "GTA 6-style open world", 370 (`ai/generate_dataset.py:35-44`) | "Los Santos open world" + `WORLD_RULES`, 1,556 (`ai/serve.py:70-79`) |
| NPC | no setting, trailing spaces after one header, 371 (`ai/generate_dataset.py:46-55`) | "Los Santos" + `WORLD_RULES`, 1,572 (`ai/serve.py:81-90`) |
| Business | "GTA 6-style city", 409 (`ai/generate_dataset.py:57-66`) | "Los Santos" + `WORLD_RULES`, 1,586 (`ai/serve.py:92-101`) |
| `WORLD_RULES` | absent | Rule 1: real Los Santos / Blaine County locations only, "NEVER invent fictional cities"; distinct first names; end after the last section; no clichés (`ai/serve.py:51-57`) |
| Script | 7,830 chars: question mode, ox stack, `game 'gtav'`, "NOT Citizen.CreateThread" (`ai/generate_dataset.py:801-900`) | 2,202 chars: four fixed files, "Citizen.CreateThread for all loops", "Never refuse a request" (`ai/serve.py:103-146`) |
| Convert | no `grade_label` line; "Any call you cannot convert:" (`ai/generate_dataset.py:902-925`) | adds `xPlayer.job.grade_label → Player.PlayerData.job.grade.name`, "cannot convert automatically" (`ai/serve.py:156-180`) |
| Mixed (`SYS_MIXED`) | no training data | `ai/serve.py:550-553` |
| Prompt Builder (`/generate/expand-prompt`) | no training data | assembled from `ai/prompt_builder_spec.py` |

**When and why.** At the first commit (`97b6959`, 2026-04-15) the creative and script prompts were identical in both files. The GTA V rewrite, `WORLD_RULES` and the 7,830-char dataset `SYS_SCRIPT` all arrived in commit `3306468` (2026-07-29), whose message mentions none of it; no commit is dated 2026-07-08, so the "2026-07-08 quality fixes" were batched into that commit. The stated reason is quality fixes for observed failures in real outputs (`ai/serve.py:49-50`). The dataset has not changed since.

**Consequences.**

- If the served model is a fine-tune built from this data (`--model rpforge` as `README.md:98-100` suggests), it is served a system prompt it never saw, whose rule 1 contradicts its training targets: 11 of the 22 creative rows mention "Vice City" (13 mentions in all; in the full files `ai/data/{gang_lore,missions,npcs,businesses}.jsonl`), 9 of the 18 rows in the `*_train.jsonl` split do (11 mentions there), and none mentions Los Santos, Vinewood or Sandy Shores (re-counted). The note "only matters if you re-run the fine-tune" has it the wrong way round: the drift matters whenever an already-trained fine-tune is served, and re-running on the current dataset reproduces it.
- serve.py contradicts itself: an empty mission setting becomes `'Vice City'` (`ai/serve.py:497`) under a rule that says to pick a real Los Santos district (`ai/serve.py:54`).
- If the served model is stock `llama3.1` (what serve.py's comment says), the dataset and `train.py` have no effect on output at all.
- User wording also differs slightly: serve.py always writes "Design a …" and "for a …" (`ai/serve.py:496`, `ai/serve.py:533`) where three dataset rows say "an" (only one of them, the Extreme Hit Contract mission, is in the train split, `ai/data/missions_train.jsonl:4`; the Easy Delivery mission, `ai/data/missions_val.jsonl:1`, and the Auto Shop business, `ai/data/businesses_val.jsonl:1`, are the val rows); script requests say "Key features to include:" (`ai/serve.py:814`) against "Key features:" in the data (`ai/generate_dataset.py:934`). From-prompt's request shape, `SYS_MIXED` and the Prompt Builder have no training rows at all.
- `evaluate.py` scores with the dataset prompts, not the served ones ([A6](#a6-evaluatepy)).

### A6 evaluate.py

`ai/evaluate.py` (307 lines) loads a model **in-process** through Unsloth and scores its answers to the five `*_val.jsonl` rows. It has no HTTP client and no Ollama path, so it never talks to serve.py.

**How it gets output.** `UnslothGenerator` loads `--model` (default `./rpforge_model`, relative to the working directory) or, with `--base-only`, always `unsloth/Meta-Llama-3.1-8B-Instruct` (`ai/evaluate.py:159-171`). It sends each val row's own system and user text (`ai/evaluate.py:266-269`) with `top_p=0.9`, `do_sample = temperature > 0`, no top_k, no repetition penalty, no stop strings and no seed (`ai/evaluate.py:183-191`). Scripts use `--temperature` (0.3) and `--max-tokens` (3500); the other categories use `max(--temperature, 0.7)` and 1800 tokens (`ai/evaluate.py:46-48`, `ai/evaluate.py:207-214`).

**What it scores**

| Category | Check | Pass rule | Source |
|---|---|---|---|
| scripts | Splits on `=== name ===` (last block runs to end of text); every `.lua` through `luac -p` (5 s timeout); manifest needs `fx_version '…'` and `game 'gta5'`; `has_installation` by regex | `passed = has_all_four (root fxmanifest/config/server/client.lua) and all_lua_valid and fx_ok`; `has_installation` is reported but not part of `passed` | `ai/evaluate.py:69-129` |
| gang_lore, missions, npcs, businesses | Six expected header names as case-insensitive substrings anywhere | all found and `len(response) > 400` | `ai/evaluate.py:132-149` |

Summaries: `pct_all_four_files`, `pct_all_lua_valid`, `pct_fxmanifest_valid`, `pct_has_installation`, `pct_passed` for scripts; `pct_all_headers`, `header_coverage = 100·Σfound/Σexpected`, `avg_length_chars` for the rest (`ai/evaluate.py:217-243`). Worked example: a 2,100-char lore answer missing "Recruitment Rules" gives `pct_all_headers 0.0`, `header_coverage 83.3`, `avg_length_chars 2100`.

**How to run it** (from the repo root, on a Linux/WSL box with an NVIDIA GPU and `pip install -r ai/requirements.txt`; serve.py and Ollama are not needed; `luac` optional):

```bash
python ai/evaluate.py --model ./rpforge_model --report eval_report.json   # the fine-tune
python ai/evaluate.py --base-only --report baseline.json                  # Llama 3.1 8B baseline
python ai/evaluate.py --categories scripts
```

**Does it still work?** It runs on its own terms — its data, scorers and flags agree with each other — but it measures the training setup, not what is served:

- It cannot load an Ollama model, and the served prompts (GTA V + `WORLD_RULES`) and sampling (creative temperature 0.8, top_k 60, repetition 1.15) differ from what it uses.
- Each category has one val row, so every pass rate is 0 or 100.
- `run()` returns 0 whatever the scores (`ai/evaluate.py:303`); it gates nothing, and nothing in the repo runs it (only the hint at `ai/train.py:256`).
- It cannot run on this Mac: Unsloth is not installed in any local Python, there is no `rpforge_model/`, and the local `luac` is Lua 5.5.1, which rejects valid FiveM Lua (backtick hashes, `+=`).

Further scorer defects are in [C3](#c3-evaluatepy).

### A7 How a retrain would be done

Commands are written for the repo root. Steps marked **MISSING** do not exist in the repo and would have to be added.

1. **Machine.** Linux or WSL with an NVIDIA GPU, ≥ 12 GB VRAM recommended for the default base (ESTIMATE, [A2](#a2-trainpy)), Python 3.10+ (`ai/train.py:6-8`), ≈ 30–45 GB free disk for the HF cache, the 16-bit merge and the GGUF (ESTIMATE).
2. **Environment.** `python3 -m venv ai/.venv && . ai/.venv/bin/activate && pip install -r ai/requirements.txt` (`ai/.venv` is ignored by `.gitignore:23`). Do not install this into the backend's environment: it pins the FastAPI/uvicorn versions the backend moved off for security advisories ([C2](#c2-servepy-and-the-local-server)). **MISSING:** pin Unsloth, TRL, transformers and xformers to a known-good set; the trainer call uses the old `SFTTrainer` keyword style (`ai/train.py:190-201`).
3. **Fix the data (recommended, MISSING).** Align the dataset's system prompts with serve.py's (`ai/generate_dataset.py:24-66`, `ai/generate_dataset.py:801-925` vs `ai/serve.py:51-180`), change `game 'gtav'` to `'gta5'` (`ai/generate_dataset.py:841`), fix the broken script examples ([C1](#c1-training-data-and-the-fine-tune-pipeline)), and add examples — more than 10 per category, or `val_fraction` never applies.
4. **Regenerate.** `python ai/generate_dataset.py` rewrites the 15 tracked files in `ai/data/` (`ai/generate_dataset.py:1487-1505`).
5. **Train.** `python ai/train.py --model llama3 --gguf` (or `--model qwen-coder-14b` to stay on the Qwen family the local `rpforge` uses). At 22 rows add e.g. `--eval-steps 1 --save-steps 1` so evaluation and early stopping can act at all (transformers requires `save_steps` to be a multiple of `eval_steps` with `load_best_model_at_end`; external). Output: `./rpforge_model/` (adapter, tokenizer, `rpforge_meta.json`, checkpoints) and `./rpforge_model/gguf/` (q4_k_m).
6. **Evaluate.** `python ai/evaluate.py --model ./rpforge_model --report eval.json` and the `--base-only` baseline (valid only for `--model llama3`).
7. **Modelfile (MISSING if Unsloth did not write one).** `FROM ./<file>.gguf`; a `TEMPLATE` copied from `ollama show llama3.1 --modelfile` (or the Qwen one); the base's stop tokens (`<|eot_id|>` for Llama 3, `<|im_end|>` for Qwen); `PARAMETER num_ctx 8192` (or the 16384 the root Modelfile uses, `Modelfile:6`). serve.py never sends `num_ctx` (`ai/serve.py:363-370`), and the shared `/generate/expand-prompt` route needs ≈ 4.3k tokens for a QBCore ECONOMIC plan (≈ 3.4k prompt + `num_predict` 900, `ai/serve.py:211`; [B4](#b4-prompt_builder_specpy-and-servepy)), so 4096 would truncate it; serve.py's `/generate/script` alone asks for 4,096 output tokens (`ai/serve.py:195`). Training at `--max-seq 4096` (`ai/train.py:39`) does not cap the context at inference. No `SYSTEM` is needed: serve.py always sends one. Then `ollama create rpforge-ft -f rpforge_model/gguf/Modelfile`. Use a new name first: `ollama create rpforge` (what `ai/train.py:251` prints) would overwrite today's prompt-wrapped Qwen `rpforge`.
8. **Serve and smoke-test.** `python ai/serve.py --ollama --model rpforge-ft` (port 8001); `curl localhost:8001/health` only proves serve.py is up ([A4](#a4-servepy)). To see the new model answer, call a model-backed route directly (no backend, no credits):
   ```bash
   curl -s -X POST http://localhost:8001/generate/lore -H 'Content-Type: application/json' \
     -d '{"name":"Iron Cross MC","zone":"Sandy Shores","style":"Biker","tone":"Gritty"}'
   ```
   (`LoreReq`, `ai/serve.py:436-440`; route `ai/serve.py:475-490`). The one existing live check against an Ollama-served model also works here: `python3 backend/tests/manual_verify_prompt_builder.py` (free; posts to `$AI_SERVER_URL/generate/expand-prompt`, `backend/tests/manual_verify_prompt_builder.py:24`, `backend/tests/manual_verify_prompt_builder.py:47-54`; see [C4](#c4-claude-side-checked-here-against-the-code) item 45 for what it does not test).
9. **Wire.** `AI_SERVER_URL=http://localhost:8001` in `backend/.env` (`backend/.env.example:2`). The backend reads it once at import (`backend/ai_generator.py:63`), so **restart the backend** after setting it. Then, as a verified user with a paid credit:
   ```bash
   curl -X POST http://localhost:8000/generate/lore -H "Authorization: Bearer $JWT" -H 'Content-Type: application/json' \
     -d '{"name":"Iron Cross MC","zone":"Sandy Shores","style":"Biker","tone":"Gritty"}'
   ```
   (`LoreRequest`, `backend/main.py:456-460`; `gen_lore`, `backend/main.py:1493-1511`; 1 paid credit, refunded on failure). Then `ollama cp rpforge-ft rpforge`, which overwrites today's prompt-wrapped Qwen `rpforge`; to roll back, re-run the command in [A3](#a3-from-weights-to-the-ollama-model-rpforge) (`ollama create rpforge -f Modelfile` at the repo root), or keep a copy first with `ollama cp rpforge rpforge-qwen-prompt`.

**What a retrain would and would not change**

| Would change | Would not change |
|---|---|
| Text from serve.py's model-backed routes, and only once serve.py is pointed at the new model name: the backend's deprecated `/generate/lore`, `/mission`, `/npc`, `/business`, `/from-prompt` (no UI caller), and serve.py's own `/generate/script`, `/generate/convert`, `/generate/expand-prompt` (no production caller) | Everything the web app does: chat plans, builds, updates, screenshot builds, converts, fixes, the legacy Claude routes ([Part B](#part-b--the-claude-side)) |
| | `/generate/classify` and `/generate/build-prompt` (no model call) |
| | `ai/prompt_builder_spec.py`, `ai/prompts/*.md` (Claude reads these, not the weights) |
| | Credits, pricing, tiers, verification |
| | `fivem-bot` (fivem-ai-bot) and `fivem-expert`, unless overwritten by name |

---

## Part B — the Claude side

### B1 ai/ files Claude uses and never uses

The backend never changes `sys.path`; every path is built from the module's own file. `prompt_builder_spec.py` is loaded lazily with `importlib.util.spec_from_file_location` behind `lru_cache(maxsize=1)` and never put in `sys.modules` (`backend/ai_generator.py:143-149`). A broken `prompt_builder_spec.py` therefore does not stop the backend; plans and fixes fail per request (`lru_cache` does not cache the exception). Render installs only `backend/requirements.txt` (`render.yaml:28`, `render.yaml:32`), which is enough because `prompt_builder_spec.py` imports only the standard library (`ai/prompt_builder_spec.py:23-25`).

| `ai/` file | Size | Used by Claude? | Loaded at | Request kinds |
|---|---|---|---|---|
| `prompt_builder_spec.py` | 48,738 B | **Yes** | `backend/ai_generator.py:143-149` | plan (whole assembly, [B3.1](#b31-plan--first-plan-and-revision)); fix (API slice via `framework_api_reference`, `backend/ai_generator.py:1876`) |
| `prompts/scriptforge_compact.md` | 11,334 B | **Yes** | `backend/script_prompt.py:9`, `backend/script_prompt.py:107-109` (+ framework profile `_PROFILES`, `backend/script_prompt.py:11-95`) | build, update, screenshot build, their retry; the benchmark |
| `prompts/nui_design.md` | 7,574 B | **Yes** | whole: `backend/script_prompt.py:112-118`; `### Directions` slice: `ai/prompt_builder_spec.py:699-715` | whole: UI builds, updates, screenshot builds; slice: UI and screenshot plans |
| `prompts/scriptforge_fix.md` | 4,438 B | **Yes** | `backend/ai_generator.py:1858`, `backend/ai_generator.py:1866-1879` | fix and its retry |
| `prompts/scriptforge_system.md` | 122,197 B | **Yes** | whole: `backend/ai_generator.py:663-677` (no framework profile set); `## FRAMEWORK API REFERENCE` slices: `ai/prompt_builder_spec.py:592-643` | whole: every convert and the legacy `/generate/script/chat`; slices: plans and fixes. Never a build |
| `serve.py` | 35,969 B | No (reached only over HTTP by the legacy routes) | — | — |
| `train.py`, `generate_dataset.py`, `evaluate.py` | 11,190 / 101,409 / 12,539 B | No | nothing in `backend/`, `benchmarks/` or `tools/` references them | — |
| `data/*.jsonl` | 15 files | No | `ai/train.py:117-129`, `ai/evaluate.py:198-199` only | — |
| `requirements.txt` | 414 B | No | — | — |
| weights (`rpforge_model/`, `*.gguf`) | not in repo | No | — | — |

Inside `prompt_builder_spec.py` the Claude side never uses `classify_resource_type` (serve.py's entry point; the planner uses `classify_requests`), `CHOOSE_TYPE` (computed at import, read by nobody, `ai/prompt_builder_spec.py:793`) or `RESOURCE_TYPES` directly ([B4](#b4-prompt_builder_specpy-and-servepy)).

### B2 Shared machinery

#### B2.1 Tiers

| Tier key (label) | Model | Credits | Effort sent | `max_tokens` (whole generation, shared with the retry) | Trial-payable | Fix brackets (code bytes → credits) | Fix `max_tokens` |
|---|---|---|---|---|---|---|---|
| `standard` (Standard) | `claude-sonnet-5-5` | 1 | `output_config={"effort": "low"}` | 32768 | yes | ≤ 60,000 → 1; ≤ 250,000 → 2 | 16384 |
| `advanced` (Advanced) | `claude-opus-4-8` | 4 | none (no `output_config`) | 64000 | no | — (`fix: null`) | — |
| `pro` (RPForge 2.0) | `claude-opus-5-5` | 8 | `output_config={"effort": "medium"}` | 128000 | no | ≤ 60,000 → 4; ≤ 250,000 → 6 | 49152 |
| planner (not a tier) | `claude-sonnet-4-6` (`PLAN_MODEL`) | 0 in chat (1 via legacy `/generate/expand-prompt`) | none | first plan 4096; revision `min(8192, max(4096, ceil(len(prev)/3) + 2048))` | — | — | — |

Sources: `backend/model_tiers.py:87-99`, `backend/model_tiers.py:259-262`; `backend/ai_generator.py:304`, `backend/ai_generator.py:314-330`. `GET /models/tiers` (public) returns `{credits, label, model, trial, fix}` per tier (`backend/main.py:2708-2719`); the page prices everything from it.

- **Retry budget** (`retry_max_tokens`, `backend/model_tiers.py:185-196`): `used` = the first call's output tokens (or half the budget if unknown); the retry gets `budget − used` only when that is ≥ `used`. Standard: first call 12,000 → retry 20,768; 17,000 → no retry; unknown → 16,384. So a first call that writes more than half the budget never gets a correction.
- **No temperature anywhere.** All three tier models are in `NO_SAMPLING_PARAM_MODELS` (`backend/model_tiers.py:108-111`); `_TEMPERATURE = 0.2` (`backend/ai_generator.py:339`) is sent only to other models. The planner never sends one either.
- **No `thinking` field is ever sent** (grep). Per the repo's comments Sonnet 5.5 thinks by default, Opus 5.5 always thinks, and `{type: "disabled"}` is a 400 for both; thinking is billed as output and shares `max_tokens` (`backend/model_tiers.py:65-86`).
- **Prices** (USD per 1M tokens, input / output / cache read / cache write, `backend/model_tiers.py:128-134`): Sonnet 5.5 2 / 10 / 0.20 / 2.50; Sonnet 4.6 3 / 15 / 0.30 / 3.75; Opus 4.8 5 / 25 / 0.50 / 6.25; Opus 5 (legacy rows) 5 / 25 / 0.50 / 6.25; Opus 5.5 4 / 20 / 0.20 / 5.00.

#### B2.2 How a call is built

`_claude_complete` (`backend/ai_generator.py:1081-1128`) and `_claude_stream` (`backend/ai_generator.py:1157-1208`) build the same request:

1. `max_tokens` = the caller's value or `model_max_tokens(model)` (unknown model → 16384, `backend/model_tiers.py:175-182`).
2. `kwargs = {model, max_tokens, system, messages}`; `system` = the caller's, else `_load_system_prompt()` ([B2.3](#b23-system-blocks-and-cache-breakpoints)).
3. `temperature` only if `model_supports_temperature` (never for the tiers).
4. `output_config = {"effort": …}` when the tier sets one.
5. **Streaming.** `_claude_stream` always calls `client.messages.stream` and yields `chunk`, `file_start` (a completed `=== name ===` line) and one `final {raw, truncated, usage}`. `_claude_complete` streams via `messages.stream().get_final_message()` when `max_tokens > 21333` (`_NONSTREAMING_MAX_TOKENS`, `backend/ai_generator.py:338`) or an effort is set, else `messages.create` (`backend/ai_generator.py:1113-1119`). With the current tiers every call streams (inference by arithmetic: Standard and Pro set an effort; Advanced's retry budget is always ≥ 32,000).
6. **Refusal.** `stop_reason == "refusal"` raises `UnusableOutputError` (`_raise_if_refused`, `backend/ai_generator.py:1071-1078`; called at `backend/ai_generator.py:1122`, `backend/ai_generator.py:1201`). In a stream it happens before `final`, so the commit point is never reached and the run is refunded.
7. **Logging.** `scriptforge.call model= stop_reason= input= output= cache_read= cache_write= max_tokens= effort=` (`backend/ai_generator.py:976-994`).
8. **Spend tracking.** Every accepted call registers with the run's `Spend` (a ContextVar, `backend/ai_generator.py:1013-1068`): a finished call contributes its usage; a call cut short contributes `current_message_snapshot.usage` (input and cache tokens; output undercounted) and the stop reason `"interrupted"`. `track_spend()` is started by `_sse_response`'s pipeline task (`backend/main.py:1294`), the chat planner (`backend/main.py:2055`) and the non-streaming legacy routes (`backend/main.py:1588`, `backend/main.py:1643`, `backend/main.py:1768`, `backend/main.py:1808`).

Text: `_claude_stream`'s `raw` is the concatenation of every text delta (`backend/ai_generator.py:1191-1193`); `_claude_complete` returns the first text block, skipping thinking blocks (`_first_text`, `backend/ai_generator.py:963-973`).

#### B2.3 System blocks and cache breakpoints

`_load_system_prompt` (`backend/ai_generator.py:644-677`) has two modes, chosen by the ContextVars that `_prompt_profile(framework, nui, images)` sets (`backend/ai_generator.py:577-591`). Only `generate_script` and `_stream_script` enter `_prompt_profile` (`backend/ai_generator.py:1446`, `backend/ai_generator.py:1459`), and the correction retry runs inside the same `with`, so it sees identical blocks.

| Call | Block 1 (`cache_control: ephemeral`) | Block 2 (`cache_control: ephemeral`) | Block 3 (no `cache_control`) | Breakpoints |
|---|---|---|---|---|
| Build / update (focused) | `scriptforge_compact.md` + "## Selected framework" + profile: QBCore 13,670 B, Qbox 13,108, ESX 13,151, Standalone 11,750 (`backend/ai_generator.py:647-649`) | `nui_design.md`, 7,574 B, only for a UI resource or with screenshots (`backend/ai_generator.py:652-654`) | `SCREENSHOT_RULE`, 241 chars, only with screenshots (`backend/ai_generator.py:353-355`, `backend/ai_generator.py:657-658`) | 1–2 |
| Convert, legacy `/generate/script/chat` | whole `scriptforge_system.md`, 122,197 B, cached in the module global `_system_blocks` (`backend/ai_generator.py:663-677`) | — | — | 1 |
| Fix | `fix_system_text(fw)`: `scriptforge_fix.md` + framework line + profile + "## Verified API reference" slice: QBCore 12,342 B, Qbox 10,628, ESX 10,718, Standalone 6,486 (`backend/ai_generator.py:1866-1883`) | — | — | 1 |
| Planner | a **plain string**, 7,688–16,938 B (normal) or up to 24,882 B (screenshot choice prompt), no `cache_control` (`backend/ai_generator.py:212-218`) | — | — | 0 |

No `cache_control` is ever placed on message content: the only markers in backend code are `backend/ai_generator.py:649`, `backend/ai_generator.py:654`, `backend/ai_generator.py:675`, `backend/ai_generator.py:1883`. Consequences: a retry pays the full input price for the first request, the first answer and the correction (except the cached system prefix); an update's previous files and a screenshot's image blocks are never cached; a plan is never cached. Placing `SCREENSHOT_RULE` after the last breakpoint keeps the two cached blocks shared with non-screenshot UI builds of the same framework.

#### B2.4 Verification

`_complete_validated` (`backend/ai_generator.py:1239-1361`) runs on every build, update, screenshot build, convert and legacy chat build:

1. `parse_script_output(raw)` splits `=== name ===` blocks (optionally behind `--`, `<!--`, `/*`, `//`), strips markdown markers, splits off INSTALLATION notes and merges duplicates; with no delimiter everything becomes `output.lua` (`backend/ai_generator.py:692-817`).
2. `validate_script_files` (the static validator) plus, with screenshots, `copied_screenshot_names` (`backend/ai_generator.py:1289-1291`).
3. `verify_pipeline.verify(files, framework, errors, title=…)` (`backend/verify_pipeline.py:175-186`), stages in report order:

| Stage | What runs | Skipped when | Blocks delivery? |
|---|---|---|---|
| validation | the validator's errors | never | yes, if any remain after the retry on otherwise usable, complete files |
| lint | Lua 5.4 compile via lupa on `lua_ast.to_lua54()` output (high + **blocking**); without lupa a Python parser, non-blocking; selene if `SELENE_PATH`/`selene` exists; `node --check` on JS (high); JSON parse (medium) (`backend/lua_lint.py:99-135`, `backend/lua_lint.py:138-142`, `backend/lua_lint.py:242-285`) | tools missing | only blocking compile errors; a compile error in a `.lua` the manifest never loads becomes low `lua-syntax-unloaded` (`backend/verify_pipeline.py:57-86`, `backend/verify_pipeline.py:132-134`) |
| security, nui, manifest | one `security_scan.analyse` call; 24 rules (15 security, 5 manifest, 4 nui; `backend/security_scan.py:47`) | nui: no `ui_page`, or no tree-sitter; all three: analyser exception (`backend/verify_pipeline.py:123-153`) | no |
| boot | FXServer in Docker (`backend/fxserver_boot.py:325-364`) | no fxmanifest; unless `RPFORGE_FXSERVER_BOOT` ∈ {1,true,yes,on}, `docker info` works, `FXSERVER_IMAGE` is present and `FXSERVER_LICENSE_KEY` set (`backend/fxserver_boot.py:81-115`); always for fixes | no |

4. **One correction retry** when there are validation errors, blocking errors or critical/high findings (at most `MAX_RETRY_FINDINGS` = 12, criticals first, `backend/verify_pipeline.py:46`, `backend/verify_pipeline.py:196-223`), the first output is not truncated and `retry_max_tokens` allows it (`backend/ai_generator.py:1296-1310`). The retry is `messages + [assistant raw, user _correction_message(...)]` (`backend/ai_generator.py:1222-1236`). A retry that raises (refusal included) leaves the first answer to be judged alone (`backend/ai_generator.py:1311-1314`).
5. **Pick.** `_attempt_score = (broken, validation + blocking count, critical, high, medium)`; lower wins and **a tie goes to the retry** (`backend/ai_generator.py:1211-1219`, `backend/ai_generator.py:1326-1333`; `backend/verify_pipeline.py:226-230`).
6. **Refuse.** Errors or blocking errors that remain on usable, complete files raise `UnusableOutputError` (`backend/ai_generator.py:1341-1348`). Findings alone never block. The report is stored as `output['verification']` (`backend/verify_pipeline.py:244-258`) and rendered into the README.

Then `_finish_script` refuses truncated output, output without `fxmanifest.lua` + 2 non-empty files, and incomplete output (`_incomplete_reasons`: truncation, a file ending mid-construct, a manifest file never produced) (`backend/ai_generator.py:1375-1425`), and appends the auto README (`backend/ai_generator.py:1364-1372`). Fixes run their own variant ([B3.6](#b36-fix-my-script)).

#### B2.5 Credit lifecycle

- **Hold.** `_reserve_credits(db, user, cost, tier)` (`backend/main.py:1002-1074`) debits in one conditional `UPDATE`. When `tier_accepts_trial(tier)` (Standard only) the trial bucket pays first (`trial_credits >= cost AND trial_expires_at > now`) and the function returns `True`; otherwise paid `credits >= cost`, returns `False`; otherwise 402 `trial_standard_only` (an active trial on a non-trial tier) or `insufficient_credits`. A hold comes whole from one bucket: a 2-credit Standard fix uses the trial only if it holds 2 (`backend/model_tiers.py:94-99`). Untiered legacy callers (lore/mission/npc/business/from-prompt/expand-prompt) always cost 1 paid credit (`backend/main.py:1499`, `backend/main.py:1520`, `backend/main.py:1541`, `backend/main.py:1562`, `backend/main.py:1739`, `backend/main.py:1766`). The chat takes its holds at `backend/main.py:2394` (build), `backend/main.py:2458` (convert) and `backend/main.py:2514` (fix); a plan takes none.
- **Keep.** `_save_generation(output not None)` sets `credits_charged = cost` and refunds nothing (`backend/main.py:1149`, `backend/main.py:1162-1168`).
- **Refund.** `_refund_credits(cost, trial=)` adds back to the bucket the hold came from (`backend/main.py:1077-1091`). Every release path passes `trial`.
- **The commit point** (paid streams, `_sse_response`, `backend/main.py:1212-1400`). The model generator runs in its own `pipeline` task (kept in `_STREAM_TASKS`). Each stream yields `("committed", None)` right after its first model call has streamed in full, before verification and the retry (`backend/ai_generator.py:1466`, `backend/ai_generator.py:1837`, `backend/ai_generator.py:2117`). The newest chunk and the `file_start`s after it are held back until the next chunk or the commit point (`backend/main.py:1306-1317`). A client that leaves **before** the commit point cancels the task (`backend/main.py:1446-1447`); **after** it, the run finishes on the server and is charged only if delivered (`backend/main.py:1448-1449`). `_SSEResponse` always closes the body (`backend/main.py:1475-1479`), and a body never read releases its hold through `_Relay` (`backend/main.py:1403-1426`). Runs write through their own session (`_stream_session`, `backend/main.py:1203-1209`).

| Outcome | Hold | Where | Row written | Usage recorded |
|---|---|---|---|---|
| delivered | kept | `_save_generation(result)` (`backend/main.py:1328-1331`), `charged = cost` (`backend/main.py:1149`) | yes, `credits_charged = cost` | `Spend`, else the result's usage |
| `UnusableOutputError` (truncated, incomplete, still invalid, refused, nothing changed …) | refunded | `backend/main.py:1339-1347` → `_save_generation(None)` → `_refund_credits` (`backend/main.py:1167-1168`) | yes, output NULL, 0 credits | `Spend`, else the error's usage |
| stream ended without a result / other exception before an outcome | refunded | no result `backend/main.py:1319-1326`; exception `backend/main.py:1352-1365`; both → `backend/main.py:1167-1168` | yes, 0 credits | `Spend` |
| client left before the commit point, or a server-side cancel | refunded (`abandon`) | relay cancels the task (`backend/main.py:1446-1447`) → `finally` (`backend/main.py:1367-1371`) → `abandon` refunds (`backend/main.py:1377-1394`, refund at 1383) | yes, 0 credits | `Spend` (cut-short calls: input/cache only) |
| body never read | refunded (`never_started`) | `_Relay.aclose` (`backend/main.py:1422-1426`) → `never_started` (`backend/main.py:1396-1398`) → `abandon` | yes, 0 credits | none |
| client left after the commit point | run finishes; charged only if delivered | `backend/main.py:1448-1449`, then one of the rows above | yes | `Spend` |
| failure between the hold and the stream (chat) | refunded | build `backend/main.py:2440`, convert `backend/main.py:2479`, fix `backend/main.py:2543` → `_release_chat_hold` (`backend/main.py:2547-2557`, refund at 2554) | no | no call made |
| process killed mid-run | **kept** (documented known limit; no automatic refund) | — | no | no |

#### B2.6 Cost accounting

- Each generation row stores `model`, `token_usage` and `credits_charged`; `_save_generation` logs `generation.billed type= tier= model= input= output= cache_read= cache_write= stop_reason= credits_charged= images=` (`backend/main.py:1182-1189`). Plans log the same line without `images=` (`_log_plan_billing`, `backend/main.py:2028-2037`).
- Cost = `usage_cost_usd(row.model, row.token_usage)` priced by the row's own model id (`backend/model_tiers.py:223-237`).
- `/admin/costs` (`backend/main.py:3682-3720` → `admin_metrics.cost_table`, `backend/admin_metrics.py:486-550`) buckets rows by `generation_kind`: `chat_plan` → "Free chat plans (overhead)", `fix` → `fix:<tier>`, `image_count > 0` → `screenshot:<tier>`, everything else (builds, updates, converts) → the tier row (`backend/admin_metrics.py:321-329`). Revenue = credits charged × `_price_per_credit_eur` (realised from paid purchases, else the mean per-credit pack price; `backend/main.py:3660-3679`); margin converts USD at `USD_TO_EUR` (env, default 0.86, `backend/admin_metrics.py:57`).
- `/admin/overview` attributes free plans to the next delivered chat build in the same conversation (`_attribute_plans`, `backend/admin_metrics.py:392-411`); red alerts: Standard over €0.30 per credit, RPForge 2.0 over €1.20 per generation, Advanced none (`backend/admin_metrics.py:350-357`); the plan-call ceiling is `usage_cost_usd(PLAN_MODEL, {output_tokens: 8192})` = $0.12288 (`backend/main.py:3904`).
- Rows from the legacy self-hosted routes have no `model` and are left out of `/admin/costs` (`backend/main.py:3700-3703`).

### B3 Traces

Every trace below starts at the chat endpoint `chat_send` (`backend/main.py:2560-2590`), whose shared gates run first, in order: `require_verified` (per-user `RL_GEN_USER_MAX` 30/60 s and per-IP `RL_GEN_IP_MAX` 60/60 s, then a verified email, `backend/main.py:372-379`, `backend/rate_limit.py:73-74`); conversation ownership (404); action ∈ plan/build/convert/fix; `image_ids` only with plan or build (400 `bad_images`); `_resolve_tier_or_400`; a 409 `busy` for build/convert/fix while a non-stale `pending` placeholder exists (`backend/main.py:2568-2581`). The frontend sends every turn as `{model: tier, ...body, framework}` through `streamTurn` → `streamSSE` to `/chat/conversations/{id}/message` (`frontend-react/src/pages/ScriptForge.tsx:249`; `frontend-react/src/lib/chat.ts:134-136`; `frontend-react/src/lib/api.ts:117-149`).

#### B3.1 Plan — first plan and revision

1. **Frontend.** Plan switch on (off by default) → `run({action:'plan', text, image_ids?}, {cost: 0})` (`frontend-react/src/pages/ScriptForge.tsx:315-317`). Send needs ≥ 3 characters, ≥ 10 with screenshots, and plans left (`frontend-react/src/components/chat/Composer.tsx:181-186`).
2. **`_chat_plan`** (`backend/main.py:2249-2317`): text ≥ 3 characters; screenshots checked (`_turn_images`, `backend/main.py:2153-2168`); hourly cap `PLAN_HOURLY_LIMIT` (default 10) then daily cap `PLAN_DAILY_LIMIT` (default 20), both 429 `plan_limit` counted from `chat_plan` rows in the DB (`backend/main.py:2254-2272`; `backend/chat_store.py:23-24`, `backend/chat_store.py:67-75`).
3. **First plan or revision.** If the thread already has a plan message of either role (`chat_store.latest_plan`, `backend/chat_store.py:188-193`) the turn revises it: `idea` = the message before the first plan, `revision` = this text, `classify_from` = every request so far + this one (`backend/main.py:2273-2289`).
4. Screenshots claimed, the user message written and the screenshots attached (`backend/main.py:2290-2297`); `images_for_turn` collects the screenshots since the last delivered build (`backend/main.py:2301`).
5. **A 0-credit `chat_plan` row is inserted before streaming** (`backend/main.py:2302-2313`), so a plan that is left mid-stream still counts toward the caps.
6. **`_plan_request`** (`backend/ai_generator.py:159-219`): translate Bulgarian (`to_english`); `floor` = the previous plan's `Resource type:` line; `resource_type = classify_requests(texts, floor)` — the max of (all requests together, the first request, the floor) (`ai/prompt_builder_spec.py:344-354`). User message = `build_user_message(...)` plus, for a revision, `_PLAN_REVISION_TEMPLATE` with the whole previous plan (`backend/ai_generator.py:152-156`, `backend/ai_generator.py:194-197`). `nui` from `latest_nui_need`, else the requests, else the previous plan (`backend/ai_generator.py:198-207`). System = `build_system_prompt(type, fw, nui=nui)` ([B4](#b4-prompt_builder_specpy-and-servepy)).
7. **Call** `stream_expand_script_prompt` → `client.messages.stream(**kwargs)`; kwargs are exactly `model, max_tokens, system, messages` (`backend/ai_generator.py:274-293`, `backend/ai_generator.py:212-218`).
8. **`_plan_result`** (`backend/ai_generator.py:222-260`): `max_tokens` stop → "the plan got too long…" (advice differs for first plan and revision); `refusal` → "the planner declined…"; empty → error; then `ensure_output_format` appends the three format lines and `with_type_line` puts `Resource type: <TYPE>` first.
9. **`_chat_plan_sse`** (`backend/main.py:2040-2129`): on success, updates the row (output, model, token usage), then writes the assistant `plan` message. On failure, a plan the provider never started writing deletes its row ("This attempt doesn't count…"); other failures keep it. A client that leaves still gets its spend written in `finally`. The plan uses the request's own session and closes it.
10. **Frontend.** The Plan card hides the type line and the format tail (`splitPlan`, `frontend-react/src/lib/plan.ts:19-33`) and puts them back on Generate (`joinPlan`).

`max_tokens` worked example: revising a 9,000-character plan → `ceil(9000/3) + 2048 = 5048`; a 16,000-character hand edit → 7382; ≥ 18,430 characters → 8192 (computed with `plan_max_tokens`).

| Kind | Model | Effort | max_tokens | System blocks + cache | verify_pipeline | Credits |
|---|---|---|---|---|---|---|
| First plan | `claude-sonnet-4-6` | none sent | 4096 | 1 plain string, 0 breakpoints | none | 0; caps 10/h and 20/day |
| Revision | same | none | `min(8192, max(4096, ceil(len(prev)/3)+2048))` | same; type never below the previous plan's | none | 0; same caps |
| Legacy `/generate/expand-prompt` (no UI caller) | same, non-streaming `messages.create` (`backend/ai_generator.py:263-271`) | none | 4096 | same | none | **1 paid credit** kept on success, refunded on failure (`backend/main.py:1754-1785`) |

#### B3.2 First build

1. **Frontend.** Plan off: `{action:'build', text, expected_credits, image_ids?}`; from a Plan card: `{action:'build', expected_credits, plan?}` where `plan` is sent only when the card was edited (`frontend-react/src/pages/ScriptForge.tsx:319-320`, `frontend-react/src/pages/ScriptForge.tsx:337-341`).
2. **`_build_spec`** (`backend/main.py:2320-2338`): an edited `plan` → that text; `text` with a previous plan → `"<latest plan>\n\nRequested change: <text>"`; `text` alone → the text; neither → the latest plan. The record messages are written only after the hold.
3. **Guards before the hold** (`backend/main.py:2341-2397`): empty or < 3 characters (400); `framework_mismatch` (409) when `chat_store.plan_framework(plan)` differs from the picked framework (`backend/main.py:2350-2365`); `price_changed` (409) when `expected_credits` ≠ `tier_credits(tier)` (`backend/main.py:2366-2368`, `backend/main.py:2137-2147`); screenshot checks; the edit decision ([B3.3](#b33-update-fresh-rebuild-and-rebuilt_from_plan)); screenshot claim; `_reserve_credits(..., tier=tier)` (`backend/main.py:2394`).
4. **After the hold** (`backend/main.py:2403-2438`): record messages, attach screenshots, add the `pending` placeholder, then `stream_generate_script(plan, framework, "", model=model, **extra)` wrapped in `_sse_response` with `_chat_on_finish` / `_chat_on_abort` hooks. Any exception here → `_release_chat_hold`.
5. **`stream_generate_script`** (`backend/ai_generator.py:1473-1497`): `_build_user_prompt` runs `preprocess_description` (translation, framework detection, UI/database hints) and builds "Framework: X. … Resource requirements … Script description: …" (`backend/ai_generator.py:904-949`); `nui = bool(images) or wants_nui_design(...)` (`backend/ai_generator.py:631-641`).
6. **`_stream_script`** (`backend/ai_generator.py:1452-1470`): inside `_prompt_profile`, streams the first call, yields `committed`, then `_finish_script` → `_complete_validated` ([B2.4](#b24-verification)).
7. **Outcome** through `_sse_response` ([B2.5](#b25-credit-lifecycle)). The hooks are `_chat_on_finish(run_db, …, "build")` and `_chat_on_abort`, wrapped by `_with_images_done` (`backend/main.py:2433-2435`). `_chat_on_finish` (`backend/main.py:2000-2018`) turns the `pending` placeholder into the `build` message (or the failure text) with `chat_store.resolve_pending`; `_sse_response` calls it through `_finish` (`backend/main.py:1278-1286`) right after `_save_generation` (`backend/main.py:1333`) and sends its `chat_message` in the `done` event, in place of `result` (`backend/main.py:1334-1338`). `_chat_on_abort` (`backend/main.py:2021-2025`) writes "cancelled" instead. The browser takes the `done` event in `streamTurn` (`frontend-react/src/pages/ScriptForge.tsx:249-252`), then re-reads the thread and shows the server's resolved message (`frontend-react/src/pages/ScriptForge.tsx:283-298`).

| Kind | Model | Effort | max_tokens (first / retry) | System blocks + cache | verify_pipeline | Credits |
|---|---|---|---|---|---|---|
| First build | tier model | Standard low, Advanced none, Pro medium | 32768 / 64000 / 128000; retry gets the remainder only if ≥ the first call's output | focused prompt [bp] + NUI module [bp] for a UI | full, boot opt-in; one shared retry | tier price held; kept on delivery; refunded on any failure or a cancel before the commit point |

#### B3.3 Update, fresh rebuild and rebuilt_from_plan

1. `latest = chat_store.latest_files(db, msgs)`: the files of the newest delivered **build** (never a convert or fix) (`backend/chat_store.py:253-264`). `prior = None if req.fresh else latest` (`backend/main.py:2377-2378`).
2. **`edit_budget`** (`backend/ai_generator.py:1540-1547`): `needed = Σ(len(content)+len(name)+10) / 3` over the files minus the auto README; `allowed = 0.7 × model_max_tokens`. Standard allows 22,937 tokens, Advanced 44,800, Pro 89,600.
   - Worked example (Standard): seven files of 66,400 characters plus names → 66,557 counted → needed 22,185 ≤ 22,937 → **update**. Add a 3,000-character `shared/items.lua` → 69,583 → 23,194 > 22,937 → **rebuilt_from_plan**.
3. **Update:** `stream_edit_script(prior, plan, …)` (`backend/ai_generator.py:1550-1567`): the user turn is `_EDIT_INSTRUCTIONS` with every current file as `=== name ===` blocks and the revised spec (`backend/ai_generator.py:1500-1507`); the resource's own `.html` turns on the NUI module when the text says nothing about UI (`backend/ai_generator.py:1563`). Same commit point, verification and retry.
4. **Rebuild:** `needed > allowed` → `prior = None`, `rebuilt_from_plan = True`, logged `chat.build too_large_to_update -> fresh build` (`backend/main.py:2380-2391`); then `stream_generate_script(spec, …)` like a first build at the same price. `fresh: true` does the same without the flag, but no frontend code sends it (only declared at `frontend-react/src/lib/chat.ts:89`).
5. `input_params` records `edit`, `rebuilt_from_plan` and `images` (`backend/main.py:2429-2431`). Nothing in the UI tells the user an "Update" became a rebuild.

| Kind | Model / effort | max_tokens | System blocks + cache | verify_pipeline | Credits |
|---|---|---|---|---|---|
| Update | tier's | tier budget; a first call writing > 50 % gets no retry, although `edit_budget` admits estimates up to 70 % | focused [bp] + NUI [bp]; the previous resource sits in the user turn, never cached | full; with screenshots, names already in the resource count as the user's | tier price, held at `backend/main.py:2394`, kept or refunded as in [B2.5](#b25-credit-lifecycle) (pre-stream release `backend/main.py:2440`) |
| Fresh / rebuilt_from_plan | tier's | tier budget | as a first build | as a first build | same price as the update it replaces |

#### B3.4 Convert — single file and whole resource

1. **Frontend.** Convert mode reads a `.zip` in the browser (`zipToBlocks`, `frontend-react/src/lib/chat.ts:199-217`: strips a wrapper folder, keeps `lua html css js json md sql cfg`, joins `=== name ===` blocks and flags > 250,000 characters as `tooLarge`, `frontend-react/src/lib/chat.ts:216`; the Composer refuses it, `frontend-react/src/components/chat/Composer.tsx:268-270`) or takes one pasted file. The price preview is `convertTier(code)`: ≥ 2 file headers → `advanced`, else `standard` (`frontend-react/src/lib/chat.ts:224-236`). Body: `{action:'convert', code, from_framework, text: note, model: tierKey, expected_credits}` (`frontend-react/src/pages/ScriptForge.tsx:343-346`).
2. **`_chat_convert`** (`backend/main.py:2445-2480`): code, source framework and source ≠ target required (400); `tier = _convert_tier(code)` — the requested model is ignored; `price_changed` (409); `_reserve_credits(tier=tier)` (`backend/main.py:2458`); user message "Convert X → Y[: note]"; `pending`; `stream_convert_script(code, source, target, model, note)`. `input_params` stores the length, not the code.
3. **Tier rule** (`backend/main.py:1788-1792`; `backend/ai_generator.py:1573-1598`): `_detect_convert_files` returns files when `_FILE_BLOCK_RE` finds ≥ 2 headers, parsed with `parse_script_output` and a wrapper folder stripped again with `resource_root_prefix`.
4. **Prompts** (`backend/ai_generator.py:1609-1698`): every conversion carries `_CONVERT_RULES` ("a framework port, not a rewrite"); a single file adds `_CONVERT_SINGLE_FILE_RULE` and is sent in a ```` ```lua ```` fence; a whole resource uses `_CONVERT_MULTI_INSTRUCTIONS` (cross-file consistency) plus a rule naming manifest files that were not uploaded (`_source_external_files`); the note is translated and inserted before the files (`_note_block`).
5. **Call.** No `_prompt_profile`, so the system prompt is the whole `scriptforge_system.md` ([B2.3](#b23-system-blocks-and-cache-breakpoints)). `_claude_stream`, then `committed` (`backend/ai_generator.py:1823-1837`).
6. **Finish** (`backend/ai_generator.py:1701-1781`): `_complete_validated(require_fxmanifest=False, framework=target, external_files=…)`; at least one non-empty file; `_incomplete_reasons` minus external files. Single file: files as written, **no README**. Whole resource: `_with_readme` with "Files From Your Original Resource", "Notes from the Generator" and "Verification", unless the output already has `README.md`.
7. **Back to the browser.** `_sse_response` keeps or refunds the hold ([B2.5](#b25-credit-lifecycle); a failure before streaming releases it at `backend/main.py:2479`). `_chat_on_finish(run_db, …, "convert")` (`backend/main.py:2476`; definition `backend/main.py:2000-2018`) resolves the `pending` placeholder into the `convert` message, which goes out as `chat_message` in the `done` event (`backend/main.py:1333-1338`); `_chat_on_abort` (`backend/main.py:2477`, `backend/main.py:2021-2025`) marks a pre-commit cancel. The browser reads it in `streamTurn` (`frontend-react/src/pages/ScriptForge.tsx:249-252`) and re-reads the thread (`frontend-react/src/pages/ScriptForge.tsx:283-298`).

| Kind | Model | Effort | max_tokens | System blocks + cache | verify_pipeline | Credits |
|---|---|---|---|---|---|---|
| Single file (< 2 blocks) | `claude-sonnet-5-5` | low | 32768, retry rule as builds | 1 block: whole `scriptforge_system.md` (122,197 B) [bp]; user turn uncached | full; boot skipped without a manifest | 1 (Standard), trial can pay; held at `backend/main.py:2458` |
| Whole resource (≥ 2 blocks) | `claude-opus-4-8` | none | 64000; the retry gets 64000 − used only if that is ≥ used (`backend/model_tiers.py:185-196`) | same single block | full; boot opt-in | 4 (Advanced), paid credits only: a trial never pays it, and paid credits ≥ 4 pay even while a trial is active. If paid credits are under 4, the 402 is `trial_standard_only` when a trial is active, else `insufficient_credits` (`backend/main.py:1035-1074`) |

Legacy converters without a UI caller: `/generate/convert` and `/convert/stream` (store the full source in `input_params` via `req.model_dump()`, `backend/main.py:1834`, `backend/main.py:1853`) and `/generate/convert/zip` (in-memory extraction, ≤ 60 files, ≤ 2,000,000 bytes of text, no 250,000-character cap; `backend/main.py:1857-1885`, `backend/zip_extract.py:27-31`). None of them checks source ≠ target.

#### B3.5 Screenshot build, and a plan made from a screenshot

1. **Browser.** A picked file (≤ 20 MiB) is decoded upright, its long side brought to 1568 px and re-encoded until it fits 5 MiB (PNG/GIF source: PNG, then WebP 0.9, JPEG 0.9, WebP 0.75, JPEG 0.75) (`frontend-react/src/lib/images.ts:7-17`, `frontend-react/src/lib/images.ts:107-117`; `frontend-react/src/lib/imageShrink.ts:21-83`). At most 2, with ≥ 10 characters of text, Generate mode only.
2. **Upload** `POST /uploads/images` (`backend/main.py:2613-2633`): body cap 5,306,880 bytes (`backend/main.py:180-182`); `RL_IMAGE_USER_MAX` 20 / `RL_IMAGE_IP_MAX` 40 per 600 s (`backend/rate_limit.py:99-100`); `image_upload.process_image` sniffs the type from the bytes, checks pixel caps (2^24; WebP 2^22) before decoding, strips all metadata, fits 1568 px and stores ≤ `MAX_OUTPUT_BYTES` 3,750,000 (`backend/image_upload.py:39-75`, `backend/image_upload.py:176-244`). Free. Stored in `uploaded_images` for 24 h unused, 23 h 30 min after the build that used it (`backend/image_store.py:31-33`).
3. **Build turn** ([B3.2](#b32-first-build) plus): `screenshot_needs_text` if no text message is recorded (an edited plan, or a bare build of the latest plan) (`backend/main.py:2369-2375`); `_turn_images` (≤ 2, ≥ 10 characters, owned, unsent); `image_store.claim` — one conditional UPDATE, all or none — right before the hold; a 402 releases the claim (`backend/main.py:2392-2397`).
4. After the hold: attach to the text message; `images_for_turn` = live screenshots since the last delivered build, newest 2 (`backend/image_store.py:162-173`); `extra = {images, own_words, plan_edits}` (`backend/main.py:2417-2423`); hooks wrapped by `_with_images_done` so the screenshots' 23 h 30 min clock starts when the build ends (`backend/main.py:2223-2246`).
5. **Model request.** `nui` forced on; user content = image blocks, `SCREENSHOT_TURN_NOTE`, prompt text (`backend/ai_generator.py:616-621`, `backend/ai_generator.py:1492-1493`); system blocks 1 + 2 cached + `SCREENSHOT_RULE` uncached ([B2.3](#b23-system-blocks-and-cache-breakpoints)). The note asks for a `SCREENSHOT NAMES:` line before the first file (`backend/ai_generator.py:371-380`).
6. **Names check** (`copied_screenshot_names`, `backend/ai_generator.py:534-575`): any listed name found in a file or path is a validation error, except the user's own words (`_wanted`, `backend/ai_generator.py:512-531`), names their plan edits added, names already in the resource being updated or rebuilt, generic UI/shop labels, FiveM platform names and game-world names. A copy rides the one retry; still present → `UnusableOutputError`, refunded. The retry re-sends the image blocks, uncached.
7. **Charging.** No surcharge: the price is `tier_credits(tier)` (`backend/main.py:2367`); `image_count` goes on the row and the billing line.

**Plan from a screenshot.** `_chat_plan` claims the screenshots after the caps. In `_plan_request`, images plus a type below ECONOMIC switch to choice mode: `resource_type = None`, `type_floor` = the words' type, system = `build_choice_system_prompt(fw, nui=True, floor)` (`_ROLE_TASK` + `_choose_type(floor)` + every template from the floor up), and `_PLAN_SCREENSHOT_NOTE` is appended to the user text (`backend/ai_generator.py:189-191`, `backend/ai_generator.py:208-216`; `ai/prompt_builder_spec.py:874-882`). `_plan_result` raises the planner's pick to the floor (`at_least`). A later "Generate" from that plan sends no `image_ids` but `images_for_turn` still finds the plan turn's screenshots — **if they are still live**: plans never call `mark_used`, so after 24 h from upload the build runs without images, `SCREENSHOT_RULE` or the names check, with no notice (`backend/main.py:2298-2301`; `backend/image_store.py:162-173`).

| Kind | Model | Effort | max_tokens | System blocks + cache | verify_pipeline | Credits |
|---|---|---|---|---|---|---|
| Screenshot plan | `claude-sonnet-4-6` | none | 4096 / revision formula | plain string, 0 bp; choice prompt QBCore with UI 19,992–24,882 B; images in the user turn, re-sent on every revision | none | 0; caps; plan billing line has no `images=` |
| Screenshot build | tier model | tier's | tier budget | focused [bp] + NUI [bp] + `SCREENSHOT_RULE` (uncached) | full + names check | tier price, no surcharge |

#### B3.6 Fix my script

1. **Browser** (`frontend-react/src/lib/fix.ts`): `readFixZip` (≤ 20 MiB) keeps safe paths; any `.fxap` → the exact escrow message; strips the wrapper folder; sends only code (`lua js html htm css json`, not in `stream/`, `node_modules/`, `.git/`, not minified) with its encoding, and only the **names** of everything else; refuses bytecode, escrow (`FXAP`/NUL), UTF-16; caps 300 files and 250,000 UTF-8 bytes (`frontend-react/src/lib/fix.ts:208-247`). Price = the first bracket ≥ code bytes from `/models/tiers` (`fixPrice`, `frontend-react/src/lib/fix.ts:344-350`). Body: `{action:'fix', model, text: note, error_text, source_name, files, other_files, expected_credits}` (`frontend-react/src/pages/ScriptForge.tsx:330-332`). Screenshots are not offered in Fix mode (`frontend-react/src/components/chat/Composer.tsx:394`, `frontend-react/src/components/chat/Composer.tsx:674`) and the server refuses them (`backend/main.py:2571-2573`).
2. **`_chat_fix`** (`backend/main.py:2487-2544`): tier ∈ `fix_tier_keys()` = standard, pro (400 `fix_tier`); error ≥ 10 characters (`FIX_ERROR_MIN_CHARS`), ≤ 8000 by schema; note ≤ 2000; `fix_input.prepare_fix_files` re-checks everything (safe paths ≤ 300 characters, ≤ 300 code files, ≤ 5000 other names, header bytes ≤ 24,000, code ≤ 250,000 bytes, escrow/bytecode/UTF-16) before any hold (`backend/fix_input.py:134-197`); `cost = fix_credits(tier, code_bytes)`; `price_changed`; framework = the user's pick, with `fix_input.detect_framework` as the stated reason; hold (`_reserve_credits`, `backend/main.py:2514`); `fix_request` message; `pending`; `stream_fix_script(...)`.
3. **Model request** (`backend/ai_generator.py:2095-2120`): one cached system block (`fix_system_text`); user turn = `build_fix_message` — framework (and why), the console error between `<<<`/`>>>`, up to 6 excerpts the error points at (≤ 6,000 B), the translated note, ≤ 60 not-sent names (≤ 3,000 B), then every code file as LF text without a BOM (`backend/ai_generator.py:1890-1916`). `_claude_stream(max_tokens=fix_max_tokens(tier), system=…, header_filter=_fix_header)`, then `committed`.
4. **Judge** (`_finish_fix` / `_judge_fix`, `backend/ai_generator.py:1968-2056`): baseline `static_report` of the untouched resource; `fix_edits.parse_fix_response` + `apply_fix` (whole-line SEARCH/REPLACE, indentation-tolerant; empty REPLACE deletes; marker-less blocks only for new code files); validator errors **introduced** in changed files; `verify(..., boot=False)` on the whole fixed resource ("the boot runs with the operator's license key", `backend/ai_generator.py:1976-1978`); new critical/high findings in changed files.
5. **One cost-guarded retry** when there are problems or new findings and the answer was not truncated (`backend/ai_generator.py:2019-2044`). `fix_retry_max_tokens` = min(budget − used, the output tokens that keep spend + the retry's worst-case input under `credits × €0.30 / USD_TO_EUR`) and only if ≥ used (`backend/model_tiers.py:340-365`). Worked example (Standard, 1 credit, limit $0.3488): first call input 26,000, cache write 3,500, output 3,000 → spent $0.09075; retry input 34,000 tokens = $0.068; room $0.1901 → 19,008 by cost; budget − used = 13,384 → **retry max_tokens 13,384**.
6. **Not delivered → refunded:** truncated, any remaining problem (edits that don't apply, introduced errors, Lua that doesn't compile anywhere), nothing changed (`backend/ai_generator.py:2046-2056`).
7. **Output:** `kind: "fix"`, summary (WHAT WAS WRONG / WHAT I CHANGED), unified diffs, every code file with its original BOM/line endings and encoding, `RPFORGE_FIX.md` (never README.md), the wrapper folder put back on every name (`backend/ai_generator.py:2058-2092`). The browser rebuilds the full zip from the original still in the tab (`assembleFixedZip`, `frontend-react/src/lib/fix.ts:365-401`).
8. **Back to the browser.** `_sse_response` keeps or refunds the hold ([B2.5](#b25-credit-lifecycle); a failure before streaming releases it at `backend/main.py:2543`). `_chat_on_finish(run_db, …, "fix")` (`backend/main.py:2540`; definition `backend/main.py:2000-2018`) resolves the `pending` placeholder into the `fix` message, sent as `chat_message` in the `done` event (`backend/main.py:1333-1338`); `_chat_on_abort` (`backend/main.py:2541`, `backend/main.py:2021-2025`) marks a pre-commit cancel. The browser reads the event in `streamTurn` (`frontend-react/src/pages/ScriptForge.tsx:249-254`, which also remembers the zip for that generation id) and re-reads the thread (`frontend-react/src/pages/ScriptForge.tsx:283-298`).

| Kind | Model | Effort | max_tokens (first / retry) | System blocks + cache | verify_pipeline | Credits |
|---|---|---|---|---|---|---|
| Fix, Standard | `claude-sonnet-5-5` | low | 16384 / cost-guarded remainder | 1 block [bp], 6.5–12.3 KB; user turn uncached | `boot=False`; only errors and findings the fix introduced; compile errors anywhere block | 1 (≤ 60,000 B) or 2 (≤ 250,000 B); trial pays only if it holds the whole price; held at `backend/main.py:2514`, kept or refunded as in [B2.5](#b25-credit-lifecycle) |
| Fix, RPForge 2.0 | `claude-opus-5-5` | medium | 49152 / cost-guarded remainder | same | same | 4 or 6, paid only |

Worst first call per price row, at a 24,000-byte system prompt and 0.86 USD→EUR (`fix_first_call_worst_usd`, `backend/model_tiers.py:330-337`; asserted ≤ €0.30/credit by `backend/tests/test_pricing.py:58-74`): Standard $0.3088 (1 credit) / $0.4988 (2); Pro $1.2730 (4) / $1.6530 (6).

#### B3.7 All request kinds side by side

| Request kind | Entry | Model | Effort | max_tokens | System + cache breakpoints | verify_pipeline | Credits held → kept / refunded |
|---|---|---|---|---|---|---|---|
| Plan (first) | chat `plan` | Sonnet 4.6 | — | 4096 | string, 0 | — | none (0-credit row; 10/h, 20/day) |
| Plan (revision) | chat `plan` | Sonnet 4.6 | — | 4096–8192 | string, 0 | — | none |
| Plan from screenshot | chat `plan` + `image_ids` | Sonnet 4.6 | — | 4096–8192 | choice string, 0 | — | none |
| First build | chat `build` | tier | low / — / medium | 32768 / 64000 / 128000 shared with retry | focused 1–2 | full, 1 retry | 1/4/8 held → kept on delivery, else refunded |
| Update | chat `build`, prior build fits `edit_budget` | tier | tier | same | focused 1–2 | full | same |
| Fresh / rebuilt_from_plan | chat `build`, `fresh` or over budget | tier | tier | same | focused 1–2 | full | same |
| Screenshot build | chat `build` + `image_ids` | tier | tier | same | focused 2 + uncached rule | full + names | same, no surcharge |
| Convert, single file | chat `convert` | Sonnet 5.5 | low | 32768 | legacy full prompt, 1 | full (boot needs a manifest) | 1, trial OK |
| Convert, whole resource | chat `convert` | Opus 4.8 | — | 64000 | legacy full prompt, 1 | full | 4, paid only |
| Fix | chat `fix` | Sonnet 5.5 / Opus 5.5 | low / medium | 16384 / 49152 + cost guard | fix block, 1 | `boot=False`, introduced only | 1–2 / 4–6 |
| Legacy `/generate/script`, `/script/stream` | no UI | tier | tier | tier | focused 1–2 | full | tier price |
| Legacy `/generate/script/chat` | no UI | tier | tier | tier | legacy full prompt, 1 | full (script answers) | tier price; a "question" answer is refunded and **not recorded** |
| Legacy `/generate/expand-prompt` | no UI | Sonnet 4.6 | — | 4096 | string, 0 | — | 1 paid credit |
| Legacy creative routes | no UI | self-hosted via serve.py | — | serve.py `GEN_CONFIGS` | serve.py prompts | — | 1 paid credit |

### B4 prompt_builder_spec.py and serve.py

serve.py imports the module at the top (`import prompt_builder_spec`, `ai/serve.py:27`, which works because `python ai/serve.py` puts `ai/` on `sys.path`) and uses it only in `/generate/expand-prompt` (`ai/serve.py:765-792`): `classify_resource_type(idea)` → `build_system_prompt(type, framework)` (two positional arguments, never `nui`) → `build_user_message(idea, framework, type)` → `backend.generate(..., task="prompt")` (900 tokens, temperature 0.4) → `ensure_output_format(clean_prompt_output(raw))`. Both sides build the system prompt with the same `_assemble` (`ai/prompt_builder_spec.py:846-860`): head (ROLE + one template, or the choice head) → `UNIVERSAL_RULES` → "VERIFIED FRAMEWORK API" + the framework's slice of `scriptforge_system.md` → `look_rules()` only with `nui` → `SUMMARY_RULES` → the three `OUTPUT_FORMAT_RULES` lines.

| Name | Claude side (planner / fixer) | serve.py (Ollama) | Class | If it changes, the Ollama side … |
|---|---|---|---|---|
| `ROLE` | via `build_system_prompt` (`ai/prompt_builder_spec.py:871`) | read at import as `SYS_PROMPT_BUILDER` (`ai/serve.py:153`; the alias is never read) | SHARED | **Renamed/removed: serve.py fails to import, so every serve.py route goes down, the creative generators included** |
| Module import itself (regexes, `CHOOSE_TYPE = _choose_type()` at `ai/prompt_builder_spec.py:793`) | lazy, per request | at import | SHARED | an import-time error takes all 11 serve.py routes down; the backend sees "Cannot reach local AI server" (`backend/ai_generator.py:76-80`). On the Claude side only plans and fixes fail |
| `_classify` signals and precedence | via `classify_requests` (`backend/ai_generator.py:188`) | via `classify_resource_type` (`ai/serve.py:777`) | SHARED (logic) | classification changes on both sides |
| `classify_resource_type(idea)` (never None, falls back to UTILITY, `ai/prompt_builder_spec.py:320-332`) | — | `ai/serve.py:777` | SERVE-ONLY | returning None or changing the signature → 500 on expand-prompt |
| `classify_requests`, `at_least`, `plan_resource_type`, `with_type_line`, `TYPE_LINE` | `backend/ai_generator.py:187-188`, `backend/ai_generator.py:247-251` | — | CLAUDE-ONLY | nothing: Ollama plans have no type line and no revision floor |
| `build_system_prompt(type, fw, nui=False)` | `nui=` by keyword (`backend/ai_generator.py:215`) | positional (`ai/serve.py:778`) | SHARED | reordering, removing or adding a required parameter → 500 on expand-prompt only; renaming `nui` breaks the Claude side instead |
| `build_choice_system_prompt(fw, nui, floor)` | screenshot turns (`backend/ai_generator.py:216`) | — | CLAUDE-ONLY | — |
| `build_user_message(idea, fw, type, floor=None)` | 4 arguments, `type` may be None | 3 positional (`ai/serve.py:779`) | SHARED | same as above |
| `ensure_output_format` | `backend/ai_generator.py:242` | `ai/serve.py:786` | SHARED | its tail detection, `"=== filename" in text or ("delimiter line" in text and "gta5" in text)` (`ai/prompt_builder_spec.py:585`), is coupled to the wording of `OUTPUT_FORMAT_RULES` (`ai/prompt_builder_spec.py:571-573`), which `_assemble` also tells the model to copy verbatim (`ai/prompt_builder_spec.py:857-858`). Reword one without the other and the tail is appended twice, in serve.py's expand-prompt response (`ai/serve.py:786`) and in Claude plans alike; `backend/tests/test_prompt_builder_spec.py:580-582` fails when that happens, and `:576-578`, `:655-658` pin the tail itself. On Ollama this function is the only guarantee of the tail (its docstring: the small model drops it "roughly half the time", `ai/prompt_builder_spec.py:579-580`), and serve.py returns its result unchanged (`ai/serve.py:786-792`). The Plan card's `FORMAT_TAIL_RE` (`frontend-react/src/lib/plan.ts:8`) hides only the current first-line wording |
| `TYPE_LABELS` | `backend/ai_generator.py:254` | `ai/serve.py:791` | SHARED | the `resource_type` label in serve.py's response changes |
| `UNIVERSAL_RULES`, templates, `SUMMARY_RULES`, `OUTPUT_FORMAT_RULES` | via assembly | via assembly | SHARED | **every addition grows the Ollama prompt**, see below |
| Word budgets: "Stay under 250 words" in `_ROLE_TASK` (part of `ROLE` and of the choice head, `ai/prompt_builder_spec.py:730`), "may add up to 80 words" in `SUMMARY_RULES` (`ai/prompt_builder_spec.py:694`) | via assembly; a plan cut at `max_tokens` is refused with its own advice (`backend/ai_generator.py:230-234`) | via assembly; the only limit on the answer's length besides `num_predict` 900 (`ai/serve.py:206-212`) | SHARED | raising a budget or adding a required block → the answer is **cut silently** at 900 tokens: the Ollama path reads only `message.content` and checks no `done_reason` (`ai/serve.py:372-374`; the HF path likewise, `ai/serve.py:314-333`), `ensure_output_format` still appends the tail to the cut text (`ai/serve.py:786`) and serve.py returns it with HTTP 200 |
| `framework_api_reference(fw)` | via assembly; directly for fixes (`backend/ai_generator.py:1876`) | via assembly | SHARED (plans) / CLAUDE-ONLY (fix) | a renamed `## FRAMEWORK API REFERENCE` heading in `scriptforge_system.md` silently returns "" and caches it on both sides (`ai/prompt_builder_spec.py:605-643`); an unknown framework string gets the QBCore slice |
| `LOOK_RULES`, `nui_directions`, `look_rules` | `nui=True` | never (no `nui`) | CLAUDE-ONLY in effect | — |
| `CHOOSE_TYPE` | — | — | DEAD (`ai/prompt_builder_spec.py:793`) | — |

**What serve.py's planner lacks compared with the Claude planner** (`backend/ai_generator.py:159-260`): revisions and the type floor, the Look & feel block, the screenshot choice prompt, the `Resource type:` line, Bulgarian translation, refusal/truncation handling, and the output budget (900 tokens against 4096–8192). `CLAUDE.md:100` says serve.py "uses the same assembly"; that holds for `_assemble` only.

**Context budget on the Ollama side.** The assembled prompt without Look & feel is 7,688 B (Standalone UTILITY) to 13,374 B (QBCore ECONOMIC, also the default framework) — about 1.8k–3.3k Llama 3.1 tokens. serve.py sends no `num_ctx` (`ai/serve.py:363-370`) and the HF path loads with 2048 (`ai/serve.py:276`). QBCore ECONOMIC: ≈ 3,350–3,400 prompt tokens with the Llama 3.1 template (measured offline; the user message varies with the idea) + 900 output (`ai/serve.py:211`) ≈ 4,250–4,300 > 4,096 (ESTIMATE). Whether that overflows depends on the Ollama model's or host's context default (external): the local `rpforge` sets 16384, stock `llama3.1` sets nothing. `framework_api_reference`'s docstring still justifies the slicing by "the small model's context" (`ai/prompt_builder_spec.py:622-623`), while every rule added for Claude grows this local prompt and nothing guards its size.

**Tests that pin the shared contract:** `backend/tests/test_prompt_builder_spec.py` (83 tests; `EndpointTest` at `backend/tests/test_prompt_builder_spec.py:601-663` imports serve.py with `sys.argv = ["serve.py"]` and a fake backend, under the backend's FastAPI, not serve.py's pinned 0.111.0); `backend/tests/test_prompt_builder_cloud.py` (the Claude planner with a faked client; `backend/tests/test_prompt_builder_cloud.py:25` asserts `_post` is never called); `backend/tests/manual_verify_prompt_builder.py` (live Ollama, `llama3.1:latest`).

---

## Part C — looks broken or dead

Each item: **kind**, what, evidence. Only findings verified against the code at `9dcd17b`; inference is labelled.

### C1 Training data and the fine-tune pipeline

1. **drift — "200+ examples" is 27.** The script makes 27; the first commit made 146. Evidence: `ai/generate_dataset.py:4`, `ai/generate_dataset.py:7`, `README.md:98`; counts in [A1](#a1-training-data).
2. **dead — leftovers in `generate_dataset.py`.** 15 attribute pools nothing reads (`ai/generate_dataset.py:258-275`, `ai/generate_dataset.py:435-443`, `ai/generate_dataset.py:619-626`, `ai/generate_dataset.py:785-788`); unused `import os` (`ai/generate_dataset.py:14`); `tags` always `[]` (`ai/generate_dataset.py:69-78`); the full `<cat>.jsonl` files are read by nothing (`ai/generate_dataset.py:1503`; readers only use `_train`/`_val`, `ai/train.py:123`, `ai/evaluate.py:199`).
3. **drift — training prompts contradict served prompts.** GTA 6 / invented places / Vice City answers (11 of 22 creative rows) against GTA V / real Los Santos locations in serve.py; "must match exactly" comment vs "drifted on purpose" comment. Evidence: `ai/generate_dataset.py:22-66`, `ai/serve.py:45-101`; [A5](#a5-prompt-drift).
4. **drift — serve.py's `'Vice City'` default contradicts its own `WORLD_RULES`.** Evidence: `ai/serve.py:497` vs `ai/serve.py:54`. Low impact: deprecated route, no UI caller.
5. **drift — `SYS_SCRIPT` says `game 'gtav'`; everything else says `'gta5'`.** The three gold answers, the validator (`backend/script_validator.py:6`), the security rule `manifest-game-invalid` (`backend/security_scan.py:202-210`), the Prompt Builder tail (`ai/prompt_builder_spec.py:572`) and `evaluate.py` (`ai/evaluate.py:86-87`) all require `gta5`. Evidence: `ai/generate_dataset.py:841`, `ai/generate_dataset.py:938`, `ai/generate_dataset.py:1082`, `ai/generate_dataset.py:1184`. The orphaned root `Modelfile` (`Modelfile:31`, `Modelfile:146`) and `fivem-ai-bot/Modelfile:80`, `fivem-ai-bot/Modelfile:211` also show `gtav`.
6. **broken — the script examples break their own `SYS_SCRIPT`.** `Citizen.CreateThread`, DrawMarker + key-press loops, `QBCore.Functions.Progressbar/Notify`, `ESX.RegisterServerCallback`, no ox_lib, no server-side distance check or rate limit, INSTALLATION inside the last file. Evidence: `ai/generate_dataset.py:843-874`, `ai/generate_dataset.py:892` vs `ai/generate_dataset.py:1031-1066`, `ai/generate_dataset.py:1109`, `ai/generate_dataset.py:1163`, `ai/generate_dataset.py:1069`, `ai/generate_dataset.py:1172`, `ai/generate_dataset.py:1314`.
7. **broken — `config.lua` is written but never loaded.** All three build examples emit it and read `Config.*`, but no manifest declares it, so `Config` would be nil at runtime (inference from FiveM loading rules). Neither `find_missing_manifest_files` nor the manifest stage catches it. Evidence: `ai/generate_dataset.py:943-947`, `ai/generate_dataset.py:1087-1091`, `ai/generate_dataset.py:1189-1198`, `ai/generate_dataset.py:988`, `ai/generate_dataset.py:1035`, `ai/generate_dataset.py:1125`, `ai/generate_dataset.py:1231-1232`; `backend/script_validator.py:275-291`.
8. **broken — the NUI example's `script.js` does not parse.** Lua-style `-- INSTALLATION` lines are appended to the JS file; `node --check` fails at its line 26 and `verify_pipeline.static_report` reports a high `js-syntax-error`. Evidence: `ai/generate_dataset.py:1289`, `ai/generate_dataset.py:1314-1318`; `ai/data/scripts_train.jsonl:2`.
9. **risk — insecure patterns in training rows.** The ESX→QBCore conversion charges a client-supplied price and grants a client-chosen item (2 critical `client-trusted-value` findings); the drug lab and the conversion grant after an unchecked removal; the drug lab's "police alert with location when crafting starts" is sent after completion, without location, to every client. Evidence: `ai/generate_dataset.py:1353`, `ai/generate_dataset.py:1361-1362`, `ai/generate_dataset.py:1005-1006`, `ai/generate_dataset.py:934`, `ai/generate_dataset.py:1010-1022`, `ai/generate_dataset.py:1060-1062`.
10. **drift — legacy ESX bootstrap.** Every ESX answer uses `TriggerEvent('esx:getSharedObject', …)` and `SYS_CONVERT` maps QBCore → ESX to it; `docs/framework-research/esx.md:68` says not to generate it. Evidence: `ai/generate_dataset.py:906`, `ai/generate_dataset.py:920`, `ai/generate_dataset.py:1106-1107`, `ai/generate_dataset.py:1150-1151`, `ai/generate_dataset.py:1398-1399`.
11. **risk — one val row per category drops whole kinds of example from training.** The only legitimate business, the only Easy/Delivery/1-player mission and the only QBCore build are held out; evaluation is n = 1 per category. Evidence: `ai/generate_dataset.py:1464-1472`; `ai/data/*_val.jsonl`.
12. **risk — the default schedule never evaluates or early-stops.** ≈ 9 optimizer steps against `eval_steps`/`save_steps` 50 and `logging_steps` 10. Evidence: `ai/train.py:29`, `ai/train.py:36-43`, `ai/train.py:166`, `ai/train.py:179-188`; [A2](#a2-trainpy).
13. **drift — `--max-seq 4096` "for longer context" is the default.** Evidence: `ai/train.py:17` vs `ai/train.py:39-40`.
14. **missing — no path from `train.py` output to a served Ollama model.** No Modelfile for the fine-tune, no script running `ollama create`, no Ollama evaluation, no pinned Unsloth. Evidence: [A3](#a3-from-weights-to-the-ollama-model-rpforge).
15. **drift — the local `rpforge` is not a fine-tune** (machine observation): stock `qwen2.5-coder:14b` + the unreferenced root `Modelfile`, identical to `fivem-expert`. `README.md:17`, `README.md:19-20` and `CLAUDE.md:9` describe a fine-tuned model; `CLAUDE.md:9` also says `llama3.1`.
16. **drift — working-directory mismatch.** `train.py` writes `./rpforge_model` relative to the working directory; its docstring and `generate_dataset.py`'s hint run from `ai/`, while README and serve.py run from the root, so serve.py's HF path then raises `FileNotFoundError`. Evidence: `ai/train.py:12-17`, `ai/train.py:44`, `ai/train.py:59`, `ai/train.py:256-257`; `ai/generate_dataset.py:1513`; `ai/serve.py:8`, `ai/serve.py:31`, `ai/serve.py:266-270`; `README.md:97-100`. (The Ollama path is unaffected.)
17. **risk — `ai/requirements.txt`.** Training stack unpinned (Unsloth git HEAD, `trl>=0.9.0`) while `train.py` uses the old `SFTTrainer` keywords; the serve pins `fastapi==0.111.0`, `uvicorn[standard]==0.30.1`, `python-dotenv==1.0.1` are the versions the backend moved off for security advisories in commit `c3dadbb`; `jsonlines` and `python-dotenv` are unused in `ai/`. Evidence: `ai/requirements.txt:2-20`, `ai/train.py:190-201`, `backend/requirements.txt:1-6`.

### C2 serve.py and the local server

18. **dead — no frontend reaches the self-hosted model.** All seven `_post` routes are backend-only (deprecated); serve.py's `/generate/script`, `/generate/convert` and `/health` have no caller, `SYS_SCRIPT` and `SYS_CONVERT` serve only those dead routes, and `SYS_PROMPT_BUILDER` is never read; `/generate/expand-prompt` is reached only by a manual test. Evidence: [A4](#a4-servepy); `backend/main.py:1482-1491`; `ai/serve.py:153`.
19. **risk — production has no AI server.** `render.yaml` defines no serve.py service and no `AI_SERVER_URL`; `DEPLOY.md` never mentions it; the backend falls back to `http://localhost:8001`, so every legacy creative route fails and refunds unless the dashboard sets it (inference). Its header still says it deploys three things including the frontend. Evidence: `render.yaml:3-4`, `render.yaml:25-76`, `render.yaml:78-83`; `backend/ai_generator.py:63`.
20. **risk — serve.py is open.** Binds `0.0.0.0`, CORS `*`, no authentication, no rate limit, no input bounds; the docs say localhost. Evidence: `ai/serve.py:5`, `ai/serve.py:420`, `ai/serve.py:458-470`, `ai/serve.py:869`; `README.md:17`; `CLAUDE.md:9`. Exposure depends on the host's network (inference).
21. **risk — no `num_ctx` and a 2048-token HF path.** See [B4](#b4-prompt_builder_specpy-and-servepy); evidence `ai/serve.py:276`, `ai/serve.py:363-370`; output budgets of 2800 and 4096 already exceed 2048 on the HF path (`ai/serve.py:195`, `ai/serve.py:564`).
22. **broken — the classify keyword `"op "` matches inside words.** `" a coffee shop "` scores mission 1 and business 1 → `mixed`; "a crop farm" → `mission`. Evidence: `ai/serve.py:577`, `ai/serve.py:585`, `ai/serve.py:636-646`. Low impact: deprecated route, no caller.
23. **drift — `--base-only` ignores `--model`** in both serve.py and evaluate.py, so `serve.py --model phi3 --base-only` (its own docstring) runs Llama 3.1. The backend's connection hint `python ai/serve.py` omits `--ollama` and starts the HF path. Evidence: `ai/serve.py:10`, `ai/serve.py:260-263`; `ai/evaluate.py:37-38`, `ai/evaluate.py:162`; `backend/ai_generator.py:76-80`.
24. **drift — stale serve.py comments.** "the same 4 generator endpoints" (11 exist), the classify → build-prompt → from-prompt flow called "the primary path for the AI Generator UI" and "fires on every debounced keystroke" (no caller). Evidence: `ai/serve.py:4`, `ai/serve.py:546-548`, `ai/serve.py:566-567`; `backend/main.py:1702`, `backend/main.py:1709-1710`. `ScriptReq`/`ConvertReq`/`ExpandPromptReq` comments list "ESX | QBCore | Standalone" without Qbox (`ai/serve.py:460`, `ai/serve.py:465`, `ai/serve.py:470`).
25. **risk — anti-tamper rule produces event names that cannot match.** serve.py's and the dataset's `SYS_SCRIPT` tell server and client each to salt event names with `GetConvar("sv_licenseKey")` + `GetGameTimer()`; the example `("res:buy_"):format(_S)` has no `%s` and drops the salt. The root Modelfile and both ScriptForge prompts forbid this pattern. Reachable only through the dead `/generate/script`. Evidence: `ai/serve.py:134-146`; `ai/generate_dataset.py:894-900`; `Modelfile:22`.
26. **risk — truncated self-hosted answers are charged.** serve.py never reports truncation: the Ollama path returns only `message.content` (`ai/serve.py:372-374`), the HF path checks nothing (`ai/serve.py:314-333`) and `build_result` has no truncated field (`ai/serve.py:403-410`). The backend keeps the credit for any non-empty answer (`_lore_output_usable`, `backend/main.py:1119-1125`; `gen_lore`, `backend/main.py:1505-1511`, and the same check on the mission, NPC, business and from-prompt routes, `backend/main.py:1528`, `backend/main.py:1549`, `backend/main.py:1570`, `backend/main.py:1747`). So a creative answer cut at its `num_predict` (1800, `ai/serve.py:213-241`; from-prompt "brief" 500, `ai/serve.py:564`) keeps its paid credit; the "incomplete output is never charged" rule covers only ScriptForge's `_incomplete_reasons`. Inference: cuts happen at these budgets, and a retrained model that writes longer answers would be cut and still charged. Low impact today: deprecated routes, no UI caller.

### C3 evaluate.py

27. **drift — measures the training setup, not what is served** (no Ollama path, dataset prompts, different sampling, `max_seq_length` 4096 vs 2048 on serve.py's HF path). Evidence: `ai/evaluate.py:159-193`, `ai/evaluate.py:207-214`, `ai/evaluate.py:266-269`; `ai/serve.py:189-246`, `ai/serve.py:276`.
28. **broken — script scorer false negatives.** A prose INSTALLATION section after the last file is absorbed into that file and fails `luac`; the convert and client-only NUI gold answers would fail the four-file rule if they landed in val. Evidence: `ai/evaluate.py:91-96`, `ai/evaluate.py:112-114`, `ai/evaluate.py:128`; `ai/generate_dataset.py:892`, `ai/generate_dataset.py:923-925`.
29. **drift — plain `luac -p` instead of the backend's CfxLua-aware check.** Local Lua 5.5.1 rejects backtick hashes, `+=`, `?.` and assignment to a numeric-for variable; the backend rewrites with `lua_ast.to_lua54()` and compiles with lupa's Lua 5.4. Evidence: `ai/evaluate.py:58-79`, `ai/evaluate.py:294-296`; `backend/lua_lint.py:99-126`; `backend/tools/fivem_lint.py:7-9`.
30. **broken — the `## *Install` alternative can never match a heading** (the leading `\b` needs a word character before `#`). Reporting only. Evidence: `ai/evaluate.py:114`.
31. **risk — without `luac` every Lua file is scored valid** and the report does not record it. Evidence: `ai/evaluate.py:66-71`, `ai/evaluate.py:105`, `ai/evaluate.py:112`, `ai/evaluate.py:253`.
32. **risk — failed generations drop out of the denominator; a `luac` timeout aborts the run and loses the report.** Evidence: `ai/evaluate.py:270-274`, `ai/evaluate.py:76`, `ai/evaluate.py:218-221`, `ai/evaluate.py:298-301`.
33. **drift — docstring and help overstate.** Headers are substring matches, "length range" is only a minimum, the "deterministic" default samples with no seed, `--limit 20` has no effect on 1-row files. Evidence: `ai/evaluate.py:13-14`, `ai/evaluate.py:21`, `ai/evaluate.py:47-48`, `ai/evaluate.py:142`, `ai/evaluate.py:148`, `ai/evaluate.py:188`.
34. **missing — nothing runs it and its exit code ignores the scores.** Evidence: `ai/evaluate.py:303`; only `ai/train.py:256` and `CLAUDE.md:118` mention it.
35. **risk (minor) — no existence check on `--model`; unused `Optional` import.** Evidence: `ai/evaluate.py:33`, `ai/evaluate.py:37`, `ai/evaluate.py:162-169` vs `ai/serve.py:266-270`.

### C4 Claude side (checked here against the code)

36. **risk — `/generate/script/chat` "question" answers are free and unrecorded.** The hold is refunded and no Generation row is saved, so that Claude call's spend never reaches `/admin/costs` (`chat_script` calls with the tier's full `max_tokens`). Evidence: `backend/main.py:1692-1699`; `backend/ai_generator.py:2136`, `backend/ai_generator.py:2173`. No UI caller.
37. **risk — `/generate/convert/zip` skips the 250,000-character cap.** Extraction allows ≤ 60 files and ≤ 2,000,000 bytes of text, all sent in one Advanced call with no input-size check. Inference: a request beyond the model's context fails and is refunded; one that fits can cost more in input than 4 credits bring in. Evidence: `backend/main.py:1857-1885`; `backend/zip_extract.py:27-31`; contrast `backend/main.py:487`. No UI caller.
38. **broken — converts run the user's own source through the model-output parser.** One Lua file with two section comments such as `-- === Config ===` and `-- === Events ===` counts as two blocks (Advanced price) and is split into pseudo-files named `Config` and `Events`, losing the lines above the first header; a `README.md`'s `## Installation` section is cut off before the model sees it (both reproduced offline with `_detect_convert_files`). Evidence: `backend/ai_generator.py:1576-1591`, `backend/ai_generator.py:692-718`, `backend/ai_generator.py:756-770`. The user sees the price (and "Whole resource") before paying.
39. **risk — Fix: SEARCH/REPLACE marker lines can land in a fixed file.** An answer that forgets one `>>>>>>> REPLACE` between two edits puts the second `<<<<<<< SEARCH … =======` lines into the first replacement; `parse_fix_response`/`apply_fix` report no error (reproduced offline on an `.html` file). Markers are rejected only in new files. Inference: a Lua file then fails the compile check, but HTML/CSS have no syntax check, so the markers could ship. Evidence: `backend/fix_edits.py:142-148`, `backend/fix_edits.py:313-316`, `backend/fix_edits.py:330-336`.
40. **risk — an update's large first call gets no correction.** `edit_budget` admits an update estimated up to 70 % of the budget, but `retry_max_tokens` only retries when the first call used ≤ 50 %. Evidence: `backend/ai_generator.py:1537-1547`; `backend/model_tiers.py:185-196`.
41. **risk — a build from a screenshot plan can silently lose its screenshots.** Plans never start the use clock, so 24 h after upload `images_for_turn` returns nothing and the build runs without images, `SCREENSHOT_RULE` or the names check. Evidence: `backend/main.py:2298-2301`, `backend/main.py:2418-2423`; `backend/image_store.py:31`, `backend/image_store.py:162-173`.
42. **drift — "every plan opens with `Resource type:`" has an exception.** A screenshot plan with no words-floor whose planner wrote no type line in its first three lines gets none (`at_least(None, None)` is None). Evidence: `backend/ai_generator.py:247-251`; `ai/prompt_builder_spec.py:338-341`; `CLAUDE.md:100`. Likewise the Files/Events/Config/Dependencies summary is only asked for in the prompt, never enforced (`ai/prompt_builder_spec.py:686-694`; `CLAUDE.md:63`).
43. **dead — unused names.** `CHOOSE_TYPE` (`ai/prompt_builder_spec.py:793`; `CLAUDE.md:100` says the choice prompt "carries" it — it calls `_choose_type(floor)`), serve.py's `SYS_PROMPT_BUILDER` (`ai/serve.py:153`), the request field `fresh` (no frontend sender, `frontend-react/src/lib/chat.ts:89`).
44. **drift — stale comments in the call path.** "Standard … sends medium" / "effort=medium" (`backend/model_tiers.py:67-68`, `backend/ai_generator.py:1100`, `backend/ai_generator.py:1182`; the code sends `low`); "Advanced at 32k" (`backend/ai_generator.py:1106`; it is 64000); `edit_budget` "refuses it up front" (`backend/ai_generator.py:1543-1544`; it now rebuilds); `stream_convert_script` "single-file mode doesn't set [total]" (`backend/ai_generator.py:1818-1819` vs `backend/ai_generator.py:1830`); `/generate/expand-prompt` "the AI Generator UI since 2026-07-09" (`backend/main.py:1760`; the chat replaced it); `prompt_builder_spec.py` "runs on the local Ollama model" and "no I/O beyond reading the ScriptForge system prompt" (`ai/prompt_builder_spec.py:3`, `ai/prompt_builder_spec.py:19-20`; the web planner is Claude and it also reads `nui_design.md`); the API section "~160 lines" (`ai/prompt_builder_spec.py:622`; it is 224 lines, `ai/prompts/scriptforge_system.md:887-1110`).
45. **drift — manual Prompt Builder check tests the wrong planner.** `backend/tests/manual_verify_prompt_builder.py` posts to serve.py's `/generate/expand-prompt` on `llama3.1:latest`; its notes "the Prompt Builder runs on the local model" and "the backend translates before posting" are stale since `8db2b9c`, and its "classified" check reads Python's own classification. Evidence: `backend/tests/manual_verify_prompt_builder.py:7`, `backend/tests/manual_verify_prompt_builder.py:10`, `backend/tests/manual_verify_prompt_builder.py:47-54`, `backend/tests/manual_verify_prompt_builder.py:77`; `CLAUDE.md:42`.
46. **drift — legacy planner rows and plan logs are attributed to Standard.** `tier_for_model("claude-sonnet-4-6")` is `standard` (`backend/model_tiers.py:116-119`, `backend/model_tiers.py:214-220`), so `/generate/expand-prompt`'s `script_prompt` rows land in the Standard build cost row (`backend/admin_metrics.py:321-329`, `backend/admin_metrics.py:496-504`) and plan billing lines read `tier=standard` (`backend/main.py:2033`).
47. **drift — Fix's browser half lacks server caps.** `lib/fix.ts` checks 300 files and 250,000 bytes but not path length (300), header bytes (24,000) or other names (5000); the server refuses those before the hold, so nothing is charged. Evidence: `frontend-react/src/lib/fix.ts:12-13`, `frontend-react/src/lib/fix.ts:179-198` vs `backend/fix_input.py:36-45`, `backend/fix_input.py:139-189`. A windows-1252 file that gained a character outside that encoding is written back as UTF-8 (`frontend-react/src/lib/fix.ts:158-172`), so `CLAUDE.md`'s "windows-1252 files stay windows-1252" is not absolute.
48. **drift — `CLAUDE.md:60` lists a "bare `SetTimeout`" validator rule** that `backend/script_validator.py` no longer contains (grep, case-insensitive).

### C5 Uncertain — depends on the live server or external versions

- Which model production's creative path runs, and whether the Render dashboard sets `AI_SERVER_URL` at all (not visible in the repo).
- Whether Unsloth's `save_pretrained_gguf` writes the `gguf/Modelfile` that `ai/train.py:251` and `ai/serve.py:349` assume.
- The effective Ollama context window for `llama3.1` on the host (VRAM-based default, `OLLAMA_CONTEXT_LENGTH`), which decides whether the QBCore ECONOMIC Prompt Builder prompt overflows.
- The exact optimizer step count and the TRL/Unsloth compatibility of `train.py`'s trainer call with whatever versions an unpinned install resolves.
- Whether a running paid stream is cancelled and refunded on server shutdown: `lifespan` cancels only the image sweeper and does not drain `_STREAM_TASKS` (`backend/main.py:127-136`).
- Whether `anthropic>=0.40.0` (`backend/requirements.txt:16`) still accepts `output_config` at its lower bound; 1.12.1 is installed locally and does.
- The context window of `claude-opus-4-8` against a 2,000,000-byte zip conversion (item 37).

---

## Appendix

### Where to look first

| Question | File |
|---|---|
| Which model, price, effort, budget | `backend/model_tiers.py` |
| Chat turn routing, credit hold/refund, commit point | `backend/main.py` (`_reserve_credits` 1002, `_save_generation` 1128, `_sse_response` 1212, `_chat_plan` 2249, `_chat_build` 2341, `_chat_convert` 2445, `_chat_fix` 2487, `chat_send` 2560) |
| How a Claude call and its retry are built | `backend/ai_generator.py` (`_plan_request` 159, `_load_system_prompt` 644, `_claude_complete` 1081, `_claude_stream` 1157, `_complete_validated` 1239, `stream_fix_script` 2095) |
| Planner prompt assembly and classification | `ai/prompt_builder_spec.py` |
| Build / fix / NUI / legacy prompts | `ai/prompts/scriptforge_compact.md`, `scriptforge_fix.md`, `nui_design.md`, `scriptforge_system.md`; `backend/script_prompt.py` |
| Verification | `backend/verify_pipeline.py`, `lua_lint.py`, `security_scan.py`, `fxserver_boot.py` |
| Fix input and edits | `backend/fix_input.py`, `backend/fix_edits.py`, `frontend-react/src/lib/fix.ts` |
| Screenshots | `backend/image_upload.py`, `backend/image_store.py`, `frontend-react/src/lib/images.ts` |
| Admin cost views | `backend/admin_metrics.py` |
| Self-hosted pipeline | `ai/generate_dataset.py`, `ai/train.py`, `ai/serve.py`, `ai/evaluate.py`, `ai/data/` |
| Frontend chat | `frontend-react/src/pages/ScriptForge.tsx`, `components/chat/*`, `lib/chat.ts`, `lib/plan.ts`, `lib/liveStream.ts` |

### Glossary

- **Tier** — `standard` (Standard), `advanced` (Advanced), `pro` (RPForge 2.0); a model + credit price + output budget + effort.
- **Hold** — the credits `_reserve_credits` debits before a model call; kept on delivery, refunded otherwise.
- **Trial bucket** — `trial_credits`, granted by an admin, spent first, Standard only; refunds return to it.
- **Commit point** — the `("committed", None)` event after the first model call has streamed in full; leaving before it cancels and refunds, leaving after it does not.
- **Retry budget** — the part of a generation's `max_tokens` left after the first call; the single correction retry runs only when it is at least what the first call used.
- **Focused prompt** — `scriptforge_compact.md` + one framework profile, used for builds; the **legacy prompt** is the whole `scriptforge_system.md`, used for converts and `/generate/script/chat`.
- **Cache breakpoint** — a system block with `cache_control: ephemeral`; RP Forge uses 0–2 per request.
- **Plan / spec** — the planner's text, or the Plan-off description plus `Requested change:` lines; what a build is built from.
- **Resource type** — DISPLAY_ONLY, UTILITY, JOB_GATED, ECONOMIC; decides the planner's template.
- **Choice mode** — a screenshot plan whose words say less than ECONOMIC: the planner picks the type, never below the words' floor.
- **`rebuilt_from_plan`** — an "Update" too large to re-emit, built fresh from the spec at the same price.
- **BACKEND-ONLY / TOOL-ONLY / DEAD** — a serve.py route reached only through a backend route no UI calls / only by a test or manual script / by nothing.
- **QLoRA** — fine-tuning low-rank adapters on a 4-bit-quantised frozen base model.
- **GGUF, q4_k_m** — llama.cpp's model file format and its 4-bit quantisation used by Ollama.

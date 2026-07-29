# fivem-ai-bot

A local FiveM scripting assistant, running entirely on your machine via [Ollama](https://ollama.com). No API keys, no tokens, no cloud.

The model is specialised in:

- Writing Lua / JS resources for **ESX**, **QBCore**, **Qbox**, and standalone.
- Using the modern **Overextended** stack (ox_lib / ox_inventory / ox_target / oxmysql).
- Converting scripts between frameworks.
- Flagging security issues (client-trust, SQL injection, unvalidated events).

---

## System Requirements

Pick a base model based on your RAM / VRAM. The default is **qwen2.5-coder:14b**.

| Model                   | Disk  | VRAM / RAM | Quality       |
|-------------------------|-------|------------|---------------|
| `qwen2.5-coder:14b`     | ~9 GB | ~12 GB     | **Best** (default) |
| `qwen2.5-coder:7b`      | ~5 GB | ~8 GB      | Very good, faster |
| `deepseek-coder-v2:16b` | ~10 GB| ~14 GB     | Alternative   |
| `llama3.1:8b`           | ~5 GB | ~8 GB      | Fallback (not code-specialised) |

On Apple Silicon everything runs on the unified-memory GPU — no CUDA needed. 16 GB Macs can comfortably run the 7B model; 32 GB+ run 14B smoothly.

---

## Install

```bash
cd fivem-ai-bot
./setup.sh
```

`setup.sh` will:

1. Check that `ollama` is on your PATH (prints install instructions if not).
2. Check the Ollama server is running on `localhost:11434`.
3. Pull the base model declared in `Modelfile` (skipped if already present).
4. Run `ollama create fivem-bot -f Modelfile` to build the custom model.

If Ollama is not running, start it in another terminal:

```bash
ollama serve
```

(On macOS, the Ollama.app starts the server for you.)

---

## Chat

```bash
./chat.sh
```

or directly:

```bash
ollama run fivem-bot
```

Exit the chat with `/bye` or `Ctrl+D`.

---

## Example Prompts

Copy/paste any of these into the chat:

- `Write a QBCore command /givecar that spawns a vehicle by model name for the caller.`
- `Create an ox_target zone at the Legion Square bank that opens a context menu with Deposit / Withdraw / Balance, using ox_lib.`
- `Convert this ESX script to QBCore:` *(paste script)*
- `Review this server.lua for security issues:` *(paste script)*
- `Build a drug harvesting script for QBCore using ox_target, ox_inventory and oxmysql. Plants regrow after 5 minutes.`
- `Why is my resource running at 1.2ms? Here's the client.lua:` *(paste script)*

Respond in Bulgarian or English — the model follows your language.

---

## Switching Base Models

Edit the first `FROM` line in `Modelfile`. Only one `FROM` should be active:

```
FROM qwen2.5-coder:7b
# FROM qwen2.5-coder:14b
# FROM deepseek-coder-v2:16b
# FROM llama3.1:8b
```

Then rebuild:

```bash
./setup.sh
```

`ollama create` is fast when the base is already pulled — it just rewraps the system prompt + parameters.

---

## Tuning Parameters

Inside `Modelfile`:

```
PARAMETER temperature 0.3        # 0.0 = deterministic, 1.0 = creative. Keep ≤ 0.4 for code.
PARAMETER num_ctx     8192       # Context window. 4096 is faster; 16384 uses more RAM.
PARAMETER top_p       0.9        # Nucleus sampling; leave as-is unless you know what you want.
PARAMETER repeat_penalty 1.1     # Raise to 1.15–1.2 if output gets repetitive.
```

Other useful parameters you can add:

```
PARAMETER num_predict  4096      # Max tokens per reply. Raise for huge scripts.
PARAMETER stop         "<|user|>"  # Extra stop sequences.
```

Rebuild with `./setup.sh` after editing.

---

## Updating the System Prompt

You **don't** need to re-pull the base model. Just edit the `SYSTEM """ ... """` block in `Modelfile` and re-run:

```bash
ollama create fivem-bot -f Modelfile
```

This only re-wraps the prompt — takes seconds.

To wipe the model completely:

```bash
ollama rm fivem-bot
./setup.sh
```

---

## Using It From Other Tools

`fivem-bot` is a normal Ollama model, so anything that speaks the Ollama API works:

```bash
curl http://localhost:11434/api/chat -d '{
  "model": "fivem-bot",
  "messages": [{"role": "user", "content": "Write a QBCore /heal command."}],
  "stream": false
}'
```

VS Code extensions (Continue, CodeGPT), JetBrains plugins, and the `ollama` Python/JS SDKs all accept `fivem-bot` as the model name.

---

## Troubleshooting

**`Ollama server is not responding`** — run `ollama serve` in another terminal, or start the Ollama.app on macOS.

**`pull manifest: ... not found`** — the model tag changed. Check [ollama.com/library](https://ollama.com/library) and edit the `FROM` line.

**Slow first reply** — Ollama cold-loads the model into memory on the first request. Stays warm for ~5 minutes of idle time by default.

**Out of memory** — switch to the 7B model.

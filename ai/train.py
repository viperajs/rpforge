"""
RP Forge — Fine-Tuning Script
==============================
Fine-tunes Llama 3.1 8B on your GTA RP dataset using Unsloth + QLoRA.

Requirements:
  - NVIDIA GPU with 8+ GB VRAM (tested on RTX 3070, RTX 4080, A100)
  - Python 3.10+
  - Run generate_dataset.py first

Usage:
  python train.py
  python train.py --model phi3       # Use Phi-3 Mini (4 GB VRAM, lower quality)
  python train.py --model mistral    # Use Mistral 7B
  python train.py --epochs 1         # Quick test run
"""

import argparse
import json
import os
from pathlib import Path

# ─── Parse args ───────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser()
parser.add_argument("--model",  default="llama3",
    choices=["llama3", "mistral", "phi3"],
    help="Base model to fine-tune")
parser.add_argument("--epochs", type=int, default=3,
    help="Number of training epochs (more = better quality, more time)")
parser.add_argument("--output", default="./rpforge_model",
    help="Where to save the fine-tuned model")
parser.add_argument("--gguf",   action="store_true",
    help="Also export a GGUF file for use with Ollama")
args = parser.parse_args()

# ─── Model selection ──────────────────────────────────────────────────────────
MODEL_MAP = {
    "llama3":  "unsloth/Meta-Llama-3.1-8B-Instruct",   # Best quality, 8 GB VRAM
    "mistral": "unsloth/mistral-7b-instruct-v0.3",      # Good quality, 6 GB VRAM
    "phi3":    "unsloth/Phi-3-mini-4k-instruct",        # Fastest, 4 GB VRAM, lower quality
}
BASE_MODEL = MODEL_MAP[args.model]
DATA_DIR   = Path(__file__).parent / "data"
OUTPUT_DIR = Path(args.output)

print(f"\n{'='*60}")
print(f"  RP Forge Fine-Tuning")
print(f"  Base model : {BASE_MODEL}")
print(f"  Epochs     : {args.epochs}")
print(f"  Output     : {OUTPUT_DIR}")
print(f"{'='*60}\n")

# ─── Imports (done after arg parse so --help is fast) ─────────────────────────
try:
    from unsloth import FastLanguageModel
    from unsloth import is_bfloat16_supported
except ImportError:
    print("ERROR: Unsloth not installed. Run: pip install -r ai/requirements.txt")
    exit(1)

from datasets import Dataset, concatenate_datasets
import torch
from trl import SFTTrainer
from transformers import TrainingArguments

# ─── Load base model ──────────────────────────────────────────────────────────
print("Loading base model…")
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name     = BASE_MODEL,
    max_seq_length = 2048,
    dtype          = None,        # Auto-detect: float16 or bfloat16
    load_in_4bit   = True,        # QLoRA 4-bit — halves VRAM requirement
)

# ─── Apply LoRA adapters ──────────────────────────────────────────────────────
print("Applying LoRA…")
model = FastLanguageModel.get_peft_model(
    model,
    r              = 16,          # LoRA rank — higher = more capacity but slower
    target_modules = [
        "q_proj", "k_proj", "v_proj", "o_proj",
        "gate_proj", "up_proj", "down_proj",
    ],
    lora_alpha     = 16,
    lora_dropout   = 0,
    bias           = "none",
    use_gradient_checkpointing = "unsloth",
    random_state   = 42,
    use_rslora     = False,
)

# ─── Load and format dataset ──────────────────────────────────────────────────
def load_jsonl(path: Path) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]

print("Loading training data…")
all_examples: list[dict] = []
for fname in ["gang_lore.jsonl", "missions.jsonl", "npcs.jsonl", "businesses.jsonl"]:
    fpath = DATA_DIR / fname
    if not fpath.exists():
        print(f"WARNING: {fname} not found — run generate_dataset.py first")
        continue
    examples = load_jsonl(fpath)
    print(f"  {fname}: {len(examples)} examples")
    all_examples.extend(examples)

if not all_examples:
    print("ERROR: No training data found. Run generate_dataset.py first.")
    exit(1)

print(f"  Total: {len(all_examples)} examples\n")

# Format into ChatML tokens that the model was trained to understand
def format_example(example: dict) -> dict:
    messages = example["messages"]
    text = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=False,
    )
    return {"text": text}

raw_dataset = Dataset.from_list(all_examples)
formatted   = raw_dataset.map(format_example, remove_columns=["messages"])

# ─── Training configuration ───────────────────────────────────────────────────
print("Configuring trainer…")
trainer = SFTTrainer(
    model        = model,
    tokenizer    = tokenizer,
    train_dataset = formatted,
    dataset_text_field = "text",
    max_seq_length = 2048,
    dataset_num_proc = 2,
    packing    = False,           # True can speed up training on short examples
    args = TrainingArguments(
        per_device_train_batch_size = 2,
        gradient_accumulation_steps = 4,   # Effective batch = 2 × 4 = 8
        warmup_steps      = 5,
        num_train_epochs  = args.epochs,
        learning_rate     = 2e-4,
        fp16 = not is_bfloat16_supported(),
        bf16 = is_bfloat16_supported(),
        logging_steps     = 10,
        optim             = "adamw_8bit",
        weight_decay      = 0.01,
        lr_scheduler_type = "linear",
        seed              = 42,
        output_dir        = str(OUTPUT_DIR / "checkpoints"),
        save_strategy     = "epoch",
        report_to         = "none",       # Set to "wandb" if you use Weights & Biases
    ),
)

# ─── Show VRAM usage before training ─────────────────────────────────────────
if torch.cuda.is_available():
    gpu_stats  = torch.cuda.get_device_properties(0)
    used_vram  = round(torch.cuda.max_memory_reserved() / 1024**3, 2)
    total_vram = round(gpu_stats.total_memory / 1024**3, 2)
    print(f"GPU: {gpu_stats.name}")
    print(f"VRAM: {used_vram} GB used / {total_vram} GB total\n")

# ─── Train ────────────────────────────────────────────────────────────────────
print("Starting training…")
print("(This will take 10–60 minutes depending on GPU and dataset size)\n")
trainer_stats = trainer.train()

print(f"\nTraining complete!")
print(f"  Time    : {trainer_stats.metrics['train_runtime']:.0f}s")
print(f"  Samples/s: {trainer_stats.metrics['train_samples_per_second']:.1f}")

# ─── Save model ───────────────────────────────────────────────────────────────
print(f"\nSaving model to {OUTPUT_DIR}…")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
model.save_pretrained(str(OUTPUT_DIR))
tokenizer.save_pretrained(str(OUTPUT_DIR))

# Save metadata so serve.py knows what this model is
meta = {
    "base_model": BASE_MODEL,
    "epochs": args.epochs,
    "training_examples": len(all_examples),
    "model_type": args.model,
}
with open(OUTPUT_DIR / "rpforge_meta.json", "w") as f:
    json.dump(meta, f, indent=2)

print(f"Model saved.")

# ─── Optional GGUF export (for Ollama) ────────────────────────────────────────
if args.gguf:
    gguf_dir = OUTPUT_DIR / "gguf"
    gguf_dir.mkdir(exist_ok=True)
    print(f"\nExporting to GGUF (q4_k_m quantisation) for Ollama…")
    model.save_pretrained_gguf(str(gguf_dir), tokenizer, quantization_method="q4_k_m")
    print(f"GGUF saved to {gguf_dir}")
    print("\nTo use with Ollama:")
    print(f"  ollama create rpforge -f {gguf_dir}/Modelfile")
    print(f"  ollama run rpforge")

print(f"\n{'='*60}")
print(f"  Done! Next step:")
print(f"  python ai/serve.py --model {OUTPUT_DIR}")
print(f"{'='*60}\n")

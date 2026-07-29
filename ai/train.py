"""
RP Forge — Fine-Tuning Script
==============================
Fine-tunes a base code/instruct model on your GTA RP dataset using Unsloth + QLoRA.

Requirements:
  - NVIDIA GPU with 8+ GB VRAM (24 GB recommended for Qwen-Coder)
  - Python 3.10+
  - Run generate_dataset.py first (produces *_train.jsonl + *_val.jsonl)

Usage:
  python train.py                              # Llama 3.1 8B (default)
  python train.py --model qwen-coder           # Qwen2.5-Coder-7B (best for FiveM Lua)
  python train.py --model mistral              # Mistral 7B
  python train.py --model phi3                 # Phi-3 Mini (4 GB VRAM)
  python train.py --epochs 4 --lr 1e-4         # override hyperparams
  python train.py --max-seq 4096               # longer context for multi-file scripts
"""

import argparse
import json
from pathlib import Path

# ─── Parse args ───────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser()
parser.add_argument("--model",   default="llama3",
    choices=["llama3", "mistral", "phi3", "qwen-coder", "qwen-coder-14b"],
    help="Base model to fine-tune")
parser.add_argument("--epochs",  type=int,   default=3)
parser.add_argument("--lr",      type=float, default=1.5e-4,
    help="Learning rate (1e-4 to 2e-4 is the sweet spot for 7B LoRA)")
parser.add_argument("--lora-r",  type=int,   default=32,
    help="LoRA rank — 32 recommended for structured multi-file output")
parser.add_argument("--lora-alpha", type=int, default=64)
parser.add_argument("--lora-dropout", type=float, default=0.05)
parser.add_argument("--batch-size",  type=int, default=1)
parser.add_argument("--grad-accum",  type=int, default=8,
    help="Effective batch = batch-size × grad-accum (target 8–16)")
parser.add_argument("--max-seq", type=int, default=4096,
    help="Max sequence length — bump to 8192 for long multi-file scripts")
parser.add_argument("--warmup-ratio", type=float, default=0.05)
parser.add_argument("--eval-steps",   type=int,   default=50)
parser.add_argument("--save-steps",   type=int,   default=50)
parser.add_argument("--output",  default="./rpforge_model")
parser.add_argument("--gguf",    action="store_true",
    help="Also export a GGUF file for use with Ollama")
args = parser.parse_args()

# ─── Model selection ──────────────────────────────────────────────────────────
MODEL_MAP = {
    "llama3":         "unsloth/Meta-Llama-3.1-8B-Instruct",
    "mistral":        "unsloth/mistral-7b-instruct-v0.3",
    "phi3":           "unsloth/Phi-3-mini-4k-instruct",
    "qwen-coder":     "unsloth/Qwen2.5-Coder-7B-Instruct",
    "qwen-coder-14b": "unsloth/Qwen2.5-Coder-14B-Instruct",
}
BASE_MODEL = MODEL_MAP[args.model]
DATA_DIR   = Path(__file__).parent / "data"
OUTPUT_DIR = Path(args.output)

print(f"\n{'='*60}")
print(f"  RP Forge Fine-Tuning")
print(f"  Base model   : {BASE_MODEL}")
print(f"  Epochs       : {args.epochs}")
print(f"  Learning rate: {args.lr}")
print(f"  LoRA r/alpha : {args.lora_r}/{args.lora_alpha}")
print(f"  Max seq len  : {args.max_seq}")
print(f"  Eff. batch   : {args.batch_size * args.grad_accum}")
print(f"  Output       : {OUTPUT_DIR}")
print(f"{'='*60}\n")

# ─── Imports (done after arg parse so --help is fast) ─────────────────────────
try:
    from unsloth import FastLanguageModel
    from unsloth import is_bfloat16_supported
except ImportError:
    print("ERROR: Unsloth not installed. Run: pip install -r ai/requirements.txt")
    exit(1)

from datasets import Dataset
import torch
from trl import SFTTrainer
from transformers import TrainingArguments, EarlyStoppingCallback

# ─── Load base model ──────────────────────────────────────────────────────────
print("Loading base model…")
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name     = BASE_MODEL,
    max_seq_length = args.max_seq,
    dtype          = None,
    load_in_4bit   = True,
)

# ─── Apply LoRA adapters ──────────────────────────────────────────────────────
print("Applying LoRA…")
model = FastLanguageModel.get_peft_model(
    model,
    r              = args.lora_r,
    target_modules = [
        "q_proj", "k_proj", "v_proj", "o_proj",
        "gate_proj", "up_proj", "down_proj",
    ],
    lora_alpha     = args.lora_alpha,
    lora_dropout   = args.lora_dropout,
    bias           = "none",
    use_gradient_checkpointing = "unsloth",
    random_state   = 42,
    use_rslora     = False,
)

# ─── Load datasets ────────────────────────────────────────────────────────────
def load_jsonl(path: Path) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


CATEGORIES = ["gang_lore", "missions", "npcs", "businesses", "scripts"]

def load_split(suffix: str) -> list[dict]:
    """Load all categories for a given split suffix: 'train' or 'val'."""
    merged: list[dict] = []
    for cat in CATEGORIES:
        fpath = DATA_DIR / f"{cat}_{suffix}.jsonl"
        if not fpath.exists():
            print(f"  WARN: {fpath.name} not found — skipping")
            continue
        rows = load_jsonl(fpath)
        print(f"  {fpath.name}: {len(rows)} examples")
        merged.extend(rows)
    return merged


print("Loading train split…")
train_examples = load_split("train")
print("Loading val split…")
val_examples   = load_split("val")

if not train_examples:
    print("ERROR: No training data. Run generate_dataset.py first.")
    exit(1)

print(f"  Total train: {len(train_examples)}  |  val: {len(val_examples)}\n")

# Format into ChatML tokens
def format_example(example: dict) -> dict:
    messages = example["messages"]
    text = tokenizer.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=False,
    )
    return {"text": text}

train_ds = Dataset.from_list(train_examples).map(format_example, remove_columns=["messages", "tags"])
val_ds   = Dataset.from_list(val_examples).map(format_example,   remove_columns=["messages", "tags"]) if val_examples else None

# ─── Training configuration ───────────────────────────────────────────────────
print("Configuring trainer…")

training_kwargs = dict(
    per_device_train_batch_size = args.batch_size,
    gradient_accumulation_steps = args.grad_accum,
    warmup_ratio      = args.warmup_ratio,
    num_train_epochs  = args.epochs,
    learning_rate     = args.lr,
    fp16 = not is_bfloat16_supported(),
    bf16 = is_bfloat16_supported(),
    logging_steps     = 10,
    optim             = "adamw_8bit",
    weight_decay      = 0.01,
    lr_scheduler_type = "cosine",
    seed              = 42,
    output_dir        = str(OUTPUT_DIR / "checkpoints"),
    save_strategy     = "steps",
    save_steps        = args.save_steps,
    save_total_limit  = 3,
    report_to         = "none",
)

callbacks = []
if val_ds is not None and len(val_ds) > 0:
    training_kwargs.update(
        eval_strategy             = "steps",
        eval_steps                = args.eval_steps,
        per_device_eval_batch_size = max(1, args.batch_size),
        load_best_model_at_end    = True,
        metric_for_best_model     = "eval_loss",
        greater_is_better         = False,
    )
    callbacks.append(EarlyStoppingCallback(early_stopping_patience=3))

trainer = SFTTrainer(
    model              = model,
    tokenizer          = tokenizer,
    train_dataset      = train_ds,
    eval_dataset       = val_ds,
    dataset_text_field = "text",
    max_seq_length     = args.max_seq,
    dataset_num_proc   = 2,
    packing            = False,  # preserve example boundaries for structured output
    callbacks          = callbacks,
    args               = TrainingArguments(**training_kwargs),
)

# ─── Show VRAM usage ─────────────────────────────────────────────────────────
if torch.cuda.is_available():
    gpu_stats  = torch.cuda.get_device_properties(0)
    total_vram = round(gpu_stats.total_memory / 1024**3, 2)
    print(f"GPU: {gpu_stats.name}  |  VRAM: {total_vram} GB\n")

# ─── Train ────────────────────────────────────────────────────────────────────
print("Starting training…")
print("(10–90 minutes depending on GPU / dataset / max_seq)\n")
trainer_stats = trainer.train()

print(f"\nTraining complete!")
print(f"  Time     : {trainer_stats.metrics['train_runtime']:.0f}s")
print(f"  Samples/s: {trainer_stats.metrics['train_samples_per_second']:.1f}")
if val_ds is not None and len(val_ds) > 0:
    final_eval = trainer.evaluate()
    print(f"  Final eval_loss: {final_eval.get('eval_loss', float('nan')):.4f}")

# ─── Save model ───────────────────────────────────────────────────────────────
print(f"\nSaving model to {OUTPUT_DIR}…")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
model.save_pretrained(str(OUTPUT_DIR))
tokenizer.save_pretrained(str(OUTPUT_DIR))

meta = {
    "base_model":        BASE_MODEL,
    "epochs":            args.epochs,
    "learning_rate":     args.lr,
    "lora_r":            args.lora_r,
    "lora_alpha":        args.lora_alpha,
    "max_seq_length":    args.max_seq,
    "train_examples":    len(train_examples),
    "val_examples":      len(val_examples),
    "model_type":        args.model,
}
with open(OUTPUT_DIR / "rpforge_meta.json", "w") as f:
    json.dump(meta, f, indent=2)

print("Model saved.")

# ─── Optional GGUF export ─────────────────────────────────────────────────────
if args.gguf:
    gguf_dir = OUTPUT_DIR / "gguf"
    gguf_dir.mkdir(exist_ok=True)
    print(f"\nExporting to GGUF (q4_k_m) for Ollama…")
    model.save_pretrained_gguf(str(gguf_dir), tokenizer, quantization_method="q4_k_m")
    print(f"GGUF saved to {gguf_dir}")
    print("\nTo use with Ollama:")
    print(f"  ollama create rpforge -f {gguf_dir}/Modelfile")
    print(f"  ollama run rpforge")

print(f"\n{'='*60}")
print(f"  Done! Next steps:")
print(f"    python ai/evaluate.py --model {OUTPUT_DIR}")
print(f"    python ai/serve.py    --model {OUTPUT_DIR}")
print(f"{'='*60}\n")

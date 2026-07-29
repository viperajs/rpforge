"""
RP Forge — Evaluation Script
=============================
Scores the fine-tuned model on the held-out validation split.

For script examples, it runs automatic checks:
  - Does the output contain all 4 expected files? (fxmanifest, config, server, client)
  - Does each .lua file pass `luac -p` syntax check?
  - Does fxmanifest.lua contain required fields (fx_version, game)?
  - Does the response contain an INSTALLATION section?

For lore / mission / npc / business examples, it reports structural checks:
  - Does the output contain the expected markdown section headers?
  - Is the output length within a reasonable range?

Usage:
  python evaluate.py                         # uses ./rpforge_model
  python evaluate.py --model ./rpforge_model
  python evaluate.py --base-only             # evaluate base model (baseline)
  python evaluate.py --categories scripts    # only script validation
  python evaluate.py --limit 20              # only 20 examples per category
  python evaluate.py --report report.json    # write detailed JSON report
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

# ─── Args ─────────────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser()
parser.add_argument("--model", default="./rpforge_model",
    help="Path to fine-tuned model dir, or HF id with --base-only")
parser.add_argument("--base-only", action="store_true",
    help="Load base model (no fine-tune) — for baseline measurement")
parser.add_argument("--categories", nargs="+",
    default=["gang_lore", "missions", "npcs", "businesses", "scripts"],
    choices=["gang_lore", "missions", "npcs", "businesses", "scripts"])
parser.add_argument("--limit", type=int, default=0,
    help="Max examples per category (0 = all)")
parser.add_argument("--max-tokens", type=int, default=3500)
parser.add_argument("--temperature", type=float, default=0.3,
    help="Default 0.3 for deterministic eval; lore may be more permissive")
parser.add_argument("--report", default="",
    help="Optional path to write JSON report with per-example scores")
args = parser.parse_args()

DATA_DIR = Path(__file__).parent / "data"


# ─── Validators ───────────────────────────────────────────────────────────────

def have_luac() -> bool:
    try:
        res = subprocess.run(["luac", "-v"], capture_output=True, text=True, timeout=3)
        return res.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


LUAC_AVAILABLE = have_luac()


def validate_lua_syntax(code: str) -> tuple[bool, str]:
    if not LUAC_AVAILABLE:
        return True, "luac not installed — syntax check skipped"
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False, encoding="utf-8") as f:
        f.write(code)
        path = f.name
    try:
        res = subprocess.run(["luac", "-p", path], capture_output=True, text=True, timeout=5)
        return res.returncode == 0, res.stderr.strip()
    finally:
        os.unlink(path)


def validate_fxmanifest(code: str) -> tuple[bool, list[str]]:
    issues: list[str] = []
    if not re.search(r"fx_version\s+['\"]", code):
        issues.append("missing fx_version")
    if not re.search(r"game\s+['\"]gta5['\"]", code):
        issues.append("missing game 'gta5'")
    return not issues, issues


def extract_files(response: str) -> dict[str, str]:
    pattern = re.compile(
        r"===\s*([^\n=]+?)\s*===\s*\n(.*?)(?====\s*[^\n=]+\s*===|\Z)",
        re.DOTALL,
    )
    return {m.group(1).strip(): m.group(2).strip() for m in pattern.finditer(response)}


def score_script(response: str) -> dict:
    files = extract_files(response)
    file_names = set(files.keys())
    lua_results: dict[str, bool] = {}
    for name, code in files.items():
        if name.endswith(".lua"):
            ok, _ = validate_lua_syntax(code)
            lua_results[name] = ok

    fx_ok, fx_issues = (False, ["fxmanifest.lua missing"])
    if "fxmanifest.lua" in files:
        fx_ok, fx_issues = validate_fxmanifest(files["fxmanifest.lua"])

    all_lua_valid = bool(lua_results) and all(lua_results.values())
    has_all_four = all(n in file_names for n in ("fxmanifest.lua", "config.lua", "server.lua", "client.lua"))
    has_install  = bool(re.search(r"\b(INSTALLATION|Installation|## *Install)\b", response))

    return {
        "has_fxmanifest":   "fxmanifest.lua" in file_names,
        "has_config":       "config.lua"     in file_names,
        "has_server":       "server.lua"     in file_names,
        "has_client":       "client.lua"     in file_names,
        "has_all_four":     has_all_four,
        "lua_valid":        lua_results,
        "all_lua_valid":    all_lua_valid,
        "fxmanifest_valid": fx_ok,
        "fxmanifest_issues": fx_issues,
        "has_installation": has_install,
        "file_count":       len(files),
        "passed":           has_all_four and all_lua_valid and fx_ok,
    }


EXPECTED_HEADERS = {
    "gang_lore":  ["Origin", "Leadership", "Territory", "Rivals", "Business Operations", "Recruitment Rules"],
    "missions":   ["Mission Briefing", "Objectives", "Key NPCs", "Rewards", "Complications & Twists", "Admin Notes"],
    "npcs":       ["Character Profile", "Backstory", "Personality & Quirks", "Dialogue Lines", "Relationships & Connections", "RP Notes for Admins"],
    "businesses": ["Business Overview", "History & Backstory", "Services & Menu", "Staff Directory", "Secrets & Hidden Operations", "RP Integration Tips"],
}


def score_markdown(response: str, category: str) -> dict:
    expected = EXPECTED_HEADERS.get(category, [])
    found    = [h for h in expected if h.lower() in response.lower()]
    return {
        "expected_headers":  len(expected),
        "found_headers":     len(found),
        "missing_headers":   [h for h in expected if h not in found],
        "length_chars":      len(response),
        "passed":            len(found) == len(expected) and len(response) > 400,
    }


# ─── Model loader (same shape as serve.py) ────────────────────────────────────

class Generator:
    def generate(self, system: str, user: str, max_tokens: int, temperature: float) -> str:
        raise NotImplementedError


class UnslothGenerator(Generator):
    def __init__(self, model_path: str, base_only: bool):
        from unsloth import FastLanguageModel
        model_id = "unsloth/Meta-Llama-3.1-8B-Instruct" if base_only else model_path
        print(f"Loading {model_id}…")
        self.model, self.tokenizer = FastLanguageModel.from_pretrained(
            model_name     = model_id,
            max_seq_length = 4096,
            dtype          = None,
            load_in_4bit   = True,
        )
        FastLanguageModel.for_inference(self.model)
        print("Model loaded.\n")

    def generate(self, system: str, user: str, max_tokens: int, temperature: float) -> str:
        import torch
        messages = [
            {"role": "system", "content": system},
            {"role": "user",   "content": user},
        ]
        input_ids = self.tokenizer.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True, return_tensors="pt",
        ).to(self.model.device)
        with torch.no_grad():
            out = self.model.generate(
                input_ids,
                max_new_tokens = max_tokens,
                temperature    = temperature,
                top_p          = 0.9,
                do_sample      = temperature > 0,
                use_cache      = True,
                pad_token_id   = self.tokenizer.eos_token_id,
            )
        new_tokens = out[0][input_ids.shape[-1]:]
        return self.tokenizer.decode(new_tokens, skip_special_tokens=True).strip()


# ─── Eval loop ────────────────────────────────────────────────────────────────

def load_val(category: str) -> list[dict]:
    path = DATA_DIR / f"{category}_val.jsonl"
    if not path.exists():
        print(f"  WARN: {path.name} not found — run generate_dataset.py first")
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def temperature_for(category: str) -> float:
    if category == "scripts":
        return args.temperature  # default 0.3
    return max(args.temperature, 0.7)


def max_tokens_for(category: str) -> int:
    return args.max_tokens if category == "scripts" else 1800


def summarize_scripts(scores: list[dict]) -> dict:
    n = len(scores)
    if n == 0:
        return {}
    pct = lambda key: round(100 * sum(1 for s in scores if s.get(key)) / n, 1)
    return {
        "count":               n,
        "pct_all_four_files":  pct("has_all_four"),
        "pct_all_lua_valid":   pct("all_lua_valid"),
        "pct_fxmanifest_valid": pct("fxmanifest_valid"),
        "pct_has_installation": pct("has_installation"),
        "pct_passed":          pct("passed"),
    }


def summarize_markdown(scores: list[dict]) -> dict:
    n = len(scores)
    if n == 0:
        return {}
    total_expected = sum(s["expected_headers"] for s in scores)
    total_found    = sum(s["found_headers"]    for s in scores)
    return {
        "count":              n,
        "pct_all_headers":    round(100 * sum(1 for s in scores if s["passed"]) / n, 1),
        "header_coverage":    round(100 * total_found / total_expected, 1) if total_expected else 0.0,
        "avg_length_chars":   round(sum(s["length_chars"] for s in scores) / n),
    }


def run() -> int:
    if not any((DATA_DIR / f"{c}_val.jsonl").exists() for c in args.categories):
        print("ERROR: No _val.jsonl files found. Run: python ai/generate_dataset.py")
        return 1

    gen = UnslothGenerator(args.model, args.base_only)

    report: dict = {"model": args.model, "base_only": args.base_only, "categories": {}}

    for category in args.categories:
        val = load_val(category)
        if args.limit > 0:
            val = val[: args.limit]
        if not val:
            continue
        print(f"\n── {category} — {len(val)} examples ──")
        temp  = temperature_for(category)
        max_t = max_tokens_for(category)

        scores: list[dict] = []
        for i, ex in enumerate(val):
            msgs = ex["messages"]
            system = msgs[0]["content"]
            user   = msgs[1]["content"]
            try:
                response = gen.generate(system, user, max_t, temp)
            except Exception as e:
                print(f"  [{i}] generation failed: {e}")
                continue

            if category == "scripts":
                s = score_script(response)
            else:
                s = score_markdown(response, category)
            scores.append(s)
            marker = "✓" if s.get("passed") else "✗"
            print(f"  [{i+1:>2}/{len(val)}] {marker}")

        summary = summarize_scripts(scores) if category == "scripts" else summarize_markdown(scores, )
        report["categories"][category] = {"summary": summary, "scores": scores if args.report else None}

        print(f"  summary: {summary}")

    print("\n══════════════════════════════════════════════════════")
    print("  Evaluation summary")
    print("══════════════════════════════════════════════════════")
    for cat, data in report["categories"].items():
        print(f"  {cat:>10}: {data['summary']}")
    if not LUAC_AVAILABLE:
        print("\n  NOTE: luac not installed — Lua syntax validation was skipped.")
        print("        Install: brew install lua   (or apt install lua5.4)")

    if args.report:
        with open(args.report, "w") as f:
            json.dump(report, f, indent=2)
        print(f"\n  Detailed report: {args.report}")

    return 0


if __name__ == "__main__":
    sys.exit(run())

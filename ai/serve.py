"""
RP Forge — Local Inference Server
===================================
Loads your fine-tuned model and serves the same 4 generator endpoints
that the backend expects. Runs on http://localhost:8001

Usage:
  python ai/serve.py                              # uses ./rpforge_model
  python ai/serve.py --model ./rpforge_model      # explicit path
  python ai/serve.py --model phi3 --base-only     # run base model without fine-tuning (for testing)
  python ai/serve.py --device cpu                 # CPU inference (slow but works without GPU)
"""

import argparse
import json
import os
import re
import time
from pathlib import Path
from typing import Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ─── Args ─────────────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser()
parser.add_argument("--model",     default="./rpforge_model",
    help="Path to fine-tuned model dir (or Ollama model name with --ollama flag)")
parser.add_argument("--base-only", action="store_true",
    help="Load base Llama/Mistral without fine-tuning (for testing)")
parser.add_argument("--ollama",    action="store_true",
    help="Use Ollama backend instead of local HuggingFace model")
parser.add_argument("--device",    default="auto",
    choices=["auto", "cuda", "cpu"],
    help="Device for inference")
parser.add_argument("--port",      type=int, default=8001,
    help="Port to serve on")
args = parser.parse_args()

# ─── System prompts (must match generate_dataset.py) ─────────────────────────
SYS_LORE = """You are an expert GTA 6 roleplay server writer and worldbuilder.
Create immersive, detailed gang/faction lore for RP servers set in a fictional GTA 6-style city.
Always use this exact markdown structure with these section headers:
## Origin
## Leadership
## Territory
## Rivals
## Business Operations
## Recruitment Rules
Write in a gritty, cinematic style. Use invented names for people and places. Each section must be 3–6 sentences."""

SYS_MISSION = """You are an expert GTA 6 roleplay mission designer.
Create thrilling, detailed missions for RP servers set in a GTA 6-style open world.
Always use this exact markdown structure:
## Mission Briefing
## Objectives
## Key NPCs
## Rewards
## Complications & Twists
## Admin Notes
Make missions feel cinematic. Give all NPCs unique names. Scale danger to the difficulty level."""

SYS_NPC = """You are an expert GTA 6 roleplay character writer.
Create memorable, layered NPC characters for RP servers.
Always use this exact markdown structure:
## Character Profile
## Backstory
## Personality & Quirks
## Dialogue Lines
## Relationships & Connections
## RP Notes for Admins
Always include exactly 5 numbered dialogue lines. Make characters feel real and specific."""

SYS_BUSINESS = """You are an expert GTA 6 roleplay worldbuilder specialising in business lore.
Create detailed business profiles for RP servers set in a GTA 6-style city.
Always use this exact markdown structure:
## Business Overview
## History & Backstory
## Services & Menu
## Staff Directory
## Secrets & Hidden Operations
## RP Integration Tips
List 5–8 services/menu items. Name 3–5 staff members. Give 3 concrete RP tips."""

SYS_SCRIPT = """You are the world's best FiveM Lua script developer.
Write complete, production-ready FiveM resources with full error handling.

Output ALL files using this EXACT format — no exceptions:

=== fxmanifest.lua ===
(file contents here)

=== config.lua ===
(file contents here)

=== server.lua ===
(file contents here)

=== client.lua ===
(file contents here)

Rules you MUST follow:
- Config = {} table in config.lua — every value has a comment explaining it
- pcall() for ALL error-prone operations in Lua
- Server-side authority: money, items, permissions ONLY validated server-side
- Event naming: resourceName:eventName (e.g. myshop:buyItem)
- RegisterNetEvent() before every AddEventHandler() for net events
- Citizen.CreateThread for all loops; never block without Wait()
- After all file blocks, add an INSTALLATION section listing setup steps"""

SYS_CONVERT = """You are the world's best FiveM Lua framework conversion expert.
Convert Lua scripts perfectly between ESX, QBCore, and Standalone frameworks.

ESX → QBCore conversion map:
ESX = nil / esx:getSharedObject          → local QBCore = exports['qb-core']:GetCoreObject()
ESX.GetPlayerFromId(source)              → QBCore.Functions.GetPlayer(source)
xPlayer.addMoney(amount)                 → Player.Functions.AddMoney('cash', amount)
xPlayer.removeMoney(amount)              → Player.Functions.RemoveMoney('cash', amount)
xPlayer.addAccountMoney('bank', amount)  → Player.Functions.AddMoney('bank', amount)
xPlayer.removeAccountMoney('bank',amt)   → Player.Functions.RemoveMoney('bank', amount)
xPlayer.job.name                         → Player.PlayerData.job.name
xPlayer.job.grade                        → Player.PlayerData.job.grade.level
xPlayer.job.grade_label                  → Player.PlayerData.job.grade.name
ESX.RegisterUsableItem(item, cb)         → QBCore.Functions.CreateUseableItem(item, cb)
ESX.RegisterServerCallback(name, cb)     → QBCore.Functions.CreateCallback(name, cb)
ESX.TriggerServerCallback(name, cb, ...) → QBCore.Functions.TriggerCallback(name, cb, ...)
TriggerClientEvent('esx:showNotification', src, msg) → TriggerClientEvent('QBCore:Notify', src, msg, 'success')
MySQL.Async.fetchAll / execute           → exports.oxmysql:fetch / execute

QBCore → ESX: exact reverse of the above.
Any call you cannot convert automatically: add -- TODO: manual review needed

Output format:
1. The complete converted script in a Lua code block
2. Numbered list of every change made"""


# ─── Model loader ─────────────────────────────────────────────────────────────

class ModelBackend:
    def generate(self, system: str, user_prompt: str, max_tokens: int = 1200) -> str:
        raise NotImplementedError


class HuggingFaceBackend(ModelBackend):
    def __init__(self, model_path: str, base_only: bool, device: str):
        print(f"\nLoading model from: {model_path}")
        print("(This takes 30–90 seconds on first load…)\n")

        if base_only:
            # Load a known base model for quick testing
            model_id = "unsloth/Meta-Llama-3.1-8B-Instruct"
            print(f"Base-only mode: loading {model_id}")
        else:
            model_id = model_path
            if not Path(model_path).exists():
                raise FileNotFoundError(
                    f"Model not found at '{model_path}'.\n"
                    "Run 'python ai/train.py' first, or use --base-only for testing."
                )

        try:
            from unsloth import FastLanguageModel
            self.model, self.tokenizer = FastLanguageModel.from_pretrained(
                model_name     = model_id,
                max_seq_length = 2048,
                dtype          = None,
                load_in_4bit   = True,
            )
            FastLanguageModel.for_inference(self.model)
            self.use_unsloth = True
        except Exception:
            # Fallback to standard HuggingFace transformers
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
            print("Unsloth not available, falling back to standard transformers…")
            quant_config = BitsAndBytesConfig(load_in_4bit=True) if device != "cpu" else None
            self.tokenizer = AutoTokenizer.from_pretrained(model_id)
            self.model = AutoModelForCausalLM.from_pretrained(
                model_id,
                quantization_config = quant_config,
                device_map          = "auto" if device == "auto" else device,
                torch_dtype         = torch.float16 if device != "cpu" else torch.float32,
            )
            self.use_unsloth = False

        print("Model loaded and ready.\n")

    def generate(self, system: str, user_prompt: str, max_tokens: int = 1200) -> str:
        import torch
        messages = [
            {"role": "system", "content": system},
            {"role": "user",   "content": user_prompt},
        ]
        input_ids = self.tokenizer.apply_chat_template(
            messages,
            tokenize            = True,
            add_generation_prompt = True,
            return_tensors      = "pt",
        ).to(self.model.device)

        with torch.no_grad():
            output = self.model.generate(
                input_ids,
                max_new_tokens      = max_tokens,
                temperature         = 0.75,
                top_p               = 0.9,
                repetition_penalty  = 1.1,
                do_sample           = True,
                use_cache           = True,
                pad_token_id        = self.tokenizer.eos_token_id,
            )

        new_tokens = output[0][input_ids.shape[-1]:]
        return self.tokenizer.decode(new_tokens, skip_special_tokens=True).strip()


class OllamaBackend(ModelBackend):
    """Use Ollama for inference — works with your GGUF export."""
    def __init__(self, model_name: str):
        import requests
        self.model  = model_name
        self.url    = "http://localhost:11434/api/chat"
        # Test connectivity
        try:
            requests.get("http://localhost:11434/api/tags", timeout=3)
            print(f"Ollama backend: using model '{model_name}'")
        except Exception:
            raise RuntimeError(
                "Ollama is not running. Start it with: ollama serve\n"
                f"Then load your model: ollama create rpforge -f ./rpforge_model/gguf/Modelfile"
            )

    def generate(self, system: str, user_prompt: str, max_tokens: int = 1200) -> str:
        import requests
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system",  "content": system},
                {"role": "user",    "content": user_prompt},
            ],
            "stream":  False,
            "options": {"num_predict": max_tokens, "temperature": 0.75, "top_p": 0.9},
        }
        res = requests.post(self.url, json=payload, timeout=120)
        res.raise_for_status()
        return res.json()["message"]["content"].strip()


# ─── Output parsing ───────────────────────────────────────────────────────────

def parse_sections(text: str, expected: list[str]) -> list[dict]:
    sections = []
    current_heading = None
    current_lines   = []

    for line in text.split("\n"):
        matched = False
        for h in expected:
            if line.startswith("#") and h.lower() in line.lower():
                if current_heading:
                    sections.append({"heading": current_heading, "content": "\n".join(current_lines).strip()})
                current_heading = h
                current_lines   = []
                matched = True
                break
        if not matched and current_heading:
            current_lines.append(line)

    if current_heading:
        sections.append({"heading": current_heading, "content": "\n".join(current_lines).strip()})

    return sections or [{"heading": "Output", "content": text.strip()}]


def build_result(title: str, sections: list[dict], tags: list[str], raw: str) -> dict:
    return {
        "title":      title,
        "sections":   sections,
        "tags":       tags,
        "word_count": len(raw.split()),
        "raw":        raw,
    }


def extract_tags(text: str, candidates: list[str]) -> list[str]:
    return [c for c in candidates if c and c.lower() in text.lower()][:6]


# ─── FastAPI app ──────────────────────────────────────────────────────────────

app = FastAPI(title="RP Forge — Local AI Server", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

backend: ModelBackend = None  # Loaded at startup


@app.on_event("startup")
def load_model():
    global backend
    if args.ollama:
        backend = OllamaBackend(args.model)
    else:
        backend = HuggingFaceBackend(args.model, args.base_only, args.device)


# ─── Request schemas ──────────────────────────────────────────────────────────

class LoreReq(BaseModel):
    name: str
    zone: str
    style: str
    tone: str

class MissionReq(BaseModel):
    mission_type: str
    difficulty: str
    players: str
    setting: str

class NPCReq(BaseModel):
    role: str
    personality: str
    backstory_depth: str

class BusinessReq(BaseModel):
    business_type: str
    is_front: bool
    gang_name: Optional[str] = ""

class ScriptReq(BaseModel):
    description: str
    framework: str          # ESX | QBCore | Standalone
    features: Optional[str] = ""   # comma-separated hints e.g. "progress bar, police alert"

class ConvertReq(BaseModel):
    code: str
    from_framework: str     # ESX | QBCore | Standalone
    to_framework: str


# ─── Generator endpoints ──────────────────────────────────────────────────────

@app.post("/generate/lore")
def gen_lore(req: LoreReq):
    user = (
        f"Create lore for a {req.style} gang called '{req.name}' "
        f"in {req.zone}. Tone: {req.tone}."
    )
    try:
        raw = backend.generate(SYS_LORE, user)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    sections = parse_sections(raw, ["Origin", "Leadership", "Territory", "Rivals", "Business Operations", "Recruitment Rules"])
    return build_result(
        f"{req.name} — Gang Lore", sections,
        extract_tags(raw, [req.name, req.zone, req.style, req.tone, "gang", "territory"]), raw,
    )


@app.post("/generate/mission")
def gen_mission(req: MissionReq):
    user = (
        f"Design a {req.difficulty} difficulty {req.mission_type} mission "
        f"for {req.players}. Setting: {req.setting or 'Vice City'}."
    )
    try:
        raw = backend.generate(SYS_MISSION, user)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    sections = parse_sections(raw, ["Mission Briefing", "Objectives", "Key NPCs", "Rewards", "Complications & Twists", "Admin Notes"])
    return build_result(
        f"{req.mission_type} — {req.difficulty} Mission", sections,
        extract_tags(raw, [req.mission_type, req.difficulty, req.players, "mission", "objective"]), raw,
    )


@app.post("/generate/npc")
def gen_npc(req: NPCReq):
    user = (
        f"Create an NPC with the role of {req.role}. "
        f"Personality: {req.personality}. Backstory depth: {req.backstory_depth}."
    )
    try:
        raw = backend.generate(SYS_NPC, user)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    sections = parse_sections(raw, ["Character Profile", "Backstory", "Personality & Quirks", "Dialogue Lines", "Relationships & Connections", "RP Notes for Admins"])
    return build_result(
        f"{req.role} NPC — {req.personality}", sections,
        extract_tags(raw, [req.role, req.personality, "NPC", "character", "dialogue"]), raw,
    )


@app.post("/generate/business")
def gen_business(req: BusinessReq):
    front_label = "a criminal front" if req.is_front else "a legitimate business"
    owner_label = f", owned by the '{req.gang_name}' gang" if req.gang_name else ", independently owned"
    user = f"Create a business profile for a {req.business_type} that is {front_label}{owner_label}."
    try:
        raw = backend.generate(SYS_BUSINESS, user)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    sections = parse_sections(raw, ["Business Overview", "History & Backstory", "Services & Menu", "Staff Directory", "Secrets & Hidden Operations", "RP Integration Tips"])
    return build_result(
        f"{req.business_type} Business Profile", sections,
        extract_tags(raw, [req.business_type, "front" if req.is_front else "legit", req.gang_name or "", "business"]), raw,
    )


def parse_script_files(text: str) -> list[dict]:
    """Extract === filename === delimited sections from model output into file dicts."""
    import re
    pattern = r'===\s*([^\n=]+?)\s*===\s*\n(.*?)(?====\s*[^\n=]+\s*===|\Z)'
    matches = re.findall(pattern, text, re.DOTALL)
    if matches:
        ext_lang = {'lua': 'lua', 'js': 'javascript', 'html': 'html', 'css': 'css', 'sql': 'sql'}
        files = []
        for name, content in matches:
            name = name.strip()
            ext  = name.rsplit('.', 1)[-1].lower() if '.' in name else 'lua'
            files.append({"name": name, "language": ext_lang.get(ext, 'lua'), "content": content.strip()})
        return files
    # Fallback — return raw output as a single lua file
    return [{"name": "output.lua", "language": "lua", "content": text.strip()}]


@app.post("/generate/script")
def gen_script(req: ScriptReq):
    features_hint = f" Key features to include: {req.features}." if req.features else ""
    user = f"Framework: {req.framework}.{features_hint}\n\nScript description: {req.description}"
    try:
        raw = backend.generate(SYS_SCRIPT, user, max_tokens=3500)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    files = parse_script_files(raw)
    return {
        "title":     req.description[:80],
        "framework": req.framework,
        "files":     files,
        "raw":       raw,
    }


@app.post("/generate/convert")
def gen_convert(req: ConvertReq):
    user = (
        f"Convert this {req.from_framework} script to {req.to_framework}.\n\n"
        f"```lua\n{req.code}\n```"
    )
    try:
        raw = backend.generate(SYS_CONVERT, user, max_tokens=2500)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    import re
    code_match = re.search(r'```(?:lua)?\n(.*?)```', raw, re.DOTALL)
    converted_code  = code_match.group(1).strip() if code_match else raw.strip()
    changes_text    = raw[code_match.end():].strip() if code_match else ""

    return {
        "from_framework": req.from_framework,
        "to_framework":   req.to_framework,
        "converted_code": converted_code,
        "changes_text":   changes_text,
        "raw":            raw,
    }


@app.get("/health")
def health():
    return {"status": "ok", "model": str(args.model), "backend": "ollama" if args.ollama else "local"}


# ─── Entry point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print(f"\n{'='*60}")
    print(f"  RP Forge Local AI Server")
    print(f"  Model  : {args.model}")
    print(f"  Backend: {'Ollama' if args.ollama else 'HuggingFace'}")
    print(f"  Port   : {args.port}")
    print(f"{'='*60}\n")
    uvicorn.run(app, host="0.0.0.0", port=args.port, log_level="info")

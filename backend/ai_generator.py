"""
RP Forge — AI Generator (Local Model Bridge)
=============================================
Calls the local inference server (ai/serve.py) running on localhost:8001.
No external API key required.
"""

import os
import httpx
from dotenv import load_dotenv

load_dotenv()

# Local inference server started by ai/serve.py
AI_SERVER = os.getenv("AI_SERVER_URL", "http://localhost:8001")

# Shared async HTTP client (reused across requests)
_client = httpx.AsyncClient(timeout=120.0)   # 120s — local inference can be slow on first call


async def _post(endpoint: str, payload: dict) -> dict:
    """POST to the local AI server and return the JSON result."""
    url = f"{AI_SERVER}{endpoint}"
    try:
        res = await _client.post(url, json=payload)
        res.raise_for_status()
        return res.json()
    except httpx.ConnectError:
        raise RuntimeError(
            f"Cannot reach local AI server at {AI_SERVER}. "
            "Start it with: python ai/serve.py"
        )
    except httpx.HTTPStatusError as e:
        detail = e.response.text
        raise RuntimeError(f"AI server error ({e.response.status_code}): {detail}")


async def generate_gang_lore(name: str, zone: str, style: str, tone: str) -> dict:
    return await _post("/generate/lore", {
        "name":  name,
        "zone":  zone,
        "style": style,
        "tone":  tone,
    })


async def generate_mission(mission_type: str, difficulty: str, players: str, setting: str) -> dict:
    return await _post("/generate/mission", {
        "mission_type": mission_type,
        "difficulty":   difficulty,
        "players":      players,
        "setting":      setting,
    })


async def generate_npc(role: str, personality: str, backstory_depth: str) -> dict:
    return await _post("/generate/npc", {
        "role":            role,
        "personality":     personality,
        "backstory_depth": backstory_depth,
    })


async def generate_business(business_type: str, is_front: bool, gang_name: str) -> dict:
    return await _post("/generate/business", {
        "business_type": business_type,
        "is_front":      is_front,
        "gang_name":     gang_name,
    })


async def generate_script(description: str, framework: str, features: str = "") -> dict:
    return await _post("/generate/script", {
        "description": description,
        "framework":   framework,
        "features":    features,
    })


async def convert_script(code: str, from_framework: str, to_framework: str) -> dict:
    return await _post("/generate/convert", {
        "code":           code,
        "from_framework": from_framework,
        "to_framework":   to_framework,
    })

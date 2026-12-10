"""Live check of the Plan step's questions (first_build.py) — calls the real
Anthropic API (Claude Haiku 5.5), about $0.001 a prompt. Not part of the
test_*.py loop: run it by hand.

    cd backend && python3 tests/manual_verify_guided_questions.py

For each prompt it prints whether the model says it needs answers, the
language it wrote in, the questions, the token usage and what the call cost,
against first_build's €0.01 cap.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import first_build  # noqa: E402
from ai_generator import write_questions  # noqa: E402
from model_tiers import PRICING, QUESTIONS_COST_CAP_EUR, QUESTIONS_MODEL  # noqa: E402

USD_TO_EUR = float(os.getenv("USD_TO_EUR", "0.86"))

PROMPTS = [
    # Generation #251, the prompt this change was made for (Bulgarian in Latin letters).
    ("Nay-dobriyat /tur tournament menu pvp", "QBCore"),
    ("Искам скрипт за шофьорски курсове", "ESX"),
    ("police garage with job vehicles", "Qbox"),
    # Detailed enough to plan without questions (60+ words never reach the model;
    # this one sits between the thresholds).
    ("A /carwash command for every player: they drive into one of three wash bays set in config.lua, "
     "pay $50 from cash through the framework, the car gets cleaned and the dirt level reset.", "QBCore"),
]


def cost_usd(usage: dict) -> float:
    p = PRICING[QUESTIONS_MODEL]
    return (usage.get("input_tokens", 0) * p["input"] + usage.get("output_tokens", 0) * p["output"]
            + usage.get("cache_read_input_tokens", 0) * p["cache_read"]
            + usage.get("cache_creation_input_tokens", 0) * p["cache_write"]) / 1_000_000


async def main() -> int:
    worst = 0.0
    for idea, framework in PROMPTS:
        print("=" * 78)
        print(f"{idea!r}  ({len(idea.split())} words, picked {framework}, gate says {first_build.decide(idea)})")
        answer, usage = await write_questions(idea, framework)
        usd = cost_usd(usage)
        worst = max(worst, usd)
        print(f"usage {json.dumps(usage)}")
        print(f"cost ${usd:.5f} = €{usd * USD_TO_EUR:.5f}")
        if answer is None:
            print("no usable answer (the page would show the fixed questions)")
            continue
        print(f"needs_clarification={answer['needs_clarification']} language={answer['language']!r}")
        q = first_build.question_set(idea, framework, answer)
        print(q["intro"])
        for x in q["questions"]:
            opts = " | ".join(o["label"] for o in x["options"])
            print(f"  - {x['label']}  [{opts}]  prefill={x['answer']!r}")
        print(f"  submit={q['submit']!r} skip={q['skip']!r} free_text={q['free_text']!r}")
    print("=" * 78)
    eur = worst * USD_TO_EUR
    print(f"most expensive call: ${worst:.5f} = €{eur:.5f} (cap €{QUESTIONS_COST_CAP_EUR})")
    return 0 if eur <= QUESTIONS_COST_CAP_EUR else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

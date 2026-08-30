"""Manual verification harness — needs the local AI server (Ollama) running.

Checks the rewritten Prompt Builder on *real* model output, which the automated
suite cannot: `tests/test_prompt_builder_spec.py` proves the classification and
the injected template deterministically, this proves the model then honours them.

    python3 ai/serve.py --ollama --model llama3.1:latest --port 8001
    python3 backend/tests/manual_verify_prompt_builder.py

Free — the Prompt Builder runs on the local model, not the Anthropic API. It
calls the AI server directly, so no user credits are involved either.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from bg_translate import to_english  # noqa: E402

AI_SERVER = os.getenv("AI_SERVER_URL", "http://localhost:8001").rstrip("/")

# (idea, framework, expected type, extra English-output check)
CASES = [
    ("a drug script", "QBCore", "ECONOMIC", False),
    ("custom hud", "QBCore", "DISPLAY-ONLY", False),
    # Task 2's acceptance case: Bulgarian in, English display-only spec out.
    ("искам хъд със скорост и гориво", "QBCore", "DISPLAY-ONLY", True),
]

# Phrases that must never appear in a DISPLAY-ONLY prompt.
_DISPLAY_FORBIDDEN = (
    r"server\.lua",
    r"items? involved",
    r"server[- ]side validation",
    r"server[- ]side check",
    r"\boxmysql\b",
    r"\bdatabase\b",
)
# Systems QBCore does not have.
_INVENTED = (r"mission system", r"mission objective", r"built[- ]in crafting")


def post(idea: str, framework: str) -> dict:
    body = json.dumps({"idea": idea, "framework": framework}).encode()
    req = urllib.request.Request(
        f"{AI_SERVER}/generate/expand-prompt", data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read())


def check(failures, ok, label, detail=""):
    print(f"  [{'OK' if ok else 'FAIL'}] {label}{(': ' + detail) if detail else ''}")
    if not ok:
        failures.append(label + ((": " + detail) if detail else ""))


def main() -> int:
    try:
        urllib.request.urlopen(f"{AI_SERVER}/", timeout=5)
    except urllib.error.HTTPError:
        pass  # a 404 on / still means the server is up
    except Exception as e:
        print(f"AI server not reachable at {AI_SERVER} ({e}).\n"
              "Start it with: python3 ai/serve.py --ollama --model llama3.1:latest")
        return 2

    failures: "list[str]" = []
    for idea, framework, expected_type, expect_english in CASES:
        print(f"\n{'=' * 68}\nidea: {idea!r}  framework={framework}\n{'=' * 68}")

        sent = to_english(idea)["text"]   # the backend translates before posting
        if sent != idea:
            print(f"  translated → {sent!r}")

        result = post(sent, framework)
        prompt = result.get("prompt", "")
        print(f"  resource_type: {result.get('resource_type')}")
        print("-" * 68)
        print(prompt)
        print("-" * 68)

        check(failures, result.get("resource_type") == expected_type,
              f"classified {expected_type}", str(result.get("resource_type")))

        if expect_english:
            check(failures, not re.search(r"[Ѐ-ӿ]", prompt),
                  "prompt is English (no Cyrillic left)")

        if expected_type == "DISPLAY-ONLY":
            for pattern in _DISPLAY_FORBIDDEN:
                hit = re.search(pattern, prompt, re.IGNORECASE)
                check(failures, hit is None,
                      f"display-only prompt omits /{pattern}/",
                      hit.group(0) if hit else "")

        for pattern in _INVENTED:
            hit = re.search(pattern, prompt, re.IGNORECASE)
            check(failures, hit is None, f"no invented system /{pattern}/",
                  hit.group(0) if hit else "")

        check(failures, "=== filename.ext ===" in prompt and "gta5" in prompt,
              "output-format rules present at the end")

    print("\n" + "=" * 68)
    if failures:
        print(f"FAILED — {len(failures)} problem(s):")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("PASS — every idea classified correctly and its template honoured.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

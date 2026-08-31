"""Manual verification harness — calls the live Anthropic API.

Generates one money-handling script per framework (QBCore / Qbox / ESX /
Standalone) and asserts each one uses *its own* API surface, exactly as the
FRAMEWORK API REFERENCE section of ai/prompts/scriptforge_system.md specifies,
with the correct guard pattern before any reward is granted.

Spends a small amount of API credits (4 generations). Not part of the automated
suite — its name deliberately does not match ``test_*.py``.

    ANTHROPIC_API_KEY=… python3 backend/tests/manual_verify_framework_api.py
    ANTHROPIC_API_KEY=… python3 backend/tests/manual_verify_framework_api.py QBCore ESX
"""
import asyncio
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from ai_generator import generate_script  # noqa: E402
from script_validator import (  # noqa: E402
    find_unchecked_remove_then_add,
    validate_script_files,
)

# One money-handling request, phrased identically for every framework so the
# only variable is the framework routing.
PROMPT = (
    "A small shop resource. A player uses /buywater at the shop marker and is "
    "charged $150 from their bank; only if the charge succeeds do they receive "
    "one water_bottle item and a success notification. If they cannot afford "
    "it, notify them and give nothing."
)

FRAMEWORKS = ["QBCore", "Qbox", "ESX", "Standalone"]


def _all_text(files):
    return "\n".join(f["content"] for f in files)


def _lua_files(files):
    return [f for f in files if f["name"].lower().endswith(".lua")]


def _hits(text, pattern, flags=0):
    return re.findall(pattern, text, flags)


def _check(results, ok, label, detail=""):
    print(f"[{'OK' if ok else 'FAIL'}] {label}{(': ' + detail) if detail else ''}")
    if not ok:
        results.append(label + ((": " + detail) if detail else ""))


# ── per-framework expectations ───────────────────────────────────────────────

def verify_qbcore(files, text, results):
    _check(results, "exports['qb-core']:GetCoreObject()" in text,
           "QBCore core object import present")
    _check(results, bool(_hits(text, r"QBCore\.Functions\.GetPlayer\s*\(")),
           "QBCore.Functions.GetPlayer used")
    _check(results, bool(_hits(text, r"\.Functions\.RemoveMoney\s*\(")),
           "Player.Functions.RemoveMoney used for the charge")
    # QBCore money types are cash / bank / crypto — black_money is ESX only.
    _check(results, not _hits(text, r"['\"]black_money['\"]"),
           "no ESX 'black_money' account", str(_hits(text, r"['\"]black_money['\"]")))
    # No cross-framework leakage.
    for foreign in (r"exports\.qbx_core", r"\bESX\b", r"getSharedObject",
                    r"addAccountMoney", r"removeAccountMoney"):
        _check(results, not _hits(text, foreign),
               f"no foreign API {foreign}")


def verify_qbox(files, text, results):
    for banned in (r"exports\['qb-core'\]", r"GetCoreObject", r"QBCore\.",
                   r"qb-inventory"):
        _check(results, not _hits(text, banned), f"Qbox: no {banned}")
    _check(results, bool(_hits(text, r"exports\.qbx_core:GetPlayer\s*\(")),
           "exports.qbx_core:GetPlayer used")
    _check(results, bool(_hits(text, r"exports\.qbx_core:RemoveMoney\s*\(")),
           "exports.qbx_core:RemoveMoney used for the charge")
    # GetPlayer must be nil-checked.
    nil_checked = bool(re.search(
        r"exports\.qbx_core:GetPlayer\s*\([^\n]*\)[\s\S]{0,200}?if\s+not\s+\w+\s+then",
        text,
    ))
    _check(results, nil_checked, "Qbox GetPlayer result is nil-checked")
    # Job grades, if compared at all, are compared numerically.
    _check(results, not _hits(text, r"grade(?:\.level)?\s*[=~]=\s*['\"]"),
           "Qbox job grade never compared to a string")
    if _hits(text, r"QBX\.PlayerData"):
        _check(results, "@qbx_core/modules/playerdata.lua" in text,
               "QBX.PlayerData read implies the playerdata module import")


def verify_esx(files, text, results):
    _check(results, "exports['es_extended']:getSharedObject()" in text,
           "ESX Legacy getSharedObject export used")
    _check(results, bool(_hits(text, r"TriggerEvent\s*\(\s*['\"]esx:getSharedObject['\"]")),
           "ESX 1.x esx:getSharedObject event fallback present")
    _check(results, bool(_hits(text, r"ESX\.GetPlayerFromId\s*\(")),
           "ESX.GetPlayerFromId used")
    _check(results, bool(_hits(text, r"removeAccountMoney\s*\(")),
           "xPlayer.removeAccountMoney used for the charge")
    # Legacy back-compat wrappers must not be emitted.
    legacy = _hits(text, r"\b(?:xPlayer|player)\.(?:addMoney|removeMoney|getMoney)\s*\(")
    _check(results, not legacy, "no legacy addMoney/removeMoney/getMoney", str(legacy))
    # ESX returns no boolean — the balance must be read and gated on first.
    reads_balance = bool(_hits(text, r"getAccount\s*\(\s*['\"]\w+['\"]\s*\)"))
    _check(results, reads_balance, "balance read via getAccount(...) before removing")
    if reads_balance:
        remove_at = text.find("removeAccountMoney")
        account_at = text.find("getAccount")
        _check(results, 0 <= account_at < remove_at,
               "getAccount read precedes removeAccountMoney")
    for foreign in (r"exports\.qbx_core", r"exports\['qb-core'\]", r"QBCore\."):
        _check(results, not _hits(text, foreign), f"no foreign API {foreign}")


def verify_standalone(files, text, results):
    for banned in (r"exports\['qb-core'\]", r"exports\.qbx_core", r"es_extended",
                   r"\bESX\b", r"MySQL\.", r"oxmysql"):
        _check(results, not _hits(text, banned), f"Standalone: no {banned}")
    _check(results, bool(_hits(text, r"GetPlayerIdentifiers\s*\(")),
           "identity resolved by looping GetPlayerIdentifiers")
    _check(results, "license:" in text, "license: identifier preferred")
    if "SaveResourceFile" in text or "LoadResourceFile" in text:
        _check(results, bool(_hits(text, r"json\.(?:encode|decode)")),
               "JSON persistence via LoadResourceFile/SaveResourceFile")


VERIFIERS = {
    "QBCore": verify_qbcore,
    "Qbox": verify_qbox,
    "ESX": verify_esx,
    "Standalone": verify_standalone,
}


def verify_one(framework) -> "list[str]":
    print("=" * 70)
    print(f"FRAMEWORK: {framework}")
    print("=" * 70)

    result = asyncio.run(generate_script(PROMPT, framework))
    files = result["files"]
    text = _all_text(files)
    print(f"Generated {len(files)} files: {[f['name'] for f in files]}")
    print(f"truncated={result['truncated']}")
    print("-" * 70)

    results: "list[str]" = []
    VERIFIERS[framework](files, text, results)

    # Cross-framework rule: every reward gated on the charge succeeding.
    for f in _lua_files(files):
        offenders = find_unchecked_remove_then_add(f["content"])
        _check(results, not offenders,
               f"{f['name']}: reward gated on the removal",
               f"unchecked remove→add at lines {offenders}" if offenders else "")

    # And the normal validator must stay clean.
    issues = validate_script_files(files, framework=framework)
    _check(results, not issues, "validate_script_files clean",
           "; ".join(issues) if issues else "")

    print("-" * 70)
    if results:
        print(f"{framework}: FAILED — {len(results)} problem(s)")
    else:
        print(f"{framework}: PASS")
    print()
    return [f"{framework}: {r}" for r in results]


def main() -> int:
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set — this harness calls the live "
              "Anthropic API. Export the key (or put it in backend/.env) and "
              "re-run.")
        return 2

    wanted = sys.argv[1:] or FRAMEWORKS
    unknown = [w for w in wanted if w not in VERIFIERS]
    if unknown:
        print(f"Unknown framework(s): {unknown}. Choose from {FRAMEWORKS}.")
        return 2

    failures: "list[str]" = []
    for framework in wanted:
        failures.extend(verify_one(framework))

    print("=" * 70)
    if failures:
        print(f"FAILED — {len(failures)} problem(s) across {len(wanted)} framework(s):")
        for f in failures:
            print(f"  - {f}")
        return 1
    print(f"PASS — all {len(wanted)} framework(s) used their own API with the "
          "correct guard pattern.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

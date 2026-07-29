"""Manual verification harness — calls the live Anthropic API.

Spends a small amount of API credits. Run only when you want to confirm the
system-prompt guards land in real ScriptForge output.

    python3 backend/tests/manual_verify_death_screen.py
"""
import asyncio
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from ai_generator import generate_script  # noqa: E402

PROMPT = (
    "A death screen UI for QBCore. When the player dies, show a fullscreen "
    "overlay with the weapon used, the killer's name (if any), and a 10s "
    "respawn timer. Should handle environmental deaths (falling, drowning, "
    "vehicle accidents) and direct PvP kills."
)

FRAMEWORK = "QBCore"


def grep_count(files, pattern, flags=0):
    rx = re.compile(pattern, flags)
    n = 0
    for f in files:
        n += len(rx.findall(f["content"]))
    return n


def all_text(files):
    return "\n".join(f["content"] for f in files)


def main() -> int:
    result = asyncio.run(generate_script(PROMPT, FRAMEWORK))
    files = result["files"]

    print(f"Generated {len(files)} files: {[f['name'] for f in files]}")
    print(f"truncated={result['truncated']}")
    print("-" * 60)

    text = all_text(files)
    failures: list[str] = []

    # BUG 1: forbidden natives
    for native in ("GetWeaponName", "GetVehicleName", "GetPedName"):
        n = grep_count(files, rf"\b{native}\s*\(")
        status = "OK" if n == 0 else "FAIL"
        print(f"[{status}] BUG 1 {native}: {n} occurrence(s)")
        if n:
            failures.append(f"forbidden native {native} appears {n}x")

    # BUG 1b: WEAPON_NAMES table present?
    has_table = bool(re.search(r"\bWEAPON_NAMES\s*=\s*{", text))
    print(f"[{'OK' if has_table else 'FAIL'}] BUG 1 WEAPON_NAMES table: {has_table}")
    if not has_table:
        failures.append("WEAPON_NAMES mapping table missing")

    # BUG 1c: environmental weapon hashes covered?
    required_env = [
        "WEAPON_FALL", "WEAPON_DROWNING", "WEAPON_RAMMED_BY_CAR",
        "WEAPON_RUN_OVER_BY_CAR", "WEAPON_EXPLOSION", "WEAPON_FIRE",
    ]
    missing_env = [w for w in required_env if w not in text]
    print(f"[{'OK' if not missing_env else 'FAIL'}] BUG 1 environmental coverage: "
          f"missing={missing_env}")
    if missing_env:
        failures.append(f"WEAPON_NAMES missing env entries: {missing_env}")

    # BUG 2: no duplicate RegisterNetEvent for the same name in the same file
    for f in files:
        regs = re.findall(r"RegisterNetEvent\s*\(\s*['\"]([^'\"]+)['\"]", f["content"])
        seen = {}
        for name in regs:
            seen[name] = seen.get(name, 0) + 1
        dupes = {n: c for n, c in seen.items() if c > 1}
        status = "OK" if not dupes else "FAIL"
        print(f"[{status}] BUG 2 duplicate NetEvents in {f['name']}: {dupes or 'none'}")
        if dupes:
            failures.append(f"{f['name']} re-registers: {dupes}")

    # BUG 3: type guard on deathData
    has_guard = bool(
        re.search(r"type\s*\(\s*deathData\s*\)\s*==\s*['\"]table['\"]", text)
        or re.search(r"extractWeaponHash\s*\(", text)
    )
    print(f"[{'OK' if has_guard else 'FAIL'}] BUG 3 deathData type guard: {has_guard}")
    if not has_guard:
        failures.append("no type guard on deathData")

    # BUG 3b: no naked deathData.weaponHash without a guard near it
    naked = re.findall(r"deathData\.weaponHash", text)
    # Allow it inside the extractWeaponHash helper itself; rough heuristic:
    # if it appears more often than the helper definition expects (1-2x), warn.
    print(f"[{'INFO' if naked else 'OK'}] BUG 3 deathData.weaponHash reads: {len(naked)} "
          "(should all be inside extractWeaponHash)")

    # BUG 4: QBCore — listens to hospital:client:SetDeathStatus
    has_qb = "hospital:client:SetDeathStatus" in text
    print(f"[{'OK' if has_qb else 'FAIL'}] BUG 4 hospital:client:SetDeathStatus listener: {has_qb}")
    if not has_qb:
        failures.append("missing hospital:client:SetDeathStatus listener")

    # BUG 5: no markdown markers in any file content
    for f in files:
        markers = []
        if "```" in f["content"]:
            markers.append("```")
        if re.search(r"^.*===\s*[^\n=]+\.[a-z]{2,5}\s*===.*$",
                     f["content"], re.MULTILINE):
            markers.append("=== header ===")
        status = "OK" if not markers else "FAIL"
        print(f"[{status}] BUG 5 markdown markers in {f['name']}: {markers or 'none'}")
        if markers:
            failures.append(f"{f['name']} contains {markers}")

    print("-" * 60)
    if failures:
        print(f"FAILED — {len(failures)} bug(s) still present:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("PASS — all 5 bug classes absent from generated output.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

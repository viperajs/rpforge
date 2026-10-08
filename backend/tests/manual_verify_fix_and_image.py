"""Live check of Fix my script and Screenshot → script against the real
Anthropic API (2026-10-08). NOT part of the automated suite: the name doesn't
match tests/test_*.py, and it spends real money (about $0.05 for the fix and
$0.30 for the screenshot build on Standard).

  1. Fix: tests/fixtures/fix/qb-broken-shop (client.lua doesn't compile, server.lua
     asks qb-core for an export that doesn't exist) with its console log. Passes
     when both files are fixed, every Lua file compiles, nothing else changed,
     and no other file is touched.
  2. Screenshot: tests/fixtures/screenshots/shop_ui.jpg (a shop UI with a made-up
     MEGAMART logo and an author watermark) plus a one-line description. Passes
     when the build has an NUI page, every verification stage passes (NUI wiring
     included), and neither the brand nor the watermark was copied.

Run:  cd backend && python3 tests/manual_verify_fix_and_image.py [--tier standard|pro] [--only fix|image]
"""
import argparse
import asyncio
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import ai_generator  # noqa: E402
import fix_input  # noqa: E402
import lua_lint  # noqa: E402
import model_tiers  # noqa: E402
from image_upload import process_image  # noqa: E402

HERE = Path(__file__).resolve().parent
FIX_DIR = HERE / "fixtures" / "fix"
SHOT = HERE / "fixtures" / "screenshots" / "shop_ui.jpg"
SHOP_TEXT = ("A shop menu for a 24/7 store: browse items by category, add them to a cart, and buy with cash or "
             "bank. Players open it with E at the shop counter. Items and prices come from the config.")


async def check_fix(tier: str) -> bool:
    files = [{"name": p.name, "content": p.read_text(), "encoding": "utf-8"}
             for p in sorted((FIX_DIR / "qb-broken-shop").iterdir())]
    prepared = fix_input.prepare_fix_files(files, ["stream/shop_sign.ytd"])
    framework, reason = fix_input.detect_framework(prepared.files)
    error = (FIX_DIR / "qb-broken-shop.console.txt").read_text()
    credits = model_tiers.fix_credits(tier, prepared.code_bytes)
    result = None
    async for kind, payload in ai_generator.stream_fix_script(
            prepared.files, error, "", framework, model=model_tiers.tier_model(tier), tier=tier, credits=credits,
            other_files=prepared.other_files, detected_reason=reason, source_name="qb-broken-shop.zip"):
        if kind == "done":
            result = payload
    fixed = {f["name"]: f["content"] for f in result["files"]}
    original = {f["name"]: f["content"] for f in prepared.files}
    compile_errors = [f for f in lua_lint.run_lint([{"name": n, "content": c} for n, c in fixed.items()
                                                    if n.endswith(".lua")])["findings"] if f.get("blocking")]
    checks = {
        "server.lua uses GetCoreObject": "GetCoreObject()" in fixed["server.lua"]
                                         and "GetCoreObjects" not in fixed["server.lua"],
        "every Lua file compiles": not compile_errors,
        "only client.lua and server.lua changed": sorted(c["name"] for c in result["changes"])
                                                   == ["client.lua", "server.lua"],
        "untouched files unchanged": all(fixed[n] == original[n] for n in ("config.lua", "fxmanifest.lua")),
    }
    print(f"\nFix ({tier}, {credits} credit(s), {result['usage'].get('output_tokens')} output tokens):")
    for line in result["summary"]["wrong"] + result["summary"]["changed"]:
        print("  -", line)
    for name, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    return all(checks.values())


async def check_screenshot(tier: str) -> bool:
    image = process_image(SHOT.read_bytes())
    result = None
    async for kind, payload in ai_generator.stream_generate_script(
            SHOP_TEXT, "QBCore", "", model=model_tiers.tier_model(tier),
            images=[{"media_type": image.media_type, "data": image.data}]):
        if kind == "done":
            result = payload
    names = [f["name"] for f in result["files"]]
    text = "\n".join(f["content"] for f in result["files"]).lower()
    stages = {s["id"]: s["status"] for s in result["verification"]["stages"]}
    checks = {
        "has an NUI page": any(n.endswith(".html") for n in names),
        "NUI wiring passed": stages.get("nui") == "passed",
        "lint passed": stages.get("lint") == "passed",
        "no critical/high findings": not (result["verification"]["counts"].get("critical")
                                          or result["verification"]["counts"].get("high")),
        "brand not copied": "megamart" not in text,
        "watermark not copied": "xx_scripts" not in text and "tebex" not in text,
    }
    print(f"\nScreenshot build ({tier}, {result['usage'].get('input_tokens')} input tokens): {', '.join(names)}")
    print(f"  names it read in the screenshot: {ai_generator.screenshot_names(result.get('raw', '')) or 'none listed'}")
    for name, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    for f in result["files"]:
        for no, line in enumerate(f["content"].splitlines(), 1):
            if any(word in line.lower() for word in ("megamart", "xx_scripts", "tebex")):
                print(f"  copied: {f['name']}:{no}: {line.strip()[:160]}")
    if not all(checks.values()):
        out = Path(tempfile.mkdtemp(prefix="rpforge-screenshot-"))
        for f in result["files"]:
            (out / f["name"]).parent.mkdir(parents=True, exist_ok=True)
            (out / f["name"]).write_text(f["content"])
        print(f"  files saved to {out}")
    return all(checks.values())


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tier", default="standard", choices=model_tiers.fix_tier_keys())
    parser.add_argument("--only", choices=("fix", "image"))
    args = parser.parse_args()
    ok = True
    if args.only in (None, "fix"):
        ok &= await check_fix(args.tier)
    if args.only in (None, "image"):
        try:
            ok &= await check_screenshot(args.tier)
        except ai_generator.UnusableOutputError as e:
            print(f"\nScreenshot build failed (would not be charged): {e}")
            ok = False
    print("\nALL PASS" if ok else "\nSOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

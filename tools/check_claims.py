#!/usr/bin/env python3
"""Сверява твърденията в копито на сайта с истината в кода.

ЗАЩО СЪЩЕСТВУВА: два пъти копито се разминаваше с кода, без някой да забележи.
Началната страница обещаваше „Get 3 generations instantly", след като
кредитите при регистрация (тогава TRIAL_CREDITS) бяха сменени на 0 — Pricing
страницата беше обновена, началната не.
Сайтът си противоречеше на две кликвания разстояние, на мястото, където човек
натиска „регистрирай се".

Чисто четене на файлове: без мрежа, без стартиране на приложението.
Пусни го след всяка промяна в цени, тирове или кредити при регистрация
(SIGNUP_FREE_CREDITS — даряват се при потвърждаване на имейла).

    python3 tools/check_claims.py        # 0 = чисто, 1 = има разминаване
"""
from __future__ import annotations
import pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FE = ROOT / "frontend-react" / "src"
problems: list[str] = []


def read(p: pathlib.Path) -> str:
    return p.read_text(encoding="utf-8") if p.exists() else ""


def truth() -> dict:
    """Стойностите, които решават — от backend-а."""
    main = read(ROOT / "backend" / "main.py")
    tiers_src = read(ROOT / "backend" / "model_tiers.py")
    pricing_src = read(ROOT / "backend" / "pricing.py")

    ns: dict = {}
    exec(compile(re.search(r"TIERS = \{.*?\n\}", tiers_src, re.S).group(), "<t>", "exec"), ns)
    exec(compile(re.search(r"CREDIT_PACKS: dict = \{.*?\n\}", pricing_src, re.S).group(), "<p>", "exec"), ns)
    exec(compile(re.search(r"SUBSCRIPTION_PLAN: dict = \{.*?\n\}", pricing_src, re.S).group(), "<s>", "exec"), ns)

    m = re.search(r"^SIGNUP_FREE_CREDITS\s*=\s*(\d+)", main, re.M)
    return {
        "tiers": ns["TIERS"],
        "packs": ns["CREDIT_PACKS"],
        "plan_prices": _plan_prices(ns["SUBSCRIPTION_PLAN"]),
        "free": int(m.group(1)) if m else None,
    }


def _plan_prices(plan: dict) -> set:
    """Всяка месечна цена на абонамента (pricing.subscription_price_cents)."""
    out = set()
    for c in range(plan["min_credits"], plan["max_credits"] + 1, plan["step"]):
        rate = [cents for start, cents in plan["rates"] if c >= start][-1]
        out.add(c * rate / 100)
    return out


def check_free_claims(t: dict) -> None:
    """Обещанието за безплатен старт трябва да казва точно SIGNUP_FREE_CREDITS
    — и да липсва изцяло, когато е 0."""
    if t["free"] is None:
        problems.append("main.py: не намирам SIGNUP_FREE_CREDITS — проверката за безплатен старт е сляпа")
        return
    banned = re.compile(
        r"free to start|sign up free|start free|free trial(?!\?)|"
        r"get \d+ generations? (instantly|free)|\d+ free (generations?|credits?)",
        re.I)
    # „1 free generation“ / „1 безплатна генерация“ / „1 безплатен кредит“
    counted = re.compile(r"(\d+)\s+(?:free (?:generations?|credits?)|безплат\w*\s+(?:генераци|кредит))", re.I)
    for f in sorted(FE.rglob("*.tsx")) + sorted(FE.rglob("*.ts")):
        for i, line in enumerate(read(f).splitlines(), 1):
            if line.lstrip().startswith(("//", "*")):
                continue
            where = f"{f.relative_to(ROOT)}:{i}"
            if t["free"] == 0 and banned.search(line):
                problems.append(
                    f"{where}: обещава безплатен старт, а SIGNUP_FREE_CREDITS = 0\n      → {line.strip()[:100]}")
            for m in counted.finditer(line):
                if int(m.group(1)) != t["free"]:
                    problems.append(
                        f"{where}: обещава {m.group(1)} безплатни, а SIGNUP_FREE_CREDITS = {t['free']}")


def check_pack_prices(t: dict) -> None:
    """Цените идват от /credits/packs; всяка твърдо изписана цена в копито
    трябва да е реална launch или regular цена от pricing.CREDIT_PACKS."""
    prices = {c / 100 for p in t["packs"].values() for c in (p["regular_cents"], p["launch_cents"])} | t["plan_prices"]
    per_credit = {cr: {p["regular_cents"] / 100 / cr, p["launch_cents"] / 100 / cr}
                  for p in t["packs"].values() for cr in [p["credits"]]}
    for f in (FE / "pages" / "Home.tsx", FE / "pages" / "Pricing.tsx"):
        for i, line in enumerate(read(f).splitlines(), 1):
            for m in re.finditer(r"€(\d+\.\d\d)(?!\s+each)", line):
                if float(m.group(1)) not in prices:
                    problems.append(f"{f.relative_to(ROOT)}:{i}: €{m.group(1)} не е цена от pricing.CREDIT_PACKS / SUBSCRIPTION_PLAN")
            for m in re.finditer(r"(\d+)\s+credits?\s*—\s*€([\d.]+)\s+each", line, re.I):
                cr, each = int(m.group(1)), float(m.group(2))
                if cr in per_credit and all(abs(v - each) > 0.005 for v in per_credit[cr]):
                    problems.append(f"{f.relative_to(ROOT)}:{i}: {cr} кредита по €{each} — не отговаря на pricing.CREDIT_PACKS")


def check_tier_costs(t: dict) -> None:
    """Цената в кредити на всеки тир, както е изписана в копито."""
    copy = read(FE / "pages" / "Home.tsx") + read(FE / "lib" / "i18n.tsx")
    for key, tier in t["tiers"].items():
        label, cr = tier["label"], tier["credits"]
        for m in re.finditer(rf"{re.escape(label)}[^.\n]{{0,4}}?(\d+)\s*(?:credit|кредит)", copy, re.I):
            if int(m.group(1)) != cr:
                problems.append(f"копито: {label} = {m.group(1)} кредита, реално {cr}")


def check_subscription_claims() -> None:
    """От 2026-10-18 има месечен абонамент и само 10/50 пакети: „без
    абонамент“ и „кредитите не изтичат“ без уточнение вече са неверни
    (абонаментните кредити изтичат), а Studio / 150 кредита не се продава."""
    stale = re.compile(
        r"no subscription(?!\s+(?:needed|required|credits))|not a subscription|without a subscription|"
        r"(?<!pack )(?<!Pack )credits (?:never|don't|do not) expire|"
        r"без абонамент|няма абонамент|(?<!от пакети )кредитите не изтичат|"
        r"\bstudio\b|\b150 credits\b|150 кредита", re.I)
    files = (sorted(FE.rglob("*.tsx")) + sorted(FE.rglob("*.ts"))
             + [ROOT / "frontend-react" / "index.html", ROOT / "README.md"])
    for f in files:
        for i, line in enumerate(read(f).splitlines(), 1):
            if line.lstrip().startswith(("//", "*", "/*")):
                continue
            m = stale.search(line)
            if m:
                problems.append(f"{f.relative_to(ROOT)}:{i}: остаряло твърдение „{m.group(0)}“ (абонамент / пакети)")


def check_handling_price() -> None:
    """Handling Tuner: цената в кредити на страницата (lib/handling.ts) трябва да е
    model_tiers.HANDLING_CREDITS — изреченията я четат от константата."""
    backend = re.search(r"^HANDLING_CREDITS\s*=\s*(\d+)", read(ROOT / "backend" / "model_tiers.py"), re.M)
    page = re.search(r"^export const HANDLING_CREDITS\s*=\s*(\d+);", read(FE / "lib" / "handling.ts"), re.M)
    if not backend or not page:
        problems.append("Handling Tuner: не намирам HANDLING_CREDITS в model_tiers.py или lib/handling.ts")
    elif backend.group(1) != page.group(1):
        problems.append(f"lib/handling.ts: тюнингът струва {page.group(1)} кредита на страницата, "
                        f"а model_tiers.HANDLING_CREDITS = {backend.group(1)}")


def check_stale_positioning() -> None:
    """GTA 6 копито — продуктът е FiveM инструмент."""
    for f in sorted(FE.rglob("*.tsx")) + [ROOT / "frontend-react" / "index.html", FE / "lib" / "seo.ts"]:
        for i, line in enumerate(read(f).splitlines(), 1):
            if re.search(r"GTA\s?6", line, re.I):
                problems.append(f'{f.relative_to(ROOT)}:{i}: копие за GTA 6 — продуктът е FiveM')


def main() -> int:
    t = truth()
    print(f"Истината от кода: SIGNUP_FREE_CREDITS={t['free']}  "
          f"тирове={ {k: v['credits'] for k, v in t['tiers'].items()} }  "
          f"пакети={ {p['credits']: (p['launch_cents']/100, p['regular_cents']/100) for p in t['packs'].values()} }\n")
    check_free_claims(t)
    check_pack_prices(t)
    check_tier_costs(t)
    check_subscription_claims()
    check_handling_price()
    check_stale_positioning()
    if problems:
        print(f"🔴 {len(problems)} разминавания:\n")
        for p in problems:
            print(f"  • {p}")
        return 1
    print("🟢 Копито отговаря на кода.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Сверява твърденията в копито на сайта с истината в кода.

ЗАЩО СЪЩЕСТВУВА: два пъти копито се разминаваше с кода, без някой да забележи.
Началната страница обещаваше „Get 3 generations instantly", след като
TRIAL_CREDITS беше сменено на 0 — Pricing страницата беше обновена, началната не.
Сайтът си противоречеше на две кликвания разстояние, на мястото, където човек
натиска „регистрирай се".

Чисто четене на файлове: без мрежа, без стартиране на приложението.
Пусни го след всяка промяна в цени, тирове или кредити при регистрация.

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
    stripe_src = read(ROOT / "backend" / "stripe_handler.py")

    ns: dict = {}
    exec(compile(re.search(r"TIERS = \{.*?\n\}", tiers_src, re.S).group(), "<t>", "exec"), ns)
    exec(compile(re.search(r"CREDIT_PACKS: dict = \{.*?\n\}", stripe_src, re.S).group(), "<p>", "exec"), ns)

    m = re.search(r"^TRIAL_CREDITS\s*=\s*(\d+)", main, re.M)
    return {
        "tiers": ns["TIERS"],
        "packs": ns["CREDIT_PACKS"],
        "trial": int(m.group(1)) if m else None,
    }


def check_free_claims(t: dict) -> None:
    """Никакво обещание за безплатен старт, докато TRIAL_CREDITS е 0."""
    if t["trial"] is None:
        problems.append("main.py: не намирам TRIAL_CREDITS — проверката за безплатен старт е сляпа")
        return
    if t["trial"] > 0:
        return  # има безплатни кредити; обещанията са позволени
    # „Start Building Free" мина под радара на първата версия: тя търсеше
    # „start free", а между двете думи стоеше трета. Затова CTA-тата се ловят
    # като глагол за започване + „free" наблизо, а не като точен низ.
    # Нарочно НЕ лови „Failed generations are free" и „Deploying is free" —
    # те са верни и нямат глагол за започване пред себе си.
    banned = re.compile(
        r"free to start|sign up free|free trial(?!\?)|"
        r"\b(start|try|get started|begin|build|building)\b[^.<>|]{0,24}\bfree\b|"
        r"\bfree\b[^.<>|]{0,24}\b(start|forever)\b|"
        r"get \d+ generations? (instantly|free)|\d+ free (generations?|credits?)",
        re.I)
    for f in sorted(FE.rglob("*.tsx")) + sorted(FE.rglob("*.ts")):
        for i, line in enumerate(read(f).splitlines(), 1):
            if line.lstrip().startswith(("//", "*")):
                continue
            if banned.search(line):
                problems.append(
                    f"{f.relative_to(ROOT)}:{i}: обещава безплатен старт, "
                    f"а TRIAL_CREDITS = {t['trial']}\n      → {line.strip()[:100]}")


def check_deploy_readiness_claims() -> None:
    """Копито не бива да противоречи на собствените ни Условия.

    `Legal.tsx` казва на потребителя да тества изхода в безопасна среда, преди
    да го качи на жив сървър. Ако маркетинговото копи едновременно обещава
    „ready to deploy" / „production-ready", двете твърдения се бият — а при спор
    за връщане на пари важи това, което пише в Условията.

    Затова правилото има ко̀дова котва: пали се само докато този ред стои в
    Условията. Махне ли се оттам, правилото млъква само.
    """
    terms = read(FE / "pages" / "Legal.tsx")
    anchor = "test outputs in a safe environment before deploying them to a live server"
    if anchor not in terms:
        return  # Условията вече не казват това — няма противоречие за ловене.

    banned = re.compile(r"ready[- ]to[- ](deploy|install|go live)|production[- ]ready", re.I)
    for f in sorted(FE.rglob("*.tsx")) + sorted(FE.rglob("*.ts")):
        if f.name == "Legal.tsx":
            continue
        for i, line in enumerate(read(f).splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith(("//", "*")):
                continue
            if re.search(r"not ready[- ]to", line, re.I):
                continue  # отрицание — предупреждение, не обещание
            if banned.search(line):
                problems.append(
                    f"{f.relative_to(ROOT)}:{i}: обещава готовност за качване, "
                    f"а Условията искат тест в безопасна среда първо"
                    f"\n      → {stripped[:100]}")


def check_pack_prices(t: dict) -> None:
    """Всяка цена/брой кредити в копито трябва да отговаря на CREDIT_PACKS."""
    real = {p["credits"]: p["amount_cents"] / 100 for p in t["packs"].values()}
    copy = read(FE / "pages" / "Home.tsx") + read(FE / "pages" / "Pricing.tsx")
    for cr, eur in real.items():
        # търсим „N credits" някъде в копито заедно с цената
        if re.search(rf"\b{cr}\s+credits?\b", copy, re.I) and f"€{eur:g}" not in copy:
            problems.append(f"копито споменава {cr} кредита, но €{eur:g} не се среща — виж CREDIT_PACKS")
    for m in re.finditer(r"(\d+)\s+credits?\s*—\s*€([\d.]+)\s+each", copy, re.I):
        cr, each = int(m.group(1)), float(m.group(2))
        if cr in real and abs(real[cr] / cr - each) > 0.005:
            problems.append(f"копито: {cr} кредита по €{each}, реално €{real[cr]/cr:.2f}")


def check_tier_costs(t: dict) -> None:
    """Цената в кредити на всеки тир, както е изписана в копито."""
    copy = read(FE / "pages" / "Home.tsx") + read(FE / "lib" / "i18n.tsx")
    for key, tier in t["tiers"].items():
        label, cr = tier["label"], tier["credits"]
        for m in re.finditer(rf"{re.escape(label)}[^.\n]{{0,4}}?(\d+)\s*(?:credit|кредит)", copy, re.I):
            if int(m.group(1)) != cr:
                problems.append(f"копито: {label} = {m.group(1)} кредита, реално {cr}")


def check_stale_positioning() -> None:
    """GTA 6 копито — продуктът е FiveM инструмент."""
    for f in sorted(FE.rglob("*.tsx")) + [ROOT / "frontend-react" / "index.html", FE / "lib" / "seo.ts"]:
        for i, line in enumerate(read(f).splitlines(), 1):
            if re.search(r"GTA\s?6", line, re.I):
                problems.append(f'{f.relative_to(ROOT)}:{i}: копие за GTA 6 — продуктът е FiveM')


def main() -> int:
    t = truth()
    print(f"Истината от кода: TRIAL_CREDITS={t['trial']}  "
          f"тирове={ {k: v['credits'] for k, v in t['tiers'].items()} }  "
          f"пакети={ {p['credits']: p['amount_cents']/100 for p in t['packs'].values()} }\n")
    check_free_claims(t)
    check_deploy_readiness_claims()
    check_pack_prices(t)
    check_tier_costs(t)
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

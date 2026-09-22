#!/usr/bin/env python3
"""Сверява твърденията в копито на сайта с истината в кода.

ЗАЩО СЪЩЕСТВУВА: два пъти копито се разминаваше с кода, без някой да забележи.
Началната страница обещаваше „Get 3 generations instantly", след като
TRIAL_CREDITS беше сменено на 0 — Pricing страницата беше обновена, началната не.
Сайтът си противоречеше на две кликвания разстояние, на мястото, където човек
натиска „регистрирай се".

Чисто четене на файлове: без мрежа, без стартиране на приложението.
Пусни го след всяка промяна в цени, тирове или кредити при регистрация.

    python3 tools/check_claims.py    # 0 = чисто, 1 = разминаване, 2 = не чета кода
"""
from __future__ import annotations
import pathlib, re, sys
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
FE = ROOT / "frontend-react" / "src"
problems: list[str] = []


class TruthUnreadable(RuntimeError):
    """Константа, от която този инструмент зависи, вече не е там, където я търси."""


def read(p: pathlib.Path) -> str:
    return p.read_text(encoding="utf-8") if p.exists() else ""


def grab(src: str, pattern: str, ns: dict, where: str, what: str) -> None:
    """Изпълнява литерален блок от файл на backend-а.

    Вдига TruthUnreadable вместо да остави `.group()` да гръмне върху None:
    когато константа бъде преместена или преименувана, инструментът трябва да го
    КАЖЕ, а не да се срине с traceback, който main() преглъщаше в изход 0.
    """
    m = re.search(pattern, src, re.S)
    if not m:
        raise TruthUnreadable(
            f"{what} не е намерен в backend/{where} — преместен или преименуван. "
            f"Този инструмент чете backend-а като източник на истината, така че "
            f"не може да провери нищо, докато това не се оправи."
        )
    exec(compile(m.group(), f"<{what}>", "exec"), ns)


def truth() -> dict:
    """Стойностите, които решават — от backend-а."""
    main = read(ROOT / "backend" / "main.py")
    tiers_src = read(ROOT / "backend" / "model_tiers.py")
    # CREDIT_PACKS излезе от stripe_handler.py и влезе в pricing.py на 20.09
    # (PR #17, launch цени). stripe_handler вече само го ре-експортира, затова
    # старият regex не хващаше нищо — виж grab().
    pricing_src = read(ROOT / "backend" / "pricing.py")

    ns: dict = {}
    grab(tiers_src, r"TIERS = \{.*?\n\}", ns, "model_tiers.py", "TIERS")
    grab(pricing_src, r"CREDIT_PACKS: dict = \{.*?\n\}", ns, "pricing.py", "CREDIT_PACKS")

    promo = re.search(r'_DEFAULT_PROMO_END\s*=\s*"([^"]+)"', pricing_src)
    m = re.search(r"^TRIAL_CREDITS\s*=\s*(\d+)", main, re.M)
    return {
        "tiers": ns["TIERS"],
        "packs": ns["CREDIT_PACKS"],
        "trial": int(m.group(1)) if m else None,
        "promo_ends": promo.group(1) if promo else None,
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


def check_article_prices(t: dict) -> None:
    """Цените в публикуваните статии (`lib/blog.ts`) също са копи.

    Добавено 22.09: `content/comparison-article.md` във vault-а беше поправено,
    а `blog.ts` — текстът, който реално се качва — остана с €5/€18/€48. Нито
    check_claims (гледаше само Home + Pricing), нито scan_claims (гледа само
    vault-а) покриваха статиите. Точно затова поправка на едно място оцелява
    на друго.
    """
    ok = set()
    for pk in t["packs"].values():
        for cents in (pk["regular_cents"], pk["launch_cents"]):
            ok.add(f"{cents / 100:.2f}")
            ok.add(f"{cents / 100:g}")
    src = read(FE / "lib" / "blog.ts")
    for i, line in enumerate(src.splitlines(), 1):
        if re.search(r"(each|a credit|per credit|/month|per month)", line, re.I):
            continue
        for m in re.finditer(r"€\s?(\d+(?:[.,]\d{1,2})?)", line):
            v = m.group(1).replace(",", ".")
            if float(v) >= 1 and v not in ok and f"{float(v):.2f}" not in ok:
                problems.append(
                    f"lib/blog.ts:{i}: €{v} не е цена на пакет — виж backend/pricing.py"
                    f"\n      → {line.strip()[:90]}")


def check_pack_prices(t: dict) -> None:
    """Всяка цена/брой кредити в копито трябва да отговаря на CREDIT_PACKS."""
    # Два ценови набора от PR #17: launch цената важи до promo_ends, регулярната
    # след това. Копито може законно да цитира която и да е от двете, затова
    # цената е вярна, ако съвпада с една от тях.
    real = {p["credits"]: sorted({p["regular_cents"] / 100, p["launch_cents"] / 100})
            for p in t["packs"].values()}
    copy = read(FE / "pages" / "Home.tsx") + read(FE / "pages" / "Pricing.tsx")
    for cr, eur in real.items():
        # търсим „N credits" някъде в копито заедно с цената
        if re.search(rf"\b{cr}\s+credits?\b", copy, re.I) and not any(
                f"€{e:g}" in copy or f"{e:.2f}" in copy for e in eur):
            problems.append(
                f"копито споменава {cr} кредита, но нито една от цените "
                f"({', '.join('€%g' % e for e in eur)}) не се среща — виж backend/pricing.py")
    for m in re.finditer(r"(\d+)\s+credits?\s*—\s*€([\d.]+)\s+each", copy, re.I):
        cr, each = int(m.group(1)), float(m.group(2))
        if cr in real and not any(abs(e / cr - each) <= 0.005 for e in real[cr]):
            problems.append(
                f"копито: {cr} кредита по €{each}, реално "
                f"{' или '.join('€%.3f' % (e / cr) for e in real[cr])}")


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


def check_promo_deadline(t: dict) -> None:
    """Launch цените важат само до LAUNCH_PROMO_ENDS_AT.

    След този момент всяко копие, което още показва launch цена, става невярно —
    без никой да е пипнал код, просто с минаването на времето.
    """
    if not t["promo_ends"]:
        return
    ends = datetime.fromisoformat(t["promo_ends"].replace("Z", "+00:00"))
    left = ends - datetime.now(timezone.utc)
    if left.total_seconds() <= 0:
        problems.append(
            f"launch промоцията изтече на {ends:%Y-%m-%d %H:%M UTC} — всяка launch "
            f"цена в копито и в content/ вече е невярна")
    elif left.days <= 7:
        print(f"⏳ launch промоцията изтича след {left.days} дни "
              f"({ends:%Y-%m-%d %H:%M UTC}) — прегледай копито преди това.\n")


def main() -> int:
    try:
        t = truth()
    except TruthUnreadable as e:
        print(f"🔴 Не мога да прочета истината от backend-а:\n  • {e}")
        return 2
    print(f"Истината от кода: TRIAL_CREDITS={t['trial']}  "
          f"тирове={ {k: v['credits'] for k, v in t['tiers'].items()} }  "
          f"пакети={ {p['credits']: (p['regular_cents']/100, p['launch_cents']/100) for p in t['packs'].values()} }"
          f" (regular, launch)  промо до {t['promo_ends']}\n")
    check_free_claims(t)
    check_deploy_readiness_claims()
    check_pack_prices(t)
    check_article_prices(t)
    check_tier_costs(t)
    check_stale_positioning()
    check_promo_deadline(t)
    if problems:
        print(f"🔴 {len(problems)} разминавания:\n")
        for p in problems:
            print(f"  • {p}")
        return 1
    print("🟢 Копито отговаря на кода.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

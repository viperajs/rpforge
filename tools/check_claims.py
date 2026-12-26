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

Credits v2 (2027-01-01, зад флаг): проверките за „1 кредит“, 1/4/8 кредита на
тир и €-цените на пакетите пазят копито, което сайтът показва при ИЗКЛЮЧЕН
флаг. Копито под v2 няма изписани числа — check_credits_v2 пази точно това.

    python3 tools/check_claims.py        # 0 = чисто, 1 = има разминаване
"""
from __future__ import annotations
import pathlib, re, sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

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
    ns.update(datetime=datetime, SOFIA=ZoneInfo("Europe/Sofia"))
    exec(compile(re.search(r"PRICE_TABLES: tuple = \(.*?\n\)", pricing_src, re.S).group(), "<pt>", "exec"), ns)

    m = re.search(r"^SIGNUP_FREE_CREDITS\s*=\s*(\d+)", main, re.M)
    return {
        "tiers": ns["TIERS"],
        "packs": ns["CREDIT_PACKS"],
        "plan_prices": _plan_prices(ns["SUBSCRIPTION_PLAN"]),
        "tables": _price_tables(ns["PRICE_TABLES"], ns["CREDIT_PACKS"], ns["SUBSCRIPTION_PLAN"]),
        "free": int(m.group(1)) if m else None,
    }


def _price_tables(tables: tuple, packs: dict, plan: dict, now: datetime | None = None) -> list:
    """Ценовите таблици, които още имат значение за копито: действащата в
    момента (pricing.price_table) и всяка след нея. Първата таблица няма свои
    цени — тя е CREDIT_PACKS и SUBSCRIPTION_PLAN["rates"]. За всяка: id, цените
    на пакетите (regular и launch, в евро), цената на кредит по пакет и всяка
    месечна цена на абонамента."""
    now = now or datetime.now(timezone.utc)
    started = [t for t in tables if t["valid_from"] <= now]
    current = started[-1] if started else tables[0]
    out = []
    for t in tables[tables.index(current):]:
        prices = t.get("packs") or {k: {"regular_cents": p["regular_cents"], "launch_cents": p["launch_cents"]}
                                    for k, p in packs.items()}
        rates = t.get("subscription_rates") or plan["rates"]
        out.append({
            "id": t["id"],
            "prices": {c / 100 for p in prices.values() for c in p.values()} | _plan_prices({**plan, "rates": rates}),
            "per_credit": {packs[k]["credits"]: {c / 100 / packs[k]["credits"] for c in p.values()}
                           for k, p in prices.items()},
        })
    return out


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
    трябва да е реална launch или regular цена — във ВСЯКА ценова таблица,
    която още важи (pricing.PRICE_TABLES: действащата и следващите). Цените се
    сменят сами на дата: изписана в копито цена, която я има само в едната
    таблица, е грешна от едната страна на смяната."""
    for f in (FE / "pages" / "Home.tsx", FE / "pages" / "Pricing.tsx"):
        for i, line in enumerate(read(f).splitlines(), 1):
            for table in t["tables"]:
                where = f"ценова таблица {table['id']} (pricing.PRICE_TABLES)"
                for m in re.finditer(r"€(\d+\.\d\d)(?!\s+each)", line):
                    if float(m.group(1)) not in table["prices"]:
                        problems.append(f"{f.relative_to(ROOT)}:{i}: €{m.group(1)} не е цена от {where}")
                for m in re.finditer(r"(\d+)\s+credits?\s*—\s*€([\d.]+)\s+each", line, re.I):
                    cr, each = int(m.group(1)), float(m.group(2))
                    if cr in table["per_credit"] and all(abs(v - each) > 0.005 for v in table["per_credit"][cr]):
                        problems.append(f"{f.relative_to(ROOT)}:{i}: {cr} кредита по €{each} — не отговаря на {where}")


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


def _v2_items() -> dict:
    """Какво се продава под credits v2: pricing.CREDITS_V2_PACKS / CREDITS_V2_PLANS."""
    src = read(ROOT / "backend" / "pricing.py")
    ns: dict = {}
    for name in ("CREDITS_V2_PACKS", "CREDITS_V2_PLANS"):
        m = re.search(rf"^{name}: dict = \{{.*?\n\}}", src, re.S | re.M)
        if not m:
            problems.append(f"pricing.py: не намирам {name} — проверката за credits v2 е сляпа")
            return {}
        exec(compile(m.group(), "<v2>", "exec"), ns)
    return {**ns["CREDITS_V2_PACKS"], **ns["CREDITS_V2_PLANS"]}


def check_credits_v2() -> None:
    """Credits v2 (от 2027-01-01, зад CREDITS_V2_ENABLED): кредитът следва реалния
    разход, така че „1 кредит = 1 Standard build“ и всяка твърда цена в кредити
    вече не важат. Новите страници четат ВСЯКО число от сървъра
    (/credits/packs, /credits/prices, /models/tiers) — затова в тях не бива да
    има изписана цена или брой кредити. Старото копи остава в кода за сървър
    с изключен флаг и се пази от проверките по-горе.

    Пази и: цените завършват на .99; версията на Условията е една и съща в
    backend/legal.py и lib/legal.ts; черновите на съобщенията (docs/pricing/)
    цитират само цени от pricing.py и не обещават намаление („was/now“)."""
    items = _v2_items()
    for key, cfg in items.items():
        if cfg["price_cents"] % 100 != 99:
            problems.append(f"pricing.py: v2 цената на {key} (€{cfg['price_cents'] / 100:.2f}) не завършва на .99")
    v2_prices = {cfg["price_cents"] / 100 for cfg in items.values()}

    typed = re.compile(r"[€$]\s?\d|\b\d+\s+credits?\b", re.I)
    for f in (FE / "pages" / "PricingV2.tsx", FE / "lib" / "creditsV2.ts"):
        if not f.exists():
            problems.append(f"{f.relative_to(ROOT)}: липсва — credits v2 няма страница")
            continue
        for i, line in enumerate(read(f).splitlines(), 1):
            if line.lstrip().startswith(("//", "*", "/*")):
                continue
            m = typed.search(line)
            if m:
                problems.append(f"{f.relative_to(ROOT)}:{i}: изписана цена/кредити „{m.group(0)}“ — "
                                "под credits v2 числата идват само от сървъра")

    back = re.search(r'^TERMS_VERSION_V2 = "([^"]+)"', read(ROOT / "backend" / "legal.py"), re.M)
    front = re.search(r"^export const TERMS_VERSION_V2 = '([^']+)';", read(FE / "lib" / "legal.ts"), re.M)
    if not back or not front:
        problems.append("credits v2: не намирам TERMS_VERSION_V2 в backend/legal.py или lib/legal.ts")
    elif back.group(1) != front.group(1):
        problems.append(f"lib/legal.ts: Условията за credits v2 са версия {front.group(1)}, а backend/legal.py казва {back.group(1)}")

    promised = re.compile(r"\bwas\s+[€$]?\d|\bnow only\b|\bsave\s+\d|\d+\s?% off|-\d+\s?%|намалени[ея]|вместо\s+[€$]?\d", re.I)
    for name in ("credits-v2-announcement.md", "credits-v2-subscriber-notice.md"):
        f = ROOT / "docs" / "pricing" / name
        for i, line in enumerate(read(f).splitlines(), 1):
            for m in re.finditer(r"€\s?(\d+\.\d\d)", line):
                if float(m.group(1)) not in v2_prices:
                    problems.append(f"{f.relative_to(ROOT)}:{i}: €{m.group(1)} не е цена от pricing.CREDITS_V2_PACKS / CREDITS_V2_PLANS")
            m = promised.search(line)
            if m:
                problems.append(f"{f.relative_to(ROOT)}:{i}: „{m.group(0)}“ — обявява намаление (EU Omnibus: няма was/now)")


# GTA 6 копито: продуктът е FiveM инструмент. Единственото място, което може да
# назове другата игра, е превключвателят в чата — вижда го само акаунт, за който
# сървърът я е пуснал (docs/handoff/gta6-sixm.md, раздел 4).
OTHER_GAME = re.compile(r"(?i:GTA(?:\s|&nbsp;|[-_])*(?:6|VI\b)|Grand\s+Theft\s+Auto\s+(?:6|VI\b))|\bSixM\b")
GAME_SWITCH = ("components", "chat", "GameSwitch.tsx")
# Стойностите на сървъра (ключът на платформата и името ѝ) — само където се четат.
SERVER_VALUES = re.compile(r"'(?:gta6-sixm|SixM)'")
COPY_SUFFIXES = {".ts", ".tsx", ".js", ".css", ".html", ".txt", ".xml", ".json", ".md", ".svg", ".webmanifest"}


def check_stale_positioning() -> None:
    """GTA 6 копито навсякъде, където посетител може да го прочете."""
    pages = [f for folder in (FE, FE.parent / "public") for f in sorted(folder.rglob("*")) if f.suffix in COPY_SUFFIXES]
    for f in pages + [FE.parent / "index.html"]:
        if f == FE.joinpath(*GAME_SWITCH):
            continue
        for i, line in enumerate(read(f).splitlines(), 1):
            if f == FE / "lib" / "platform.ts":
                line = SERVER_VALUES.sub("''", line)
            if OTHER_GAME.search(line):
                problems.append(f'{f.relative_to(ROOT)}:{i}: копие за GTA 6 — продуктът е FiveM '
                                f'(само {GAME_SWITCH[-1]} може да я назове)')


def main() -> int:
    t = truth()
    print(f"Истината от кода: SIGNUP_FREE_CREDITS={t['free']}  "
          f"тирове={ {k: v['credits'] for k, v in t['tiers'].items()} }  "
          f"пакети={ {p['credits']: (p['launch_cents']/100, p['regular_cents']/100) for p in t['packs'].values()} }  "
          f"ценови таблици={[x['id'] for x in t['tables']]}\n")
    check_free_claims(t)
    check_pack_prices(t)
    check_tier_costs(t)
    check_subscription_claims()
    check_handling_price()
    check_credits_v2()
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

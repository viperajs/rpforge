# Проверка на plan генератора (Prompt Builder): 2026-10-05

Проверявани са `ai/prompt_builder_spec.py` (класификатор, шаблони, Look & feel),
`backend/ai_generator.py` (`_plan_request`, `_needs_nui`, `wants_nui_design`) и `backend/bg_translate.py`.
На машината няма `ANTHROPIC_API_KEY`, затова **не е пускан реален план** през Sonnet 4.6. Всичко
по-долу е детерминистичната част, която решава какво получава моделът. Тестовете
`test_prompt_builder_spec`, `test_bg_translate` и `test_focused_prompt` минават: проблемите са
случаи, които тестовете не покриват.

## 1. Класификаторът бърка платените работи (10 от 17 идеи)

| Идея | Получава | Трябва |
|------|----------|--------|
| QBCore gopostal job with nui tablet | UTILITY | ECONOMIC |
| gopostal job | UTILITY | ECONOMIC |
| postop job with a tablet | UTILITY | ECONOMIC |
| courier job: deliver parcels to houses, get paid per parcel | UTILITY | ECONOMIC |
| garbage collector job | UTILITY | ECONOMIC |
| garbage job with a HUD tracker | **DISPLAY_ONLY** | ECONOMIC |
| taxi job with NPC customers | UTILITY | ECONOMIC |
| bus driver job with a route tracker UI | UTILITY | ECONOMIC |
| lumberjack job | UTILITY | ECONOMIC |
| mechanic job billing customers | JOB_GATED | ECONOMIC |

Правилно излизат `GoPostal delivery job…`, `pizza delivery job`, `electrician job … for money`,
`tow truck job`, `police HUD`, `speedometer HUD` и `job center menu`.

Защо е важно:
- **UTILITY** казва на модела „без парични операции и без сървърна валидация, освен ако командата
  не движи пари“. Планът за платена работа излиза без правилата от ECONOMIC: сървърът решава
  всичко, проверка на резултата преди плащане, cooldown, anti-spam, edge cases.
- **DISPLAY_ONLY** изрично **забранява server.lua** и всякакви сървърни събития. Боклукчийска
  работа с HUD се планира като чист HUD.
- **JOB_GATED** пропуска правилата за пари при „billing“.

Причини в `_ECONOMIC_SIGNALS` и `_STAKE_ACTIONS`:
- Липсват думите за работи: gopostal, postal, post op, courier, parcel, package, garbage,
  sanitation, taxi, bus driver, lumberjack, billing (има само `invoice`).
- `paid` и `deliver` не се хващат: има `pay(?:out|check|ment)?` и `delivery`, но не `paid` и
  `deliver(ing|s)?`.
- Правилото „дума за дисплей без пари печели“ прави всяка работа с `HUD` DISPLAY_ONLY.

## 2. „Таблет“ не се разпознава като UI
`courier job with a tablet`, `gopostal job with tablet and levels` и `job dostavchik with tablet`
дават `needs_nui=None`. Тогава планът няма Look & feel блок и билдът не получава NUI дизайн
модула, тоест таблетът излиза в стандартния вид. Детекторът в `script_preprocess` не знае
думите tablet, menu, dashboard и job center.

## 3. Българският речник няма думите за тези работи
- `куриерска работа, доставяш колети…` → `kurierska job, dostavyash koleti…`
- `работа доставчик с таблет` → `job dostavchik with tablet`
- `работа за боклукчия с худ` → `job for boklukchiya with HUD`

Липсват куриер/куриерски, колет, доставчик/доставяш, боклукчия, таксиметров и др. Затова
българските идеи стигат до класификатора като транслитерация и попадат в грешния тип.
`гопостал` минава като `gopostal`, но и то дава UTILITY (т.1).

## 4. Шаблонът ECONOMIC не описва работа със смяна/маршрут
Дори когато типът е правилен, шаблонът е за магазин/обир/продажба. Не иска:
- как започва и свършва смяната;
- служебно превозно средство и ключове, с откриване на ресурса за ключове;
- носене на колет;
- GPS до всяка спирка и обратно;
- плащане веднъж в края с път при неуспех;
- създаване на таблиците при старт;
- система за взаимодействие с откриване ox_target/qb-target/interact вместо твърда зависимост.

Точно тези липси счупиха qb-gopostal на сървъра (виж ISSUES.md, т.1–4).

## 5. Look & feel няма правила за тракер на работа
`LOOK_RULES` казва само „clear of the minimap“. Липсват:
- тракерът да е вдясно и центриран, видим през целия маршрут;
- ключ, различен от E;
- цветове на марка от играта (GoPostal синьо/бяло с червено, PostOP бежово/кафяво).

Модулът `ai/prompts/nui_design.md` е на 6683 от лимита 6800 байта
(`test_focused_prompt.py`), така че добавянето изисква съзнателно вдигане на лимита.

## 6. Лимитът от думи е тесен за работа с UI
`ROLE` иска под 250 думи плюс до 110 за Look & feel. План за работа с тракер и таблет трябва да
опише смяната, маршрута, плащането, ключовете, тракера и таблета. Моделът ще съкращава точно
детайлите, които после липсват в билда.

## Какво да се направи (по приоритет)
1. Класификатор:
   - да добави думите за платени работи и `paid`, `deliver`, `billing`;
   - ако има „работа“ и пари/маршрут/смяна, да е ECONOMIC, дори да има HUD;
   - тестове с горните 17 идеи.
2. NUI детектор: tablet, menu, dashboard. Тест.
3. Български речник: куриер, колет, доставчик, боклукчия, таксиметров и т.н. Тест в
   `test_bg_translate.py`.
4. ECONOMIC шаблон: клауза „ако е работа със смяна/маршрут“ с т.4.
5. Look & feel и NUI модул: правилата от т.5 и ISSUES.md т.25.
6. Реален план за `QBCore GoPostal job with levels and a tablet` (струва малко, иска API ключ),
   сравнен с `improved/`.

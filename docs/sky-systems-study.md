# Sky Systems (sky_base / sky_jobs_base / sky_mechanicjob): какво да вземем за ScriptForge

2026-11-09. Прочетено е https://github.com/viperajs/-sky-systems-.git (1 squash commit,
PR #17 от Claude клон, 29.10.2026). Три ресурса, ~115 000 реда Lua, реконструирани от
escrow оригинал (хедъри „Deobfuscated & Cleaned“, `resource.rpf` + Keymaster grant до
всеки). **Нито ред код от репото не е копиран тук или в промптовете** — ресурсите са
търговски (Tebex escrow). Взети са само архитектурни модели, както при
`docs/framework-research/` (170 официални ресурса, цитирани, не копирани).

| Ресурс | Lua файлове | Редове | Роля |
|---|---|---|---|
| `sky_base` | 101 | 10 742 | bridge: framework / inventory / target / progress / phone / fuel / keys / housing адаптери, callbacks, DUI |
| `sky_jobs_base` | 63 | 60 694 | обща „job база“: duty, grade permissions, society пари, storage, гараж, магазин, гардероб, таблет, radial меню, in-game конфигуратор на точки |
| `sky_mechanicjob` | 70 | 44 344 | конкретна работа върху базата: поръчки за тунинг, монтаж на части, лифт, dyno, нитро, износване, доставки на части |
| `tests/` | 19 spec + `check_scripts.py` | 5 594 | реалните файлове заредени с `loadfile(path, "t", env)` в stub среда на чист `lua`; `luac -p` + `node --check`; всеки `Sky.Cb.Trigger("x")` да има `Sky.Cb.Register("x")` |

## 1. Как е построена една „работа“ при тях

Работата **не е таблица** — името, етикетът и грейдовете са на framework-а (qbx/qb/esx) и
се четат през bridge-а при всяко извикване (`Sky.FW.GetJob(src)`, `GetJobData(src,
"grade"|"duty")`), никога от клиента. Базата добавя около тях:

| Част | Къде живее | Правило на сървъра |
|---|---|---|
| Permissions по грейд | таблица `(job, grade, permissions JSON, restrictions JSON)`, кеш в паметта | `getActor(src)` → `{job, grade, boss, can(perm)}`; boss може всичко; 14 permission id-та (MANAGE_MEMBERS, MANAGE_MONEY, MANAGE_WAREHOUSE, PURCHASE_SUPPLIES, GARAGE_VEHICLES, SELL_VEHICLES …) |
| Society сметка | `finances (job unique, balance)` + `transactions (job, type, amount, sender, reason, date)` | дебит = `UPDATE … SET balance = balance - ? WHERE job = ? AND balance >= ?`; при неуспешно плащане към играча — refund на society; **всяко** движение пише ред в ledger-а, вкл. hire/fire/promote/permissions_updated |
| Hire / fire / promote | callback `setMember` | permission → целта е в **същата** работа → не себе си → `target.grade < actor.grade` → новият грейд ≤ максимално присвоимия → framework SetJob → ledger |
| Покана за работа | `pendingInvites` с TTL | 3 s rate limit; id + срок се проверяват при приемане |
| Duty | `playerDutyState[src]` + framework duty | терминал = точка от конфигуратора; **слабост: fail-open** (неизвестно = на смяна) — в mechanic import-а е обратното („unknown duty is not duty“) |
| Storage / locker / trunk | ox_inventory stash-ове `skyjobs_st_<job>_<station>`, locker с owner = identifier | регистрирани с група, която никой няма → ox UI не може да ги отвори без сървърната сесия; всеки трансфер проверява сесия, работа, duty, разстояние ≤ 10 m, брой 1..100000, capacity, restriction списък; взима първо, дава после, връща при грешка |
| Гараж | `garage_vehicles (job, plate unique, model, garage_type, state stored/out, props, fuel, purchase_price)` | spawn claim в `pendingSpawns` + `UPDATE … WHERE state = ?`; номерът се генерира на сървъра; потвърждението за spawn трябва да дойде от същия source със същия номер; продажба = атомарен DELETE + credit `purchase_price × %` |
| Магазин на работата | каталог в сървърната дефиниция на работата | клиентът праща само `{name, amount}`; int ≥ 1, ≤ 500 на ред, ≤ 50 реда; `CanCarryItem` + общо тегло; дебит society → AddItem по ред → refund на неуспелите |
| Точки за взаимодействие | `creator_data` JSON `{entries[{jobKey, points[{type,x,y,z,heading}], locationSettings}]}`, поставени in-game с `/jobconfig` | `FindStationPoint(src, job, stationId, types)`: най-близката точка от позволен тип спрямо **сървърната** позиция на педа, ≤ 10 m, `requiresDuty` от настройките на точката |
| Plug-in договор | `exports.sky_jobs_base:RegisterJobs(resource, {name,label,color,shop,props,vehicles,storage,offDutyJob})`, `RegisterTabletApps(resource, apps)`, клиентски `exports("getRadialActions")` / `("triggerRadialMenuAction")`, точките вдигат локално събитие `sky_jobs_base:interaction:<job>:<type>` | ресурсът се казва `sky_<group>job` — базата го намира по името |

### Конкретната работа (mechanic) върху базата

- Клиентът праща `amount`, **сървърът не го чете**: всеки ред се преоценява от
  `Pricing.PriceEntry(ctx, optionId, value)`, а моделът идва от `GetEntityModel(vehicle)`
  на реалната кола, намерена по номер + разстояние ≤ 15 m около платеца (никога по netId
  от клиента).
- Плаща се **преди** работата, refund при всеки по-късен неуспех (insert, item, грешка).
  Refund на поръчка = `UPDATE … SET status='refunded', paid=0 WHERE id=? AND job=? AND
  status='pending' AND paid=1`, `affected == 1` — няма двоен refund.
- Монтаж на част: `prepareInstall` (работа + duty + номер на колата от поръчката +
  `HasItem`) → анимации на клиента → `completeInstall`: същите проверки отново →
  `RemoveItem` на сървъра (връща го при изгубена гонка) → optimistic lock върху
  `items` JSON → записва се **само тази част**, със стойността от сървърната поръчка,
  не от клиентския snapshot → ако `NetworkGetEntityOwner(vehicle) ~= src`, модът се праща
  на owner-а (иначе синхронизацията го изтрива).
- Стандартните модове се сливат в `player_vehicles.mods` / `owned_vehicles.vehicle`, за да
  ги връща гаражът; разширеното (stance, нитро, RGB, handling) — в собствена таблица с
  upsert; клиентът ги прилага при влизане в седалката (poll 500 ms + event).
- Всичко е RPC callbacks `sky_mechanicjob:<domain>:<verb>` с отговор `{success, error,
  data}`; net events само за fire-and-forget (антилаг, лифт).
- `config/sv_functions.lua` е **server-only адаптер** (escrow_ignore): framework, пари,
  предмети, society, `GetNearbyVehicleByPlate`, `GetVehicleByNetId` (тип 2 + разстояние),
  `HasPermission` — клиентът ги променя без да пипа escrow кода.

### Слабости там (да не ги копираме; добри анти-примери)

1. Restriction списъците се прилагат само когато грейдът **има** permission-а
   (обърната логика) — грейд без права има пълен достъп до storage и гараж.
2. Boss меню действията (withdraw, hire/fire, bonus) нямат проверка за място; duty
   терминалът също — всеки служител сменя смяната отвсякъде.
3. Duty fail-open в базата.
4. `parkVehicle` пази клиентския `props` (до 64 KB) и го прилага при следващ spawn.
5. `tuning:getProperties` без auth — всеки клиент чете модовете на всеки номер.
6. Клиентът избира коя механична работа получава прихода (`societyJob`).
7. Грейдът не се проверява при монтаж/refund — само работа + duty.
8. Storage/trunk движенията не се логват; покупките се логват като generic `expense`.
9. `multijob:switch/setDuty/removeSelf` нямат сървърна страна; `Config.maxPing` не се чете.

## 2. Сравнение с това, което ScriptForge казва днес

Вече покрито от RPForge (планер `ai/prompt_builder_spec.py`, build prompt
`ai/prompts/scriptforge_compact.md`, `security_scan.py`):

- цени от сървъра, клиентът праща име + брой; `tonumber`, долна граница 1 (ECONOMIC +
  `client-trusted-value`, qb-inventory lower bound)
- атомарен `UPDATE … WHERE balance >= ?` + affected rows; charge преди grant; refund при
  неуспех (ATOMIC BALANCE OPERATIONS, `purchase-without-balance-check`)
- сървърна дистанционна проверка на всяка награда; `CanAddItem` преди премахване
- job/grade/duty **като число**, server-side; ESX `onDuty ~= false`
- society: qb-banking (не qb-management), Renewed-Banking за Qbox, esx_addonaccount —
  с проверка на баланса първо (`docs/framework-research`, R40)
- договор client↔server: всеки `TriggerServerEvent` да има `RegisterNetEvent`
  (security_scan ред 284) — същото, което прави `check_scripts.py` при тях
- една interaction система, засечена с `GetResourceState` (ox_target → qb-target →
  textui), ключове през засечения key ресурс
- `CREATE TABLE IF NOT EXISTS` при старт, за да не блокира пропуснат SQL импорт

**Какво липсва** — планерът има шаблон за „инструмент на работа“ (JOB_GATED: MDT,
dispatch) и за „работа с маршрут“ (ECONOMIC → JOBS WITH A SHIFT OR ROUTE: доставки,
такси, боклук), но **няма шаблон за „работа с работно място“** — ресурс като police /
mechanic / ambulance / taxi company с duty терминал, boss меню, society, склад, гараж,
гардероб, магазин. Днес такава идея получава ECONOMIC или JOB_GATED и планерът измисля
сам кои от тези части да включи и как да ги пази. Конкретно не се казва никъде:

| Липсващо правило | Откъде идва |
|---|---|
| Hire/fire/promote: целта е в същата работа, не себе си, по-нисък грейд от извикващия, новият грейд ≤ грейда на извикващия (boss може всичко) | `setMember` |
| Permissions по грейд като матрица в config.lua (`Config.Permissions[job][grade] = {...}`), една функция `can(src, perm)` на сървъра пред всяко privileged действие | `getActor` / Permission enum |
| Ledger: всяко движение по society сметката и всяко кадрово действие пише ред (кой, какво, колко, защо, кога); boss менюто го показва | `transactions` |
| Duty: неизвестно = **не** на смяна; смяната се сменя само на терминала (сървърна дистанция) | mechanic import vs. базата |
| Job storage: ox_inventory stash регистриран с `groups = {[job] = minGrade}` (ox сам пази), име `<resource>_<job>_<station>`; locker с `owner = identifier`; qb-inventory: `OpenInventory('stash', id)` след сървърна проверка на работа + разстояние | `storage.lua` |
| Job garage: таблица `(job, plate unique, model, state, props, fuel)`; spawn през `UPDATE … WHERE state='stored'` преди да се създаде колата; колата се създава от сървъра с номер от DB; props се прилагат от **записа**, не от клиента; park приема само плоча, която е `out` и е до играча | `garage.lua` + слабост 4 |
| Точки за взаимодействие в `Config.Locations[job] = { duty = vec, boss = vec, storage = vec, garage = {menu, spawn[], park}, wardrobe = vec, shop = vec }` и една сървърна функция „играчът е до точка от тип X на своята работа“ (≤ 10 m) — използвана от **всеки** handler на такава точка | `FindStationPoint` |
| Механик/тунинг: модът се прилага на клиента, но се **записва по стойността от сървърната поръчка**, само за монтираната част; ако монтиращият не е network owner, модът се праща на owner-а; колата се намира по номер + разстояние, не по netId | `completeInstall` |
| Поръчка със статус: преходите само с `UPDATE … WHERE status = '<от>'` и `affected == 1`; плащане преди работата, refund при всеки неуспех | `tuning:purchase` / refund |

## 3. Какво беше направено (2026-11-09, клон `worktree-sky-job-rules`)

1. **Планер** — `ai/prompt_builder_spec.py`: `WORKPLACE_RULES` („JOBS WITH A WORKPLACE“,
   ~260 думи) завършва и ECONOMIC, и JOB_GATED шаблона: локациите в config.lua и една
   сървърна проверка „до точка от този тип на *своята* работа“, duty неизвестно = не на
   смяна, `Config.Permissions[job][grade]`, hire/fire/promote само върху член на същата
   работа с по-нисък грейд до грейд не над извикващия, society през сметката на
   framework-а + ledger таблица, stash регистриран към работата, гараж таблица със
   `UPDATE … WHERE state = 'stored'` и модове от записа, каталог на магазина в config.
   Класификация без промяна: „mechanic/police/ambulance job …“ → JOB_GATED, „taxi
   company …“ → ECONOMIC — и двата носят блока. Тестове:
   `test_economic_and_job_gated_spell_out_workplace_jobs`,
   `test_workplace_ideas_land_on_a_template_with_the_block`.
2. **Build prompt** — `scriptforge_compact.md`, „Authority and lifecycle“: четири
   изречения (кадрова йерархия от сървърния player object; duty неизвестно = off;
   state преходи с `UPDATE … WHERE status = <from>` и affected rows; кола по записания
   номер + разстояние, не по netId; модът се записва от сървърния запис и се прилага на
   network owner-а). Бюджетът в `test_focused_prompt.py` 13700 → 14500 (QBCore 14369).
3. **Верификация** — `security_scan.py`: `job-management-without-rank-check` (high; нов
   guard `rank` = boss дума или грейд сравнен с грейд, никога с Config минимум; Qbox
   `AddPlayerToJob`/`RemovePlayerFromJob` са `set_job` sinks) и
   `stash-without-access-control` (low; `RegisterStash` без owner и без groups).
   Fixtures под `tests/fixtures/security/`, `docs/security_rules.md` прегенериран.
   Резултатът от сканирането на 170-те официални ресурса е в §4.
4. **Benchmark** — `tasks.jsonl` 30 → 32: `qb-mechanic-company` и `esx-taxi-company`
   (hard; и двете се събират в Standard по оценката на `build_size`).
5. **Framework research** — ред за `viperajs/-sky-systems-` в `sources.tsv` (pinned
   `87dfd84`), бележка и анти-примерите в `README.md`.

## 4. Сканиране на корпуса с новите правила (2026-11-09)

`backend/tools/framework_corpus.py clone` + `scan` върху 170-те официални ресурса и трите
Sky ресурса (всеки като отделен ред в `sources.tsv`):

| | Официални (170) | Sky (3 ресурса, 242 файла) |
|---|---|---|
| Lua, който не компилира (blocking) | 0 | 0 |
| `job-management-without-rank-check` | 0 | 0 (`setMember` сравнява грейдовете; qb-management има `isboss`, esx_society `'boss'`) |
| `stash-without-access-control` | 0 (13 извиквания на `RegisterStash`, всички с owner или groups) | 0 (stash-овете са с група) |
| critical / high общо | 92 / 274 (както преди промяната: правилата не добавят нищо) | 0 / 16 (`nui-message-unhandled` 8, `sql-string-concat` 7, `framework-funcref-type-check` 1) |

Нула фалшиви положителни върху работещ код; правилото за ранг стреля на 6 ръчно
написани форми (ESX `setJob` само с проверка на работата, Qbox `AddPlayerToJob` през
callback, QBCore грейд сравнен с `Config.MinGrade`) и мълчи на `grade_name == 'boss'`,
`HasGroup` + сравнение на грейдове и на смяна на собствената работа.

**Реален план (Sonnet, изолиран бекенд, 49 s):** „Mechanic company: duty terminal, boss menu
с hire/fire/promote и withdraw с transaction log, job storage, job garage с две коли“ →
`Resource type: ECONOMIC`; планът описва един сървърен `CheckLocation(src, pointType)` за
всеки handler, `Config.Permissions["mechanic"][grade]`, hire/fire/promote с проверка „не
себе си, по-нисък грейд, не над грейда на извикващия“, qb-banking с баланс преди
`RemoveMoney` и `mechanic_ledger` таблица, ox stash с `groups = {["mechanic"] = 0}`,
`UPDATE mechanic_garage SET state='out' WHERE plate=? AND state='stored'` с проверка на
affected rows и модове от реда. Един пропуск на планера, не на блока: duty през
`Player.Functions.SetJob` вместо `SetJobDuty` — кандидат за следващото уточнение.

Не предлагам bridge слой като `sky_base` в генерираните ресурси: ScriptForge строи за
един framework, избран от клиента, и единственото, което трябва да се засича в
runtime, вече се засича (target, keys, progress през ox_lib). Един `bridge.lua` би
струвал output бюджет без да реши проблем на клиента.

# Пакет „скриптове 2“ (brutal_* ×4, vms_* ×3): какво работи, какво не, какво взе ScriptForge

2026-11-10. Прочетена е папка със седем ресурса, дадена от собственика: `brutal_policejob`
1.1.1, `brutal_ambulancejob` 1.2.2, `brutal_reports` 1.2.1, `brutal_notify` 1.0 (Brutal
Scripts) и `vms_identity` 1.0.0, `vms_multichars` 1.1.8, `vms_spawnselector` 1.0.2 (VMS).
52 Lua файла, 11 JS, ~740 KB код. Това са търговски ресурси в четим вид (файлове, които
производителят доставя криптирани с Asset Escrow, тук са обикновен текст), и два от тях
носят вграден backdoor. **Нито ред от тях не е копиран в репото, в промптовете или във
fixtures** — както при `docs/sky-systems-study.md` са взети само модели и грешки. Папката
остава извън репото.

Проверката е статична: собствените проверки на RPForge (`script_checker.check`,
`verify_pipeline.static_report`) плюс прочит на всеки сървърен файл. Нищо не е пускано на
FXServer, така че „работи“ по-долу значи „компилира се, манифестът и NUI договорът са
цели, и логиката се чете вярно“, не „тествано в игра“.

| Ресурс | Framework по конфиг | Присъда |
|---|---|---|
| `brutal_notify` | standalone | работи; дребни недостатъци |
| `brutal_reports` | `Core = 'QBCORE'`, но известията са с ESX събитие | стартира; всяко админ действие е отворено за всеки играч |
| `brutal_policejob` | `Core = 'QBCORE'` | **backdoor**; стартира, но глобите зависват и половината сървър е отворен |
| `brutal_ambulancejob` | `Core = 'QBCORE'` | клиентът е счупен от един ред; сървърът раздава пари и предмети |
| `vms_identity` | само ESX | работи с `okokNotify`; две грешки във валидацията |
| `vms_multichars` | само ESX (форк на esx_multicharacter) | работи; слотовете и стартовият пакет не се пазят на сървъра |
| `vms_spawnselector` | `Config.Core = "ESX"` | **backdoor**; самият селектор работи |

Четирите `brutal_*` са настроени за QBCore, трите `vms_*` работят само с ESX
(`@es_extended/imports.lua`, `exports["es_extended"]`): **на един сървър не могат да
тръгнат всички едновременно** без смяна на конфигурацията на едната група.

## 1. Какво не работи

### 1.1 Два backdoor-а (изпълнение на чужд код на сървъра)

- `brutal_policejob/server/server.lua:389` — заявка към `cfx-re.org` (имитация на cfx.re),
  отговорът се компилира с `load()` и се изпълнява при всеки старт на ресурса.
- `vms_spawnselector/fxmanifest.lua:23` — в `server_scripts`, след коментар
  `--[[server.lua]]` и 1100 интервала, стои `node_modules/internal/.sessionManager.js`.
  Файлът държи низ, XOR-нат с 3; декодиран, той тегли JavaScript от `steaxscripts.com` и го
  подава на `eval`. Името `eval` също е кодирано (`"fubo"`).

И двата дават на оператора на адреса пълен достъп до процеса на FXServer (файлове,
`server.cfg`, базата). Ако пакетът е работил на жив сървър, сървърът се смята за
компрометиран: сменят се паролата на базата, license key, rcon, tokens и webhook-ове, и
се търсят същите редове в останалите ресурси.

Други следи от същата машина: `shared_script "@SecureServe/…"` в манифестите на
`vms_multichars` и `vms_spawnselector` (без ресурса SecureServe тези редове дават грешка
при старт), четири пъти добавен `server_scripts { '@mysql-async/lib/MySQL.lua' }` в
`brutal_notify` (ресурс без база), и истински Discord webhook в
`brutal_reports/server-utils.lua` (който има файла, може да пише в канала).

### 1.2 Счупено

| Къде | Какво | Последица |
|---|---|---|
| `brutal_ambulancejob/cl_utils.lua:17` | ред `Default QB Notify:` без `--` | файлът не се компилира; `notification`, `TextUIFunction`, `OpenMenuUtil`, `ProgressBarFunction`, `setUniform` не съществуват → всяко меню и известие на клиента дава грешка |
| `brutal_policejob` `GetFines` | `Config.Billing = 'false'` (низ) не съвпада с никой клон, а callback-ът чака `while sql == false` | отварянето на глобите в MDT не връща никога и оставя въртяща се нишка при всяко извикване; `GiveFine` не записва нищо и казва „успешно“ |
| `brutal_policejob` MDT търсене по номер | `GetPlayerByIdentifier(owner).name` при собственик офлайн е nil → грешка в DB callback-а → `sql` не става true | търсенето зависва, щом някой от намерените собственици не е онлайн |
| `brutal_policejob/client/client.lua:1716` | `SendNUIMessage({type = "disablecam"})`, страницата слуша `action === "DisableCam"` | рамката на камерата остава на екрана след изход с Backspace |
| `brutal_policejob`, `brutal_ambulancejob` | няма `.sql`: `ambulance_invoice_types`, колони `jail_time`, `jail_reason`, `mdt_notes`, `mdt_photo`, `is_dead` | без ръчно добавяне затворът, бележките и фактурите дават SQL грешки |
| `brutal_policejob` | `GetFines`/`GetLincences`/`GetNotes` пазят резултата в глобални `sql`, `FinesTable`, `NotesTable` | двама полицаи едновременно получават резултатите един на друг |
| `brutal_reports` | `Core = 'QBCORE'`, а `notification()` праща `esx:showNotification` | на QBCore известията не се показват; на ESX `exports['qb-core']` гърми и `StaffCheck` не съществува |
| `vms_identity/server/main.lua:112` | `numHeight < min and numHeight > max` (трябва `or`) | ръстът никога не се отхвърля; нечислов ръст дава грешка и формата виси |
| `vms_identity` | `MaxNameLength = 26`, колоните са `VARCHAR(16)` | име от 17–25 знака минава проверката и се реже или UPDATE-ът гърми |
| `vms_identity` | `Config.Notification` вика `exports['okokNotify']` преди `EnableGui(false)` | без okokNotify формата остава отворена след успешна регистрация |
| `vms_spawnselector/server/server.lua:8` | `json.decode(result[1].position)` при NULL | „последна позиция“ не отговаря и играчът остава в селектора |
| `vms_multichars/server/main.lua:137–143` | списъкът с `ALTER TABLE` се строи и не се изпълнява | колоните за идентификатор не се разширяват (мъртъв код от оригинала) |
| `brutal_notify` | id на известие = `Math.random()*1000` | две известия с еднакъв номер се стилизират и махат заедно |

### 1.3 Отворени сървърни събития

Нито едно от тези не пита кой го праща. Всеки играч с инструмент за пращане на събития
може:

| Ресурс | Събитие | Какво позволява |
|---|---|---|
| ambulance, police | `…:server:AddItem(ItemTable, Paytype)` | всеки предмет, всякакъв брой, без цена (цената идва от клиента; отрицателна дава пари) |
| police | `…:server:prisonJobPay({account, amount})` | произволна сума по сметката |
| ambulance, police | `…:server:RemoveMoney(account, amount)` | сума от клиента |
| ambulance | `…:server:GiveInvoice(target, label, price)` | взима произволна сума от банката на произволен играч |
| ambulance | `…:server:MedicerMenuAnims(Target, "revive")` | плаща `ReviveReward` на посочен играч след 57 s, неограничено |
| ambulance | `MedicerMenuUseItem`, `carry`, `puton`, `putonBED`, `SetDutyStatus` | съживяване/носене на всеки отвсякъде; „на смяна“ без работа, с позициите на медиците |
| police | `…:server:policeMenuEvent(target, 'jail', …)`, `finishJail`, `refreshJailTime` | затвор за всеки (с изчистен инвентар) и излизане от затвора |
| police | `GiveFine`, `RemoveLicence`, `AddUserPhoto`, MDT callbacks, `arealock`, `SetCameraStatus` | глоби от името на всяко общество, четене на `users` по име, зони за всички |
| reports | `ReviveEntity`, `FreezeEntity`, `SetEntityCoords(GOTO/BRING)`, `CloseReport`, `NewMessage` | всяко админ действие без `StaffCheck`; целият списък с идентификатори отива при всеки клиент |
| multichars | `CharacterChosen(charid, isNew)` | слот над лимита; повторен стартов пакет; `setRoutingBucket` по желание на клиента |

Във всички NUI страници текст от играч (име, заглавие и описание на доклад, съобщение) се
вмъква като HTML.

## 2. Какво е добро в тях (моделите, които си струва да знаем)

- **Bridge файл** (`core/server-core.lua`, `core/client-core.lua`): един `Config.Core`,
  шепа обвивки (`GetIdentifier`, `GetAccountMoney`, `AddMoneyFunction`, `RemoveItem`,
  `GetPlayerJob`, `RESCB`) и никъде другаде име на framework. Същото за inventory, TextUI,
  progress bar и billing в `cl_utils.lua`/`sv_utils.lua`, извън escrow.
- **Обхват на една работа**: полиция = duty, гардероб, оръжейна, гараж по ранг, белезници и
  водене, затвор с работа, глоби, MDT (хора, коли, бележки, снимки, лицензи), камери,
  радари, четец на номера, сирени, заграждане на зона, повиквания. Бърза помощ = екран на
  смъртта с два таймера, повикване, меню на медика по части на тялото, носилка, количка,
  легла, NPC лекар, фактури. Това е списъкът, по който се мери една „пълна“ работа.
- **Известия**: един export и едно клиентско събитие с еднакви аргументи, четири типа,
  позиция, която играчът мести и се пази.
- **Регистрация** (`vms_identity`): всяко поле се проверява на сървъра, преди да се запише.
- **Избор на герой**: собствен routing bucket, префикс на идентификатора по слот, камера
  и превю на героя; **селектор**: камера над всяка точка, „последна позиция“, мъртвият се
  връща само там.

## 3. Какво не казваше ScriptForge

| Тема | Преди | Сега |
|---|---|---|
| Backdoor в качен ресурс | безплатният Script Checker върна „0 грешки“ и за двата | три правила: `backdoor-remote-code`, `backdoor-hidden-loader`, `manifest-hidden-script` |
| Действие върху друг играч | верификаторът гледаше само пари, предмети и работа | `player-action-without-caller-check` (high) |
| Плащане през обвивка в друг файл | `AddMoneyFunction(source, data.account, data.amount)` не се виждаше | глобалните функции на сървърните файлове се четат заедно |
| Планер: белезници, затвор, глоба, съживяване | нищо за „кой пита“ и „къде са двамата“ | блок `ACTIONS ON ANOTHER PLAYER` в ECONOMIC и JOB-GATED |
| Планер: админ инструмент, герои, смърт, известия | по едно изречение или нищо | по един ред в UTILITY и DISPLAY-ONLY |
| `Config.Core` | четеше се като смесени framework-ове | познава се като избор по време на работа |
| `@mysql-async/lib/MySQL.lua` | „липсва импорт на MySQL“ | приема се (mysql-async, или oxmysql чрез `provide`) |

## 4. Какво беше направено (2026-11-10, клон `feature/script-pack-study`)

- **`backend/backdoor_scan.py`** (нов, чист, линеен) и три правила в `script_checker.py`:
  изтеглен текст, подаден на `load`/`loadstring` (Lua) или `eval`/`new Function`/`vm.runIn…`
  (JS, вътре в callback-овете на `https.get`, `http.request`, `fetch`…); име на `load`,
  `PerformHttpRequest`, `eval`, `Function`, `require` или уеб адрес, скрито в escape кодове,
  `string.char`, разделени низове или кодиран низ (XOR с един байт, base64, hex, обърнат,
  rot13) — името се декодира и се казва кое е, а недекодируем текст не се докладва; запис в
  манифеста, избутан с 80+ интервала, или скрипт с име, започващо с точка. Копие в
  `frontend-react/src/lib/checkerRules.ts`, нов въпрос във FAQ, три изречения на страницата.
- **`security_scan.py`**: `_share_globals` (глобалните функции на сървърните и shared
  файлове се виждат от всеки сървърен файл; помощник от друг файл се анализира с фактите на
  своя файл, а находката сочи реда на извикването); `player-action-without-caller-check` —
  native върху ped-а на посочен от клиента играч (`SetEntityCoords`, `FreezeEntityPosition`…),
  `DropPlayer`/`SetPlayerRoutingBucket`, `ClearInventory`, или клиентско събитие, чието име
  казва действие (cuff, jail, revive, freeze, bring, kick…), без нито една проверка преди
  него. Fixture двойка, `docs/security_rules.md`.
- **`manifest_scan.head_pattern`** и шест регекса със същата форма: `\s*\(?\s*` беше
  квадратичен по дължината на интервалите след име на директива (16 000 интервала — 1,2 s,
  60 000 — 16 s, на публичния Checker без акаунт). Сега `\s*(?:\(\s*)?`.
- **Планер** (`ai/prompt_builder_spec.py`): `PLAYER_ACTION_RULES`; редове за админ
  инструмент, създаване/избор на герой и spawn, смърт и respawn в UTILITY; ред за ресурс за
  известия в DISPLAY-ONLY; `notify resource|script|system` е display сигнал.
- **Build prompt** (`scriptforge_compact.md`): шест реда за действия върху друг играч;
  бюджетът е 15 100 байта (беше 14 500).
- **Benchmark**: три трудни задачи — `qb-police-custody`, `esx-death-revive`,
  `std-staff-reports` (35 общо).

## 5. Калибриране

- Script Checker върху 173-те ресурса от `docs/framework-research/sources.tsv`: нула
  находки от трите нови правила. Върху пакета: и двата backdoor-а, с ред и домейн.
- `framework_corpus.py scan` преди и след: единствената разлика в critical/high е една
  изчезнала грешна находка (`qb-inventory:server:giveItem`, подаряване на собствен предмет,
  вече се вижда премахването в `RemoveItem` от друг файл). Новото правило — нула находки;
  първата му версия хвана четири `FreezeEntityPosition` върху кола и обект
  (qb-mechanicjob, qbx_police) и затова entity native-ите се броят само върху
  `GetPlayerPed(<id от клиента>)`.

## 6. Оставено

- Верификаторът не вижда: jail чрез `UPDATE` по идентификатор от клиента, broadcast на
  клиентски данни до всички (`arealock`), routing bucket по желание на клиента.
- Fix my script и Convert не казват на потребителя, че ресурсът му носи backdoor (при
  Convert `dynamic-code-load` влиза в корекцията, но не се назовава като backdoor).
- Checker-ът токенизира всеки Lua файл по веднъж на правило: ~4 s за 800 KB гъст Lua.
- Трите нови benchmark задачи не са пускани срещу модел (струва пари).

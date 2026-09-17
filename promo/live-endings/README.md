# Клипове с поправен край — качвай тези, не оригиналите

**Дата: 2026-09-17.**

Шест от клиповете в `promo/` завършват с карта **„Coming Soon — RP Forge —
AI-generated FiveM resources — Follow for the launch"**.

Сайтът е жив. Клип, който днес казва на зрителя, че продуктът още не е пуснат:

- убива единствения път към покупка точно в секундата, в която човекът е
  най-склонен да отвори линка, и
- е просто невярно.

Сред засегнатите са **двата клипа с най-силните ни разграничители** — конверсията
на цял ресурс и deploy-ът към сървъра.

## Кои са сменени

| Клип | Отрязано на | Нова дължина |
|---|---|---|
| `rpforge-convert` | 46.0s | 50.5s |
| `rpforge-deploy` | 42.2s | 46.7s |
| `rpforge-heist-howto` | 71.4s | 75.9s |
| `rpforge-how-it-works` | 89.6s | 94.1s |
| `rpforge-hud-howto` | 63.4s | 67.9s |
| `rpforge-mdt-howto` | 66.4s | 70.9s |

Тялото на клипа е непокътнато до точката на отрязване; сменена е само последната
карта. При `rpforge-deploy` честната бележка *„One step stays manual"* остава —
проверих я на кадър след пресглобяването.

**Новата карта:** „Build yours at RP Forge / Describe the script. Get the whole
resource. / RPFORGE.CO" — същият смисъл като края на останалите шест клипа, които
вече бяха правилни.

## Същото и в Short-овете — `live-endings/shorts/`

**Шест от деветте Short-а в `promo/shorts/` завършват със същата карта.** Те са
първите за качване (YouTube Shorts няма trust level), тоест проблемът беше в
по-приоритетната партида.

| Short | Отрязано на | Нова дължина |
|---|---|---|
| `rpforge-convert-short` | 34.63s | 38.6s |
| `rpforge-deploy-short` | 36.3s | 40.3s |
| `rpforge-heist-howto-short` | 47.07s | 51.1s |
| `rpforge-how-it-works-short` | 50.67s | 54.7s |
| `rpforge-hud-howto-short` | 42.37s | 46.4s |
| `rpforge-mdt-howto-short` | 44.13s | 48.1s |

Наред са: `rpforge-heist-short`, `rpforge-hud-short`, `rpforge-mdt-short`.

## Какво НЕ е сменено

Останалите шест клипа в `promo/` завършват с „Build yours at RP Forge" и са
наред: `rpforge-heist`, `rpforge-hud`, `rpforge-mdt` и трите `-broll`.

Отварящите карти на всички дванайсет са проверени и са верни — няколко дори
казват изрично **„Advanced tier"** и **„9 files"**, тоест клиповете още от
август обявяват тира, който писаното копи изпускаше.

## Как са направени

`tools/video/build.sh` — тялото до точката на отрязване плюс новата карта.
Прекодира се веднъж; оригиналите са пипнати само за четене.

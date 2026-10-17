# Видео pipeline

Прави промо клипове от екранни записи и титулни карти.

**Защо съществува:** `promo/YOUTUBE.md` казва, че 20-те+ клипа са правени с
`build_script_video.sh`. Този скрипт никога не е бил commit-нат — живял е в
контейнер на предишна сесия и е изчезнал с него. Това е замяната, и тя **е**
commit-ната.

## Първо пускане

```bash
tools/video/setup.sh          # взима истински ffmpeg (~80 MB, не се commit-ва)
```

Нужно е, защото единственият ffmpeg в средата е този на Playwright — компилиран
с `--disable-everything`, само VP8/webm, без H.264, без mp4, без звук, без
`drawtext`. Негоден за монтаж.

## Употреба

```bash
tools/video/build.sh out.mp4 tall|wide <сегмент> [сегмент...]
```

Сегментът е едно от:

| Форма | Значение |
|---|---|
| `card:<сек>:<заглавие>\|<подзаглавие>\|<НАДЗАГЛАВИЕ>` | Титулна карта |
| `clip:<файл>[:<начало>:<времетраене>]` | Кадър, по избор отрязан |

Пример — Short от NUI записите:

```bash
tools/video/build.sh out.mp4 tall \
  "card:2.5:Bank heist, built by AI|9 files from one paragraph|RP FORGE" \
  "clip:promo/nui-demos/heist-minigame.mp4:0:8" \
  "card:2:The UI is the generated one|Running, not a mockup|" \
  "card:2.5:rpforge.co|No subscription. Prepaid credits.|TRY IT"
```

## Анимация кадър по кадър (`frames.js`)

За промо с движение, а не само карти + записи:

```bash
node tools/video/frames.js tools/video/scenes/promo.html promo/rpforge-promo.mp4
node tools/video/frames.js tools/video/scenes/promo.html kadar.png --still 1.2   # един кадър
```

Сцената е HTML с `window.render(t)`: всеки елемент е чиста функция от
времето, без CSS анимации и таймери. `frames.js` вика `render(i/fps)`, прави
screenshot и го подава на ffmpeg — изходът е еднакъв при всяко пускане.
`window.SFX` в същата сцена описва звуковите сигнали; `sfx.js` синтезира
саундтрака от тях (без семпли — без copyright claim-ове).

`scenes/promo.html` — 17.5 s, 1080x1920 (Shorts/TikTok/Reels). Първите 2 s са
куката: от кадър 0 екранът е пълен с FiveM конзолни грешки, тресе се, и
„STILL WRITING / LUA BY HAND?“ се стоварва с червен flash. Никакъв fade-in —
зрителят решава дали да скролне за под секунда.

`scenes/convert.html` — 17 s, Framework Converter. Кука: „YOUR SCRIPT: ESX“ се
блъска в „YOUR SERVER: QBCORE“ → „WON'T START.“, после двете половини се
отварят като врати към продукта; всеки ESX ред се „разбърква“ в QBCore реда си.

Общите помощници (easing, детерминиран шум) са в `scenes/lib.js`.

### Петте Shorts от октомври 2026 (`promo/shorts-v3/`)

Всеки е 18 s, 1080x1920, със звук от `window.SFX`, и следва структурата на
вирусните Claude motion-graphics промптове: кука в първата секунда → kinetic
typography, shape play, движение на камерата, смяна на цветовете, срезове в
такт (120 bpm) → чист финален кадър (лого + rpforge.co), който се връща гладко
в началото. Промптът на всяка сцена е в коментара в началото ѝ.

| Сцена | Short | Кука (първата секунда) |
|---|---|---|
| `scenes/fix.html` | `fix-my-script-short.mp4` | „PLAYERS 64/64“ пада до 0 под SCRIPT ERROR → „1 ERROR. 0 PLAYERS.“ |
| `scenes/screenshot.html` | `screenshot-to-script-short.mp4` | затвор на камера над магазинен UI → „SCREENSHOT IN. SCRIPT OUT.“ |
| `scenes/verify.html` | `checked-first-short.mp4` | лента „опасност“ → „WOULD YOU RUN AI CODE ON YOUR SERVER?“ |
| `scenes/plan.html` | `free-plan-short.mp4` | касова бележка, всичко по 0.00 → „PLAN IT FOR €0.“ |
| `scenes/style.html` | `six-ui-looks-short.mp4` | девет еднакви „AI“ карти с печат SAME → „EVERY AI UI LOOKS LIKE THIS.“ |

Кориците са в `promo/covers-v3/` — кадър от куката (`--still <сек>`). Всички
наново:

```bash
for s in fix:fix-my-script screenshot:screenshot-to-script verify:checked-first \
         plan:free-plan style:six-ui-looks; do
  node tools/video/frames.js tools/video/scenes/${s%%:*}.html promo/shorts-v3/${s#*:}-short.mp4
done
```

`style.html` показва шестте NUI посоки от `ai/prompts/nui_design.md` с техните
шрифтове — `setup.sh` ги тегли заедно с тези на сайта. Звуците, добавени за
тези клипове: `shutter`, `print`, `alarm`, `crt`, `scan`, `tick`, `rip`.

## Как е устроено

- `card.js` рендерира картите като PNG през **Chromium**, не през ffmpeg.
  `ffmpeg-static` е без libfreetype, значи няма `drawtext`; а и HTML/CSS дава
  по-добра типография. Сочи към предварително инсталирания Chromium на средата
  (`playwright install` е забранен тук).
- `build.sh` нормализира всеки сегмент до еднакъв размер, 30 fps и `yuv420p`
  преди `concat`. Без това concat се чупи **тихо** — първият поток определя
  формата и останалите се мачкат.
- Изходът е H.264 в mp4, CRF 18. Готов за YouTube.

## Ограничения

- **Без звук.** Клиповете излизат тихи, както и предишните. Слагай музика при
  качване — библиотеката на YouTube избягва copyright claim-ове.
- `bin/ffmpeg` е в `.gitignore` (80 MB). Пускай `setup.sh` при нов контейнер.

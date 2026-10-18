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

`scenes/ghosted.html` — 15.5 s, 1080x1920 → `promo/rpforge-ghosted-short.mp4`.
Кука по ритъма (120 bpm): от кадър 0 — DM, оставен на „Seen“, и „YOUR DEV /
GHOSTED / YOU?“ на всеки удар (0, 0.5, 1.0 s); после първото съобщение се
превръща (match cut) в полето за описание на ScriptForge. Финалът връща куката:
„Never left on seen.“ Структурата следва промптовете за Opus 5.5 motion видео
от youmind.com: куката на удара, match cut от куката към продукта, твърди
срезове, без bounce easing, частици, glow и lens flare.

`scenes/showcase.html` — 30 s, 1080x1920 → `promo/rpforge-showcase-30s.mp4`.
Промптът „solution brief“ от същата библиотека с RP Forge като продукт:
палитрата на сайта (`frontend-react/src/index.css` `:root`), всичко, което
предлагаме, за 30 s. Кука „FIVEM SCRIPTS / FROM ONE / SENTENCE.“ от кадър 0,
после описание → безплатен план → build → проверки → screenshot → converter →
Fix my script → Deploy → цена → лого. Текстът е от началната страница.

`scenes/broke.html` — 15 s, 1080x1920 → `promo/rpforge-broke-short.mp4`.
Кука от кадър 0: FiveM конзола, залята с червени грешки, „YOUR SCRIPT BROKE.“
+ „AGAIN.“; после изречението се пише с клик на всеки клавиш, Lua се изгражда
файл по файл (срез на всеки удар, glitch на всеки срез), сплит „6 hours by hand“
срещу „~2 minutes with RPForge“ (Standard в `benchmarks/results/2026-10-03*`:
76–126 s; не слагай по-кратко време), зелена конзола, финал. Неон зелено/червено.

Общите помощници (easing, детерминиран шум) са в `scenes/lib.js`.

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

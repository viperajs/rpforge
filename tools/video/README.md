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

`scenes/launch.html` — 15 s, **1920x1080 @ 60 fps**, launch филм за rpforge.co
(`promo/rpforge-launch.mp4`). Монтажът е заключен на 128 BPM: 32 удара = 8 такта =
точно 15 s, и всеки срез пада на удар. Промптът се пише в ScriptForge композера →
буквите му се завихрят в ядро на ковачница, което имплодира → седем файла
изригват в 3D карусел → server/main.lua се сканира ред по ред („Failed means
free.“) → QBCore / ESX / Qbox на три удара → осем типа ресурси на осмини →
половин удар тишина → наковалнята, скобата и стрелката от логото се стоварват
нажежени до бяло и изстиват до цветовете на марката. Логото е векторизирано от
`promo/logo/mark.png` (99.3% съвпадение), за да се анимира на три части.
Саундтракът (kick, бас, пад със side-chain, удари по наковалня, реверб) е
синтезиран от `window.SFX` на същата мрежа.

`scenes/launch.html#tall` — същият филм, вертикален 1080x1920 за Shorts / Reels /
TikTok (`promo/shorts/rpforge-launch-short.mp4`). Същият монтаж и звук; само
разположението е друго: каруселът с файлове се върти около хоризонтална ос,
фреймуърците са три реда вместо три колони, логото е над надписа. Всичко за
четене стои между горните ~200 px и долните ~400 px, които платформите покриват
със своя интерфейс. Широката версия е пиксел по пиксел същата като преди.

```bash
node tools/video/frames.js "tools/video/scenes/launch.html#tall" promo/shorts/rpforge-launch-short.mp4
```

Общите помощници (easing, детерминиран шум) са в `scenes/lib.js`.

### Motion blur и паралелен рендер

`SCENE.subframes = N` рендерира N под-кадъра в рамките на `SCENE.shutter`
(по подразбиране 0.5 = 180°) и ffmpeg ги осреднява — истински motion blur.
`render(t, tf)` получава и времето на кадъра `tf`: по него сцената избира
кой план се вижда, за да не се смесят два плана в един кадър. Кадрите се
рендерират паралелно в няколко Chromium-а (`--workers`, по подразбиране до 4).

```bash
node tools/video/frames.js tools/video/scenes/launch.html promo/rpforge-launch.mp4
node tools/video/frames.js tools/video/scenes/launch.html part.mp4 --from 11 --to 15 --subframes 1   # бърз преглед на част
```

Пълният рендер отнема ~20 мин на 4 ядра и излиза ~32 MB (CRF 17).
Commit-натият `promo/rpforge-launch.mp4` е прекодиран до ~15 MB (SSIM 0.989
спрямо мастера), със звука −1.5 dB, за да не клипва след AAC:

```bash
F=tools/video/bin/ffmpeg
$F -i master.mp4 -c:v libx264 -preset slow -crf 21 -pix_fmt yuv420p -an v.mp4
$F -i v.mp4 -i master.wav -map 0:v -map 1:a -c:v copy -af volume=-1.5dB -c:a aac -b:a 192k \
   -shortest -movflags +faststart promo/rpforge-launch.mp4
```
(`master.wav` е `synth(window.SFX, 15)` от `sfx.js` — същото, което
`frames.js` пише до mp4-ката по време на рендера.)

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

- **`build.sh` е без звук.** Клиповете от карти + записи излизат тихи. Сцените
  на `frames.js` имат синтезиран звук (`sfx.js`); за останалите слагай музика
  при качване — библиотеката на YouTube избягва copyright claim-ове.
- `bin/ffmpeg` е в `.gitignore` (80 MB). Пускай `setup.sh` при нов контейнер.

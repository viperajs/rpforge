# Видео pipeline

Прави промо клипове от екранни записи и титулни карти.

**Защо съществува:** `promo/YOUTUBE.md` казва, че 20-те+ клипа са правени с
`build_script_video.sh`. Този скрипт никога не е бил commit-нат — живял е в
контейнер на предишна сесия и е изчезнал с него. Това е замяната, и тя **е**
commit-ната.

## Първо пускане

```bash
tools/video/setup.sh          # взима истински ffmpeg (~80 MB, не се commit-ва)
tools/video/setup.sh --voice  # + гласа за voice.py (~340 MB), само ако ти трябва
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

`scenes/hook-ensure.html` — 8 s, 1920x1080, картината под кука №1 от
`marketing/youtube_hooks.md` за видеото с теста без редакции: „I typed one
idea… got a full FiveM script. I haven't changed a line… now I type ensure.“
Идеята се изписва в полето и се натиска Generate, излизат файловете на
ресурса, на всеки файл +0 -0 и „0 lines changed“, после конзолата на сървъра с
`ensure <ресурс>` и мигащ курсор. Изход от конзолата няма: отговорът е
истинският запис, който идва след нея. Преди финалния рендер попълни
`scenes/hook-ensure.config.js` с истинския run (идеята, framework, tier,
бутона, файловете, името на папката) и нагласи времената в `LINES` по
записания глас; докато `sample` е `true`, всеки кадър носи надпис SAMPLE.

`scenes/hook-ensure-short.html` — същите четири такта като Short, 1080x1920,
по-бързо и с глас (около 6 s): гласът е `scenes/voice/hook-ensure-short.wav`
от `voice.py`, а кадрите и надписите вървят по времената на думите му.
Подредена е за плейъра на Shorts: нищо важно под горната лента, бутоните
вдясно и заглавието долу. Чете същия `hook-ensure.config.js`.

Общите помощници (easing, детерминиран шум) са в `scenes/lib.js`.

## Глас (`voice.py`)

```bash
tools/video/bin/venv/bin/python tools/video/voice.py tools/video/scenes/voice/hook-ensure-short.json
tools/video/bin/venv/bin/python tools/video/voice.py <спецификация.json> --voice am_michael   # друг глас
```

Синтезира гласа локално с Kokoro (Apache-2.0; моделът е от GitHub
release-ите на kokoro-onnx — облачната среда не пуска Hugging Face).
Спецификацията (JSON) дава гласа, скоростта, паузите и репликите; `pronounce`
поправя произношение („ESX“ → „E S X“). Всяка реплика се синтезира отделно и
се реже до думите, така че паузите са точно зададените. До спецификацията
излизат `.wav` и `.js` с `window.VOICE`: времената на думите и `gainDb`, който
води гласа до −15 LUFS. Kokoro не дава времена на думите, затова репликата се
дели по броя фонеми на всяка дума и всяка граница се мести към най-тихата
вдлъбнатина наблизо. `frames.js` слага гласа над сигналите на сцената (те се
свиват под него) с лимитер на −1 dBFS: видеото излиза около −15 LUFS.

Гласът е синтетичен и говори от първо лице — при качване маркирай видеото като
изменено/синтетично съдържание (както AI cold open-ите в `promo/YOUTUBE.md`).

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

- **Без звук в `build.sh`.** Клиповете от карти и записи излизат тихи, както и
  предишните. Слагай музика при качване — библиотеката на YouTube избягва
  copyright claim-ове. Сцените на `frames.js` имат синтезирани сигнали и по
  избор глас (`voice.py`).
- `bin/ffmpeg` е в `.gitignore` (80 MB). Пускай `setup.sh` при нов контейнер;
  за гласа (`bin/tts`, `bin/venv`) — `setup.sh --voice`.

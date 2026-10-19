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

## Кинематографично промо с летяща кола (`scenes/flight.html`)

34 s, 1080x1920, 24 fps — реклама в стила на автомобилните (Tesla): студио,
светлинната лента се пали, колата излита, изхвърчава през вратата на хангара,
лети над морето по залез, минава покрай камерата, пресича слънцето. Накрая —
логото, „RP FORGE“, rpforge.co. Без AI видео и без чужди модели: всичко е
three.js, рендерирано кадър по кадър през същия `frames.js`.

```bash
npm install                                  # playwright + three
./render-flight.sh promo/rpforge-flight.mp4      # финал (~2–3 ч на 4 ядра без GPU)
./render-flight.sh /tmp/preview.mp4 2            # бърз преглед на движението (~30 мин)
node frames.js scenes/flight.html kadar.png --still 22.4 --query samples=4
node frames.js scenes/flight.html t.png --still 2 --query debug=1   # осветен модел, изгледи 0–4
```

- **Кадърът е средно от 8–10 под-кадъра** (`flight/post.js`): всеки е в свой
  момент от 180° затвор, в своя точка от блендата на обектива и със свое
  отместване под пиксела — истинско размазване от движение, дълбочина на
  рязкост и anti-aliasing. После „проявяване“: bloom, лек анаморфен отблясък,
  ACES, грейд, зърно.
- **Колата е моделирана в код** (`flight/hull.js`): signed-distance модел
  (фюзелаж + две странични гондоли с по два вентилатора, заоблен преход,
  отрязана опашка), полигонизиран с marching cubes. Светлинните ленти, шевовете,
  долната облицовка и значката на капака са маски в шейдъра (`flight/car.js`).
- **Физика** (`flight/util.js`): тягата на всеки вентилатор е по a − g +
  съпротивление, затова колата се накланя и навежда точно колкото трябва за
  ускорението си — както дрон. Излитането е затворен контур с лек overshoot;
  камерите следват с пружина, която гони и скоростта (оператор, не „въже“).
- **Морето** (`flight/ocean.js`): 24 вълни с ω² = gk, филтрирани спрямо
  пиксела (далечната вода става широката слънчева пътека), Fresnel, отражение
  на небето и на колата, следа от въздушната струя, пръски.
  **Небето** (`flight/sky.js`) се пече веднъж в cube map; за 300 mm кадъра се
  рисува на пиксел.
- **Звук** (`film-audio.js`, през `sfx.js`): синтезиран — пад акорди,
  пулс, запалване, вентилатори, врата, Doppler при прелитането, изчислен от
  реалното разстояние и скорост в сцената, Freeverb, мастеринг към ~−15 LUFS.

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

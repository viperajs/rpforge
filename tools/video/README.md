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

`scenes/pitch.html` — 16 s, **с глас зад кадър**: какво продаваме и защо.
„Stop writing Lua by hand“ → описание → файловете → ESX/QBCore/Qbox →
„failed builds are free“ → „I built this so your server's best ideas never wait
on a developer“ → No subscription, rpforge.co. Изход: `promo/rpforge-pitch.mp4`.

`scenes/hud.html` — 16 s, с глас: ESX HUD-ът от
`promo/nui-demos/esx-hud-components.webp`. Всеки компонент (player card,
статус шестоъгълници и ленти, компас, скоростомер, нотификации) е пресъздаден
като вектор в собствения си размер и увеличен — остава остър на 1080 и се
движи (парите броят, пръстените се пълнят, стрелката мери). Финалът показва
истинския screenshot. Изход: `promo/rpforge-esx-hud.mp4`.

Общите помощници (easing, детерминиран шум) са в `scenes/lib.js`.

## Глас зад кадър (`voice.py`)

```bash
tools/video/setup.sh --voice      # Kokoro TTS модел (~350 MB, bin/kokoro/) + pip пакетите
```

Сцена с `window.VO = { voice, speed, lines: [{ t, d, say }] }` получава глас:
`frames.js` вика `voice.py` (Kokoro — отворен модел, Apache-2.0, офлайн),
слага всеки ред на `t`, снишава SFX/музиката под гласа (sidechain) и
нормализира до -14 LUFS. `d` е измерената дължина на реда — надписите и
срязванията са синхронизирани по нея, затова ред, който излезе по-дълъг от
слота си, спира рендера вместо да се застъпи. `say` е текстът за модела:
„ESX“ се чете като една сричка, затова се пише „E S X“.

Защо Kokoro: платеният TTS от `promo/HOW-TO-ADD-SOUND.md` не е достъпен от
тук, а Edge гласовете и HuggingFace са блокирани от мрежовата политика;
моделът на Kokoro е GitHub release.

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

- `build.sh` клиповете излизат тихи. Сцените на `frames.js` имат синтезиран
  саундтрак (`sfx.js`, вкл. акорди и бас), а `pitch.html` — и глас.
- `bin/ffmpeg` е в `.gitignore` (80 MB). Пускай `setup.sh` при нов контейнер.

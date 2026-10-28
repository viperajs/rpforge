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

`scenes/gta6-ready.html` — 15 s, 60 fps, TikTok, **с глас и субтитри**.
„GTA 6 hype is everywhere. Is your FiveM server ready for new players?…“
Кука: „GTA 6 / HYPE / IS HERE“ се чете още от кадър 0 (HYPE и IS HERE чакат
като незапалени неонови тръби и светват на думата си), под тях трепти
server status панел. Панелът става героят на въпроса, редът „Police job —
missing“ се превръща в prompt полето, кодът се стриймва, framework значките
светват, VALIDATED, ресурсът се сгъва в папка, която пада в сървърен шкаф;
панелът се връща зелен. Край: марката, RPForge, rpforge.co, X @RPForge1.

## Глас и субтитри (`voice.py`)

```bash
tools/video/setup.sh --voice                                  # веднъж: локален TTS, ~350 MB
python3 tools/video/voice.py tools/video/scenes/gta6-ready.vo.json
node tools/video/frames.js tools/video/scenes/gta6-ready.html promo/shorts-v3/gta6-ready-short.mp4
```

- Гласът е **Kokoro-82M**, пуснат локално (ONNX, без платена услуга, без
  ключ). Гласът по подразбиране е `af_heart` — най-високо оценения в модела;
  смени го с `"voice"` в `.vo.json` (`am_michael`, `bm_george`…).
- Репликите и кога започва всяка са в `<сцена>.vo.json`. `voice.py` пише
  `bin/vo/<сцена>.wav` и `scenes/<сцена>.vo.js` (commit-нат) — кога се
  чува всяка дума. Сцената чете тези времена за субтитрите и за големите
  моменти, така че нова реплика мести и картината.
- Времената са истински, не пропорция от броя букви: `setup.sh --voice`
  изважда като изход продължителността на всяка фонема, която моделът така
  или иначе изчислява (`/encoder/Gather` в графа) и иначе изхвърля.
- `frames.js` смесва гласа над ефектите и музиката (sidechain — музиката
  се снишава, докато се говори) и нормализира целия микс на −14 LUFS,
  true peak −1.5 dB. `node frames.js <сцена> out.wav --audio` прави само
  звука — за слушане и мерене без 15 минути кадри.
- Музиката също е синтезирана в `sfx.js` (pad, bass, pluck + ритъма) — без
  семпли, без copyright claim.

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

- Сцените без `window.SFX` излизат тихи. Слагай музика при качване —
  библиотеката на YouTube избягва copyright claim-ове.
- Рендърът на 60 fps е бавен (~0.7 s на кадър — CSS филтрите, glitch-ът и
  canvas градът): 15 s видео отнема ~10 минути.
- `bin/ffmpeg` е в `.gitignore` (80 MB). Пускай `setup.sh` при нов контейнер.

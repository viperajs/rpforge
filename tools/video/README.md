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

## Глас зад кадър (`voice.py`)

Сцена с `window.VOICE` излиза с разказвач. `frames.js` пуска `voice.py`, който
чете редовете с **Kokoro-82M** — отворен модел (Apache 2.0), върви локално на
CPU, без API ключ и без кредити, еднакво при всяко пускане:

```js
window.VOICE = {
  voice: 'af_heart', speed: 1.0, bed: 0.5,   // bed = сила на музиката/ефектите
  lines: [
    { t: 3.85, text: 'Open ScriptForge and describe your idea.' },
    { t: 17.75, text: 'For ESX, QBCore or Qbox.', say: 'For E S X, QBCore or Qbox.' },
    { t: 33.05, caption: false, text: 'rpforge.co', say: 'R P Forge dot co.' },
  ],
};
```

- `t` — кога започва първата сричка. `say` — какво да прочете, когато
  изписването се чете грешно (ESX, rpforge.co); надписът остава `text`.
  Пунктуацията на `say` трябва да съвпада с тази на `text` — паузите при
  запетаите и точките връзват думите на надписа със звука.
- **Гласът задава темпото.** Ред, който не свършва до следващия, спира рендера
  с точната разлика в секунди. Удължи сцената, не забързвай речта.
- Времената на думите стигат до сцената като `window.VOICE_TIMING` преди първия
  кадър — за надписите и за всичко, което трябва да светне точно на думата
  (`W()` в `scenes/chat.html`). Kokoro не дава времена на думите; `voice.py` ги
  оценява от паузите в звука и дължината на думите.
- Музиката и ефектите се свалят под гласа (sidechain), а сборът е нормализиран
  до -14 LUFS — нивото, до което YouTube сваля всичко по-силно.
- Всеки ред се кешира в `bin/voice-cache/`, така че `--still` е бърз.
- Друг глас: `python3 tools/video/voice.py --list-voices`. `af_heart` е
  единственият с оценка A в таблицата на Kokoro; най-добрите мъжки
  (`am_michael`, `am_fenrir`, `am_puck`) са C+.
- Само звука, за бърза проверка на времената:
  `node tools/video/frames.js scenes/chat.html out.m4a --audio-only`.

`window.SFX` има и `{ k: 'pad', t, end, bpm, chords }` — синтезирани акорди
под гласа (по един на такт), и `g` за сила на всеки сигнал.

`scenes/chat.html` — 36.5 s, ScriptForge чатът, с глас и надписи: описваш
идея → безплатен план → промяна → Build → файловете → Download .zip / Deploy
to Server → „провален build = 0 кредита“ → rpforge.co.

`scenes/chat-short.html` — 14.8 s версия на същото (`promo/rpforge-chat-short.mp4`),
глас на 1.1x. Кукичката е за първата секунда: гласът почва на кадър 0, а кадър 0
вече има балона с изречението в центъра и „ONE“, което се стоварва върху лъчи —
нищо не изплува. На „a full FiveM script“ балонът се пръсва на осемте файла.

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

- **Музиката е синтезирана** (`sfx.js`), не истинска песен. За по-богат звук
  сложи музика при качване — библиотеката на YouTube избягва copyright
  claim-ове.
- Гласът е само английски — Kokoro няма български.
- `bin/` е в `.gitignore`: ffmpeg (80 MB) и моделът на гласа (~350 MB).
  Пускай `setup.sh` при нов контейнер.

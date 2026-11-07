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

## Обирът с робота (`scenes/heist-bot*.html`, `heist-bot/`)

Робот-обирджия (шапка, маска на очите, екран вместо лице) разказва над
истинските записи от сървъра (`promo/footage/heist/`). Устата му следва гласа:
`data.py` мери силата и „яркостта“ на гласа за всеки кадър. Роботът е общ за
двата клипа: `scenes/heist-robot.js` (`Robot.mount`, `Robot.render(t, хореография)`).

| Клип | Сцена | Звук | Изход |
|---|---|---|---|
| 15 s | `scenes/heist-bot.html` | `heist-bot/audio/` | `promo/rpforge-heist-bot.mp4` |
| 30 s | `scenes/heist-bot-30.html` | `heist-bot/audio-30/` | `promo/rpforge-heist-bot-30s.mp4` |

```bash
tools/video/heist-bot/build.sh 15     # или 30: кадри от записите, данни, звук, mp4
```

**15 s** е бързият: четирите етапа мигат по ~0.7 s. **30 s** показва, че
скриптът наистина работи: всеки етап (шперц, термит, чантата, клавиатурата)
върви в записа, докато самата игра не го затвори, и „✓ CLEARED“ пада на
кадъра, в който го затваря (проверено кадър по кадър). Без макети. Ускореното
пише „▶▶ 1.6× SPEED“, прескоченото — „⏭ +13 s LATER“; правилата на екрана са
текстът на самите мини-игри. Плащането е от нотификацията на играта („Handed
off 3 bag(s) for $13500“) и касата в HUD-а ($5,000 → $18,500).

| Файл | Какво е |
|---|---|
| `<audio>/music.mp3` | ElevenLabs Music v2.5. 15 s: удари 5.10, 8.30, 8.90, 12.40, 13.70. 30 s: 127.7 BPM, фрази 7.49 / 15.01 / 22.52 / 30.04 и половинки 11.25 / 18.77 / 26.28 — всеки етап е точно половин фраза |
| `audio/sfx_*.mp3` | ElevenLabs Sound Effects: ключалка, термит, каса (ползват ги и двата клипа) |
| `<audio>/vo_dry.wav` | гласът, Kokoro `am_fenrir` (локален модел); всяка реплика ляга на удар |
| `<audio>/vo_lines.json` | репликите и думите с времената им; надписите тръгват от тях |
| `<audio>/mix.json` | звукът на клипа за `mix.py`: сила на музиката, синтезираните звуци, семплите |
| `tts/lines*.json` | текстът, гласът и кога започва всяка реплика (`starts`) |

**Гласът не е ElevenLabs.** На 2026-11-07 ElevenLabs отказа говора за акаунта
(„Free Tier access has been disabled… unusual activity“); музиката и звуците
минаха. Смяна на гласа: нов `<audio>/vo_dry.wav` (24 kHz моно) с репликите в
същите моменти (`starts` в `tts/lines*.json`), после `build.sh`. Нов текст:
`tts/lines*.json` и `tts/voice.py <модели> <lines.json> <audio>` (как се
инсталира Kokoro пише в началото му).

Рендерът минава с `--jpeg`: при 1920x1080 PNG кодирането на screenshot-а е
~850 ms на кадър, JPEG q95 ~100 ms — 900 кадъра за ~3 минути вместо ~15.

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

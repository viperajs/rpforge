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

`scenes/whatsnew.html` — 15 s, „What's new“ (ноември 2026): герой, който говори.
Безплатният Script Checker (двете грешки на екрана са точно това, което
`script_checker.check()` връща за показания код), по-силните job скриптове,
2 427 автоматични теста и Black Friday (датите и бонусите са от
`backend/pricing.py`). Изход: `promo/rpforge-whats-new.mp4`.

`scenes/backdoor.html` — 15 s, „Is your FiveM script hiding a backdoor?“: същият
герой, с лупа. Седем ресурса се сканират, два светват в червено, после
Script Checker-ът с трите нови проверки, новите build правила (белезници,
затвор, глоби, съживяване…) и накрая rpforge.co. Изход:
`promo/rpforge-backdoor-check.mp4`. Твърденията са от
`docs/script-pack-study.md` (клон `feature/script-pack-study`); на екрана няма
име на ресурс от пакета, нито id или текст на правило. **Не се публикува,
преди тези правила да са на сайта.**

`scenes/redesign.html` — 15 s, „A brand new look“ (редизайнът от ноември 2026):
телефон, който скролира истинския сайт. Всичко на екраните е заснето от локално
пуснат `main` (началната страница на 390 px в плочки `redesign/t00–t11.jpg`,
24 кадъра от нейния build replay, 36 кадъра от клипа в hero-то, чатът на
1440 px със страничния панел — от `manual_run_fake_chat_server.py`); плаващите
картички са картинките от `frontend-react/public/showcase/`. Нищо не е
прерисувано на ръка — при промяна в дизайна се заснема отново. Изход:
`promo/rpforge-new-look.mp4`.

`scenes/blackfriday.html` — 15 s, „Black Friday is coming“: 27–30 ноември,
Starter 10 +2 и Builder 50 +10 на същата цена, месечните планове пренасят 100%
от неизползваните кредити през първите 3 месеца (иначе 50%). Всяко число е от
`backend/pricing.py` (`BLACK_FRIDAY_*`, `CREDIT_PACKS`, `SUBSCRIPTION_PLAN`);
картите `blackfriday/*.png` са истинските карти от Pricing, заснети на 390 px
от локално пуснат `main` с `BLACK_FRIDAY_ENABLED=1` и по-ранно начало —
без брояча, който брои от това начало. Изход: `promo/rpforge-black-friday.mp4`.

Общите помощници (easing, детерминиран шум) са в `scenes/lib.js`. Общото за
сцените с героя — входовете на думите, устата и очите, балончетата, частиците
— е в `scenes/kit.js`; сцената държи само SVG-то на героя, къде стои, какво
правят ръцете му и текста на балончетата.

### Глас, музика, motion blur

- **Глас.** `node tools/video/voice.js tools/video/scenes/whatsnew` реже един
  запис (`take.mp3` + `take.json` — времената на всяка буква от
  text-to-speech API-то) по `cut.json`: кое изречение от записа на коя секунда
  от видеото отива и с какво темпо. Пише `vo.wav` и `vo.js` (`window.VO`:
  време на всяка дума и буква + сила на звука). Сцената чете всичко от там —
  срезовете, думите в балончето и формата на устата (по буквата, която се
  произнася) — така че след промяна в `cut.json` нищо не се наглася на ръка.
  Записът е от ElevenLabs (гласът и настройките са в `cut.json`); нов запис =
  нови `take.mp3` и `take.json`.
- **Сигнали в `window.SFX`.** `{ k: 'voice', src, gain }` добавя гласа, а
  всичко останало се снишава под него; `{ k: 'music', bpm, chords, parts }` е
  цяла музикална основа (kick, clap, hats, бас, арпеджо, pad), пак само
  математика; `{ k: 'mix', fx }` е нивото на еднократните сигнали под гласа.
  Сцените без тези три звучат както преди, байт по байт.
- **Motion blur.** `SCENE.blur = N` (или `--blur N`): всеки кадър е средното
  на N рендера, разпределени в половината от времето му (180° затвор). N = 8
  прави рендера 8 пъти по-бавен (≈ 15 мин за 15 s).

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

- **Без звук при `build.sh`.** Клиповете от карти и записи излизат тихи.
  Слагай музика при качване — библиотеката на YouTube избягва copyright
  claim-ове. Сцените на `frames.js` имат звук от `window.SFX`.
- `bin/ffmpeg` е в `.gitignore` (80 MB). Пускай `setup.sh` при нов контейнер.

# Storyboard — RP Forge, 15 s

## Concept

Three directions were weighed:

1. **The orange block** (picked). The composer's orange send button is the one object in the film. It swallows
   the sentence, opens into the plan card's header, becomes the highlight in the file tree, hops down the
   checks turning each one green, and finally turns into the orange of the anvil mark. It's the brand's own
   accent doing the product's own work, and it gives every handoff a fixed point.
2. *Console red to green*: open on a wall of FiveM errors and clean them up. Rejected: `scenes/promo.html`
   already does that, and it sells fear, not the product.
3. *Words become files*: the prompt's words fly apart and land as file names. Rejected as the spine, because
   the words don't map honestly onto files. A small trace of it survives in moment 1.

**Three signature moments** (no effect names):

- **The sentence goes into the button.** The whole prompt pours into the send button, and the button answers on
  the downbeat.
- **Nine files fall out of one bar.** The resource drops out of the Generate button one file at a time, on
  the 16ths.
- **The last check becomes the anvil.** The block that turned five checks green lands centre-frame as the mark.

## Grid

128.57 BPM = **28 frames a beat** at 60 fps, a bar = 112 frames. Every cut and hit is on a whole frame
(`timing.js` is the one source; `timing.json` is written from it).

## Table

| Frames (s) | On screen | Purpose | Audio cue | Exit | Carries over |
|---|---|---|---|---|---|
| 0–224 (0.00–3.73) | **Frame 0 is finished:** "Describe the script." in big type, the ScriptForge composer with QBCore picked, RPForge 2.0, Plan on, and the prompt already started. The prompt types itself out (the real benchmark description). From 120 the camera pushes in on the send button "Plan · free". 196–224: the text pours into the button, which squashes. | Hook + the input: a plain sentence on a real framework. | Pad + plucked arp, no drums. Soft key ticks under the typing. Send click on 224. | The button pops on 224. | The **orange button** (screen rect at 224). |
| 224–392 (3.73–6.53) | The button stretches into the plan card's header. The card opens: "PLAN · Free · edit it or generate it", a short summary, then Files / Events / Config options / Dependencies line by line. "Plan it. Free." comes in on the left. 364–392: "Generate · 8 credits" gets pressed. | Plans cost nothing; you see the design before paying. | Kick + bass come in on 224. Whoosh on 224. Click on 392. | The Generate button pops on 392. | The **Generate button** (orange). |
| 392–476 (6.53–7.93) | The Generate button turns into the highlight bar of a file tree headed `qb-fishingjob/`. Nine files drop out of it every 6 frames; a big "9 files" counter and "1,148 lines" count up. "Get every file." | The whole resource, not a snippet. | Whoosh on 392. Nine rising blips. Hats come in. | The highlight slides onto `server/main.lua`. | The **highlight bar**. |
| 476–560 (7.93–9.33) | Macro on the code: the real sell callback from `server/main.lua` scrolls in under a slow tilted camera; "Get every file." stays on. | Proof it's real code, written for qb-core. | Whoosh on 476. Claps on 2 and 4. | The code panel drops back and dims. | The highlight shrinks to a **square**. |
| 560–728 (9.33–12.13) | "Automated checks" panel. The orange square hops down the five stages (Static validation, Lua 5.4 compile, Security rules · 8 handlers, NUI wiring, Manifest & framework); every landing turns that row's pill "passed" green (588, 602, 616, 630, 644). On 672 "No issues found" stamps in. "Checked before you get it." | Checked before you get it, with the real report. | Whoosh on 560. Five ticks, one chime on 672. Riser 672–728. | The panel falls away; the square flies to the centre. | The **square**. |
| 728–900 (12.13–15.00) | The square opens into the RP Forge mark on the downbeat; "RP Forge" unmasks out of it; "rpforge.co" on 742; "Verify your email, get 1 free credit" on 756. The lockup keeps moving slightly to the end. | Name, URL, the one free offer. | Impact + chord on 728; the music rings out. | End card (last frame = brand still). | — |

**Sound off:** the headline words alone say *Describe the script → Plan it. Free. → Get every file. → Checked
before you get it. → RP Forge · rpforge.co*.

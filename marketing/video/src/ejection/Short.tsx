/**
 * The ejection short: five calm scenes on how a fighter pilot escapes a
 * falling jet, then the pivot to RPForge on the last sentence of the same
 * voiceover. Every time comes from src/ejection/timing.ts (the take's words).
 */
import { useEffect, useState } from 'react';
import { AbsoluteFill, Audio, continueRender, delayRender, Sequence, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { C } from '../brand';
import { fontsReady } from '../fonts';
import { Brand } from '../kit/Brand';
import { Captions } from '../kit/Captions';
import { useLayout } from '../kit/layout';
import { prog } from '../kit/motion';
import { Canopy } from './scenes/Canopy';
import { Cockpit } from './scenes/Cockpit';
import { Descent, WIPE, wipeMask } from './scenes/Descent';
import { Diagram } from './scenes/Diagram';
import { Hook } from './scenes/Hook';
import { CAPTIONS, CAPTION_TIMES, CUE, CUT, DURATION, VO_FILE, WORDS } from './timing';

/** What the end card's prompt types. */
export const PROMPT = 'police MDT for QBCore';
const SFX = (name: string) => staticFile(`ejection/sfx/${name}.wav`);

export const Short: React.FC = () => {
  const frame = useCurrentFrame(), { fps } = useVideoConfig(), L = useLayout();
  const t = frame / fps;
  // Captions and the hook's title measure their text to fit one line, so they wait for the fonts.
  const [handle] = useState(() => delayRender('fonts'));
  const [fonts, setFonts] = useState(false);
  useEffect(() => { fontsReady.then(() => { setFonts(true); continueRender(handle); }); }, [handle]);
  const at = (s: number) => Math.round(s * fps);
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      {t < CUT.cockpit && <Hook t={t} />}
      {t >= CUT.cockpit && t < CUT.canopy && <Cockpit t={t} />}
      {t >= CUT.canopy && t < CUT.diagram && <Canopy t={t} />}
      {t >= CUT.diagram && t < CUT.descent && <Diagram t={t} />}
      {t >= WIPE.from && (
        <Brand t={t} prompt={PROMPT} at={{ logo: CUE.logo, card: CUE.card, typeFrom: CUE.typeFrom, typeTo: CUE.typeTo, ready: CUE.ready, end: DURATION }} />
      )}
      {t >= CUT.descent && t < WIPE.to && (
        <AbsoluteFill style={t > WIPE.from ? { maskImage: wipeMask(t, L.H), WebkitMaskImage: wipeMask(t, L.H) } : undefined}><Descent t={t} /></AbsoluteFill>
      )}
      {fonts && <Captions t={t} words={WORDS} groups={CAPTIONS} times={CAPTION_TIMES} />}

      {/* sound: the voice (≈ -14 LUFS, scripts/lib/cut.mjs); the cockpit's alarm pulse until the canopy goes,
          a soft wind under everything; a sharp bang on "blows", the rocket's roar on "fires", a fabric snap
          for each chute, one low hit on the logo */}
      <Audio src={staticFile(VO_FILE)} volume={1} />
      <Sequence from={0} durationInFrames={at(CUE.bang + 0.3)}>
        <Audio src={SFX('alarm')} volume={f => 0.16 * (1 - 0.35 * prog(f / fps, CUT.cockpit - 0.1, CUT.cockpit + 0.2)) * (1 - prog(f / fps, CUE.bang - 0.05, CUE.bang + 0.2))} />
      </Sequence>
      <Sequence from={0} durationInFrames={at(CUT.brand + 0.15)}>
        <Audio src={SFX('wind')} volume={f => {
          const s = f / fps;
          return (0.1 + 0.16 * prog(s, CUE.bang, CUE.bang + 0.3) - 0.1 * prog(s, CUE.mainOpen, CUE.mainOpen + 0.8)) * prog(s, 0, 0.4) * (1 - prog(s, CUT.brand - 0.35, CUT.brand + 0.1));
        }} />
      </Sequence>
      <Sequence from={at(CUE.bang)} durationInFrames={at(1.2)}><Audio src={SFX('bang')} volume={0.5} /></Sequence>
      <Sequence from={at(CUE.ignite)} durationInFrames={at(2.2)}><Audio src={SFX('rocket')} volume={0.42} /></Sequence>
      <Sequence from={at(CUE.drogue)} durationInFrames={at(0.8)}><Audio src={SFX('snap')} volume={0.34} /></Sequence>
      <Sequence from={at(CUE.mainOpen)} durationInFrames={at(1.2)}><Audio src={SFX('snap-big')} volume={0.42} /></Sequence>
      <Sequence from={at(CUE.logo)} durationInFrames={at(1.8)}><Audio src={SFX('low-hit')} volume={0.4} /></Sequence>
    </AbsoluteFill>
  );
};

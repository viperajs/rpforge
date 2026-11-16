/**
 * The submarine short: five calm scenes on how sailors escape a sinking
 * submarine, then the pivot to RPForge on the last sentence of the same
 * voiceover. Every time comes from src/submarine/timing.ts (the take's words).
 */
import { useEffect, useState } from 'react';
import { AbsoluteFill, Audio, continueRender, delayRender, Sequence, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { C } from '../brand';
import { fontsReady } from '../fonts';
import { Brand } from '../kit/Brand';
import { Captions } from '../kit/Captions';
import { ChipRow } from '../kit/Chip';
import { useLayout } from '../kit/layout';
import { prog } from '../kit/motion';
import { Ascent, WIPE, wipeMask } from './scenes/Ascent';
import { Chamber, chamberChips } from './scenes/Chamber';
import { Hook } from './scenes/Hook';
import { CAPTIONS, CAPTION_TIMES, CUE, CUT, DURATION, VO_FILE, WORDS } from './timing';

/** What the end card's prompt types. */
export const PROMPT = 'police MDT for QBCore';
const SFX = (name: string) => staticFile(`submarine/sfx/${name}.wav`);

export const Short: React.FC = () => {
  const frame = useCurrentFrame(), { fps } = useVideoConfig(), L = useLayout();
  const t = frame / fps;
  // Captions and the hook's title measure their text to fit one line, so they wait for the fonts.
  const [handle] = useState(() => delayRender('fonts'));
  const [fonts, setFonts] = useState(false);
  useEffect(() => { fontsReady.then(() => { setFonts(true); continueRender(handle); }); }, [handle]);
  const at = (s: number) => Math.round(s * fps);
  const hud = chamberChips(t);
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      {t < CUT.chamber && <Hook t={t} />}
      {t >= CUT.chamber && t < CUT.water && <Chamber t={t} />}
      {t >= WIPE.from && (
        <Brand t={t} prompt={PROMPT} at={{ logo: CUE.logo, card: CUE.card, typeFrom: CUE.typeFrom, typeTo: CUE.typeTo, ready: CUE.ready, end: DURATION }} />
      )}
      {t >= CUT.water && t < WIPE.to && (
        <AbsoluteFill style={t > WIPE.from ? { maskImage: wipeMask(t, L.H), WebkitMaskImage: wipeMask(t, L.H) } : undefined}><Ascent t={t} /></AbsoluteFill>
      )}
      <ChipRow chips={hud.chips} show={hud.show} />
      {fonts && <Captions t={t} words={WORDS} groups={CAPTIONS} times={CAPTION_TIMES} />}

      {/* sound: the voice (≈ -14 LUFS, scripts/lib/cut.mjs); a low underwater hum and the alarm's pulse
          under it; air hiss on the inflate, water rush on the flood, the wheel's ratchet and a metal
          clunk on the hatch, a whoosh on the ascent; one low hit on the logo */}
      <Audio src={staticFile(VO_FILE)} volume={1} />
      <Sequence from={0} durationInFrames={at(CUT.brand + 0.15)}>
        <Audio src={SFX('hum')} volume={f => 0.3 * prog(f / fps, 0, 0.35) * (1 - prog(f / fps, CUT.brand - 0.35, CUT.brand + 0.1))} />
      </Sequence>
      <Sequence from={0} durationInFrames={at(CUE.green + 0.6)}>
        <Audio src={SFX('alarm')} volume={f => 0.17 * (1 - 0.45 * prog(f / fps, CUT.chamber - 0.1, CUT.chamber + 0.3)) * (1 - prog(f / fps, CUE.green - 0.15, CUE.green + 0.5))} />
      </Sequence>
      <Sequence from={at(CUE.plugged - 0.1)} durationInFrames={at(0.6)}><Audio src={SFX('click')} volume={0.45} /></Sequence>
      <Sequence from={at(CUE.fillFrom - 0.06)} durationInFrames={at(1.8)}><Audio src={SFX('hiss')} volume={0.3} /></Sequence>
      <Sequence from={at(CUE.floodFrom - 0.08)} durationInFrames={at(3.4)}><Audio src={SFX('rush')} volume={0.32} /></Sequence>
      <Sequence from={at(CUE.spinFrom)} durationInFrames={Math.max(1, at(CUE.open - CUE.spinFrom + 0.04))}><Audio src={SFX('ratchet')} volume={0.28} /></Sequence>
      <Sequence from={at(CUE.open)} durationInFrames={at(1.4)}><Audio src={SFX('clunk')} volume={0.5} /></Sequence>
      <Sequence from={at(CUT.water - 0.05)} durationInFrames={at(2.2)}><Audio src={SFX('whoosh')} volume={0.34} /></Sequence>
      <Sequence from={at(CUE.logo)} durationInFrames={at(1.8)}><Audio src={SFX('low-hit')} volume={0.4} /></Sequence>
    </AbsoluteFill>
  );
};

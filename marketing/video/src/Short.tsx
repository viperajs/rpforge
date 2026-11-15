/**
 * The forge short: four calm scenes on how a sword is forged, then the pivot
 * to RPForge on the last sentence. Every time comes from src/timing.ts.
 */
import { useEffect, useState } from 'react';
import { AbsoluteFill, Audio, continueRender, delayRender, Sequence, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { C } from './brand';
import { fontsReady } from './fonts';
import { useLayout } from './layout';
import { CUT, STRIKES, VO_FILE, ws } from './timing';
import { Captions } from './ui/Captions';
import { Forge } from './scenes/Forge';
import { Anvil } from './scenes/Anvil';
import { Diagram } from './scenes/Diagram';
import { Quench, WIPE_END, wipeClip } from './scenes/Quench';
import { Brand } from './scenes/Brand';
import { prog } from './art/primitives';

export const Short: React.FC = () => {
  const frame = useCurrentFrame(), { fps } = useVideoConfig(), L = useLayout();
  const t = frame / fps;
  // Captions measure their text to fit one line, so they wait for the fonts.
  const [handle] = useState(() => delayRender('fonts'));
  const [fonts, setFonts] = useState(false);
  useEffect(() => { fontsReady.then(() => { setFonts(true); continueRender(handle); }); }, [handle]);
  const at = (s: number) => Math.round(s * fps);
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      {t < CUT.anvil && <Forge t={t} />}
      {t >= CUT.anvil && t < CUT.diagram && <Anvil t={t} />}
      {t >= CUT.diagram && t < CUT.quench && <Diagram t={t} />}
      {t >= CUT.brand && <Brand t={t} />}
      {t >= CUT.quench && t < WIPE_END && (
        <AbsoluteFill style={{ clipPath: t > CUT.brand ? wipeClip(t, L) : undefined }}><Quench t={t} /></AbsoluteFill>
      )}
      {fonts && <Captions t={t} />}

      {/* sound: the voice (≈ -14 LUFS, scripts/cut-vo.mjs), the fire well under it, a hit per strike,
          the quench's hiss kept under the words it lands on, one low hit on the logo */}
      <Audio src={staticFile(VO_FILE)} volume={1} />
      <Sequence from={0} durationInFrames={at(CUT.diagram + 0.3)}>
        <Audio src={staticFile('sfx/crackle.wav')} volume={f => 0.45 * prog(f / fps, 0, 0.5) * (1 - prog(f / fps, CUT.diagram - 0.6, CUT.diagram + 0.3))} />
      </Sequence>
      {STRIKES.map((s, i) => (
        <Sequence key={i} from={at(s)} durationInFrames={at(1.3)}>
          <Audio src={staticFile('sfx/hit.wav')} volume={0.5} playbackRate={[1.02, 1, 0.97, 1.03, 0.98, 1.02, 0.95][i]} />
        </Sequence>
      ))}
      <Sequence from={at(ws(32) + 0.04)} durationInFrames={at(2.6)}>
        <Audio src={staticFile('sfx/hiss.wav')} volume={0.28} />
      </Sequence>
      <Sequence from={at(ws(43))} durationInFrames={at(1.8)}>
        <Audio src={staticFile('sfx/low-hit.wav')} volume={0.55} />
      </Sequence>
    </AbsoluteFill>
  );
};

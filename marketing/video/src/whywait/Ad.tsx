/**
 * The "Why wait?" ad: GTA 6 lands on consoles, PC waits — so build your own
 * RP server now. Seven shots cut on a 120 BPM grid (src/whywait/cues.json):
 * the hook, the wait, the turn, the build, the product, the proof, the call
 * to action. Over all of them: grain, scanlines, a vignette and a small HUD
 * frame whose status line follows the story.
 */
import { useEffect, useState } from 'react';
import { AbsoluteFill, Audio, continueRender, delayRender, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { Grain, HudFrame, Scanlines, Slash, Vignette } from './fx/Overlays';
import { Build } from './scenes/Build';
import { Cta } from './scenes/Cta';
import { Hook } from './scenes/Hook';
import { Product } from './scenes/Product';
import { Proof } from './scenes/Proof';
import { Turn } from './scenes/Turn';
import { Wait } from './scenes/Wait';
import { adFontsReady, K } from './theme';
import { CUE, CUT, type Variant } from './timing';

/** The HUD's status line: what the PC is doing at each point of the story. */
function status(t: number): [string, string] {
  if (t < CUE.stamp) return ['PENDING', K.amber];
  if (t < CUT.wait) return ['LOCKED', K.red];
  if (t < CUT.turn) return ['WAITING', K.ice];
  if (t < CUT.build) return ['UNLOCKING', K.amber];
  if (t < CUE.ready) return ['BUILDING', K.orange];
  return ['LIVE', K.ok];
}

export const Ad: React.FC<{ variant: Variant }> = ({ variant }) => {
  const frame = useCurrentFrame(), { fps } = useVideoConfig();
  const t = frame / fps;
  // Headlines are measured to fit their line, so the frame waits for the fonts.
  const [handle] = useState(() => delayRender('fonts'));
  const [fonts, setFonts] = useState(false);
  useEffect(() => { adFontsReady.then(() => { setFonts(true); continueRender(handle); }); }, [handle]);
  if (!fonts) return <AbsoluteFill style={{ background: K.bg }} />;
  const [label, tone] = status(t);
  return (
    <AbsoluteFill style={{ background: K.bg }}>
      <Audio src={staticFile('whywait/audio/track.wav')} />
      {t < CUT.wait && <Hook t={t} variant={variant} />}
      {t >= CUT.wait && t < CUT.turn && <Wait t={t} variant={variant} />}
      {t >= CUT.turn && t < CUT.build && <Turn t={t} />}
      {t >= CUT.build && t < CUT.product && <Build t={t} />}
      {t >= CUT.product && t < CUT.proof && <Product t={t} />}
      {t >= CUT.proof && t < CUT.cta && <Proof t={t} />}
      {t >= CUT.cta && <Cta t={t} />}
      <Slash t={t} at={CUT.build} />
      <Slash t={t} at={CUE.logo} dir={-1} dark />
      <Scanlines />
      <Vignette />
      <Grain frame={frame} />
      <HudFrame t={t} status={label} tone={tone} />
    </AbsoluteFill>
  );
};

// 9.4–12.2 s. "ESX" is struck and re-forged into "QBCore": text only, each in
// the colour the site gives that framework. Above it, the chat composer in
// Convert mode (Composer.tsx): From and To chips, the mode toggle, and the send
// button as it reads before a resource sets its price. The chips are text —
// the real ones also carry the frameworks' marks, left out here on purpose.
import { useId } from 'react';
import { clamp, decay, ease, lerp, seg, spring } from '../lib/math';
import { CheckStamp } from '../components/fx';
import { Icon } from '../components/Icon';
import { Btn, ChatComposer, ComposerLabel, FwChips, ModeToggle, Scaled, StatusPill } from '../components/ui';
import { CONV } from '../layout';
import { C, CARD_X, CARD_Y, F, W } from '../theme';
import { CUE, CUT } from '../timing';

const M = CUE.morph;

export function Convert({ f }: { f: number }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, '');
  if (f < CUT.convert - 3 || f > CUT.end + 4) return null;
  const inT = spring(f - (CUT.convert - 2), 15, 0.55);
  const outT = ease.i(seg(f, CUT.end - 4, CUT.end + 1));

  const slam = spring(f - CUE.word, 12, 0.42);
  const p = ease.io(seg(f, M, M + 13));
  const t = f - M;
  const hit = t >= 0 ? 1 : 0;
  const jump = hit * 46 * Math.exp(-t / 5) * Math.cos(t * 0.55);
  const squash = hit * 0.26 * Math.exp(-t / 2.8) * Math.cos(t * 0.95);
  const done = spring(f - CUE.converted, 12, 0.45);
  const morphing = p > 0.001 && p < 0.999;
  const blurA = Math.min(8 / (1 - p + 1e-4) - 8, 100) * 1.7;
  const blurB = Math.min(8 / (p + 1e-4) - 8, 100) * 1.7;
  const pillIn = spring(f - (M + 3), 12, 0.5);
  const pillOut = seg(f, CUE.converted - 2, CUE.converted + 3);
  const word = (text: string, color: string, blur: number, opacity: number) => (
    <div style={{
      position: 'absolute', left: 0, right: 0, top: 0, textAlign: 'center', color, opacity,
      filter: blur > 0.3 ? `blur(${blur}px)` : undefined,
    }}>
      {text}
    </div>
  );

  return (
    <div style={{
      position: 'absolute', inset: 0, opacity: clamp(inT * 2.5) * (1 - outT),
      transform: `scale(${lerp(0.72, 1, inT) * (1 + outT * 0.35)})`, transformOrigin: '50% 45%',
      filter: outT > 0.02 ? `blur(${outT * 12}px)` : undefined,
    }}>
      <Scaled x={CARD_X} y={CARD_Y} w={400}>
        <ChatComposer>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8, margin: '2px 0 10px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <ComposerLabel>From</ComposerLabel>
              <FwChips value="ESX" glow={1 - p} />
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <ComposerLabel>To</ComposerLabel>
              <FwChips value="QBCore" disabled="ESX" glow={p} />
            </div>
          </div>
          {/* At this width the bar wraps, as it does on a phone: the toggle, then the send button. */}
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginTop: 4 }}>
            <ModeToggle mode="Convert" />
            <Btn sm style={{ opacity: 0.45, boxShadow: 'none', marginLeft: 'auto' }}>Convert to QBCore</Btn>
          </div>
        </ChatComposer>
      </Scaled>

      {/* The word on the anvil of the frame */}
      <svg width={0} height={0} style={{ position: 'absolute' }}>
        <filter id={id}>
          <feColorMatrix in="SourceGraphic" type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 255 -140" />
        </filter>
      </svg>
      <div style={{
        position: 'absolute', left: 0, width: W, top: CONV.word[1] - 150 - jump, height: 300,
        transform: `scale(${lerp(1.7, 1, slam) * (1 + squash * 0.5) * (1 + 0.04 * done * decay(f - CUE.converted, 6))}, ${lerp(1.7, 1, slam) * (1 - squash)})`,
        transformOrigin: '50% 100%', opacity: clamp(slam * 3),
      }}>
        <div style={{
          position: 'absolute', inset: 0, filter: morphing ? `url(#${id})` : undefined,
          fontFamily: F.display, fontWeight: 900, fontSize: 216, lineHeight: '300px', letterSpacing: '-0.035em',
          textShadow: morphing ? undefined : `0 0 70px ${p > 0.5 ? 'rgba(52,211,153,0.55)' : 'rgba(96,165,250,0.55)'}`,
        }}>
          {p < 0.999 && word('ESX', C.esx, morphing ? blurA : 0, morphing ? (1 - p) ** 0.4 : 1)}
          {p > 0.001 && word('QBCore', C.qbcore, morphing ? blurB : 0, morphing ? p ** 0.4 : 1)}
        </div>
      </div>

      {pillIn > 0 && pillOut < 1 && (
        <div style={{
          position: 'absolute', left: 590, top: 1222, opacity: clamp(pillIn * 2) * (1 - pillOut),
          transform: `scale(${(0.7 + 0.3 * pillIn) * 2.6})`, transformOrigin: '0 50%',
        }}>
          <StatusPill label="Converting…" pulse={0.5 + 0.5 * Math.sin(f * 0.9)} style={{ fontFamily: F.sans }} />
        </div>
      )}
      <CheckStamp f={f} at={CONV.check} start={CUE.converted} r={52} />
    </div>
  );
}

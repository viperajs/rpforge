// The 15-second film. One clock (the frame), five scenes, the mascot over them,
// the captions over everything, and a camera that moves the layers by depth.
import { useEffect, useState } from 'react';
import { AbsoluteFill, Audio, continueRender, delayRender, staticFile, useCurrentFrame } from 'remotion';
import { Captions } from './components/Captions';
import { Mascot } from './components/Mascot';
import { Backdrop, DirBlur, Lens, Sparks, type Burst } from './components/fx';
import { IMPACTS, hammerGhosts, poseAt } from './director';
import { loadFonts } from './fonts';
import { CONV, END, FIX, GEN } from './layout';
import { decay, noise, seg, type Vec } from './lib/math';
import { Convert } from './scenes/Convert';
import { EndCard } from './scenes/EndCard';
import { Fix } from './scenes/Fix';
import { Generate } from './scenes/Generate';
import { Hook } from './scenes/Hook';
import { C, FRAMES, H, SAFE_BOTTOM, SAFE_TOP, W } from './theme';
import { CUE, CUT } from './timing';

const TINTS: [number, string][] = [
  [0, '#ef4444'], [CUT.generate, '#f97316'], [CUT.fix, '#ef4444'], [CUE.hit, '#34d399'],
  [CUT.convert, '#60a5fa'], [CUE.morph + 6, '#34d399'], [CUT.end, '#f97316'], [440, '#ef4444'],
];
function mixHex(a: string, b: string, t: number): string {
  const p = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const [x, y] = [p(a), p(b)];
  return '#' + x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, '0')).join('');
}
function tintAt(f: number): string {
  let i = 0;
  while (i < TINTS.length - 1 && f >= TINTS[i + 1][0]) i++;
  const prev = TINTS[Math.max(0, i - 1)][1];
  return mixHex(prev, TINTS[i][1], seg(f, TINTS[i][0], TINTS[i][0] + 8));
}

// What shakes the camera, and how hard.
const SHAKES: [number, number][] = [
  [0, 9], [CUE.tap, 7], [CUE.slam, 16], [CUE.hit, 26], [CUE.fixed, 8], [CUE.word, 12], [CUE.morph, 22],
  [CUE.converted, 7], [CUT.end, 30],
];
function shakeAt(f: number): Vec {
  let x = 0;
  let y = 0;
  for (const [at, amp] of SHAKES) {
    const t = f - at;
    if (t < 0 || t > 14) continue;
    const k = amp * decay(t, 2.4);
    x += k * noise(f * 1.9, at);
    y += k * noise(f * 2.1, at + 50);
  }
  return [x, y];
}

const BURSTS: Burst[] = [
  { f: CUE.tap, at: [GEN.button[0] + 64, GEN.button[1] + 22], power: 0.75, count: 26 },
  ...IMPACTS.map((i) => ({ f: i.f, at: i.at, power: i.power, count: Math.round(64 * i.power) })),
  { f: CUE.fixed, at: FIX.check, power: 0.6, color: 'green' as const, count: 26, spread: Math.PI * 2, gravity: 0.5 },
  { f: CUE.converted, at: CONV.check, power: 0.6, color: 'green' as const, count: 26, spread: Math.PI * 2, gravity: 0.5 },
  { f: CUE.slam, at: FIX.strip, power: 0.7, color: 'red' as const, count: 30, spread: Math.PI * 2, gravity: 0.6 },
  { f: CUE.morph + 5, at: [CONV.word[0], CONV.word[1] - 40], power: 0.7, color: 'green' as const, count: 36, spread: Math.PI * 2, gravity: 0.4 },
  { f: CUT.end + 1, at: [END.mark[0] + 120, END.mark[1] - 20], power: 0.9, count: 40 },
];
const FLASHES: [number, number, string][] = [
  [CUE.hit, 0.32, '#fff3c4'], [CUE.morph, 0.3, '#d1fae5'], [CUT.end, 0.55, '#ffedd5'], [CUE.slam, 0.22, '#fecaca'], [CUT.generate, 0.12, '#ffedd5'],
];

export type VideoProps = { guides?: boolean; audio?: boolean };

export function Video({ guides = false, audio = false }: VideoProps) {
  const f = useCurrentFrame();
  const [handle] = useState(() => delayRender('fonts'));
  useEffect(() => {
    loadFonts().then(() => continueRender(handle)).catch(() => continueRender(handle));
  }, [handle]);

  const shake = shakeAt(f);
  const drift: Vec = [8 * Math.sin(f * 0.021), 6 * Math.cos(f * 0.017)];
  const cam: Vec = [shake[0] + drift[0], shake[1] + drift[1]];
  const pose = poseAt(f);
  const was = poseAt(f - 1);
  const moved: Vec = [pose.x - was.x, pose.y - was.y];
  const fast = Math.hypot(moved[0], moved[1]) > 34;
  // The hook's entrance starts under the end card, so the loop has no seam.
  const hookFrame = f >= FRAMES - 13 ? f - FRAMES : f;

  let flash = 0;
  let flashColor = '#fff';
  for (const [at, amount, color] of FLASHES) {
    const v = f >= at ? amount * decay(f - at, 1.6) : 0;
    if (v > flash) { flash = v; flashColor = color; }
  }

  return (
    <AbsoluteFill style={{ background: C.bg, overflow: 'hidden' }}>
      <Backdrop f={f} tint={tintAt(f)} cam={cam} />
      <AbsoluteFill style={{ transform: `translate(${cam[0]}px, ${cam[1]}px)` }}>
        <EndCard f={f} />
        <Hook lf={hookFrame} />
        <Generate f={f} />
        <Fix f={f} />
        <Convert f={f} />
      </AbsoluteFill>
      <AbsoluteFill style={{ transform: `translate(${cam[0] * 1.25}px, ${cam[1] * 1.25}px)` }}>
        {/* A leap smears: the whole character blurs along its path above a walking pace. */}
        <DirBlur x={fast ? Math.abs(moved[0]) * 0.17 : 0} y={fast ? Math.abs(moved[1]) * 0.17 : 0}>
          <Mascot pose={pose} ghosts={hammerGhosts(f)} />
        </DirBlur>
        <Sparks f={f} bursts={BURSTS} />
      </AbsoluteFill>
      <Captions f={f} />
      {flash > 0.004 && <AbsoluteFill style={{ background: flashColor, opacity: flash, mixBlendMode: 'screen' }} />}
      <Lens f={f} />
      {guides && (
        <>
          <div style={{ position: 'absolute', left: 0, top: 0, width: W, height: SAFE_TOP, background: 'rgba(255,0,80,0.22)', borderBottom: '2px dashed #f0f' }} />
          <div style={{ position: 'absolute', left: 0, top: SAFE_BOTTOM, width: W, height: H - SAFE_BOTTOM, background: 'rgba(255,0,80,0.22)', borderTop: '2px dashed #f0f' }} />
        </>
      )}
      {audio && <Audio src={staticFile('audio/mix.wav')} />}
    </AbsoluteFill>
  );
}

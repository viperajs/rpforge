import React from 'react';
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT } from '../layout';
import { C, F } from '../theme';
import { Shot, grow, useAppear, usePush } from '../components/Shot';
import { wordStart } from '../components/words';
import type { SceneProps } from '../Video';

const FW: { word: RegExp; label: string; color: string }[] = [
  { word: /^QBCore/, label: 'QBCore', color: C.fw.qbcore },
  { word: /^ESX/, label: 'ESX', color: C.fw.esx },
  { word: /^Qbox/, label: 'Qbox', color: C.fw.qbox },
  { word: /^standalone/, label: 'Standalone', color: C.fw.standalone },
];

/** Showreel 4: the clean result behind, the four framework names bursting
 * out of the centre and settling into a row, then "No account" over the
 * navbar's Script Checker · Free. */
export const Burst: React.FC<SceneProps> = ({ scene, format, shots }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const S = shots.shots;
  const vertical = format === '9x16';
  const appear = useAppear(0, 7);
  const noAt = Math.round(wordStart(scene.text, scene.seconds, /^No$/) * fps);
  const beat = frame < noAt ? 0 : 1;
  const push = usePush(beat === 0 ? 0 : noAt, 14);
  const nav = S.navbar;
  const navSize = nav.size ?? shots.viewport;
  const navBox = vertical ? L.shot : { x: 160, y: 300, w: 1600, h: Math.round(1600 * (navSize.h / navSize.w)) + 10 };
  const rowY = vertical ? L.shot.y + L.shot.h - 60 : L.shot.y + L.shot.h - 20;
  const size = vertical ? 40 : 42;
  const gap = vertical ? 22 : 30;
  // Settle positions: a centred row.
  const widths = FW.map((f) => f.label.length * size * 0.62 + size * 1.5);
  const total = widths.reduce((a, b) => a + b, 0) + gap * (FW.length - 1);
  let x = (L.width - total) / 2;
  const slots = widths.map((w) => { const cx = x + w / 2; x += w + gap; return cx; });

  return (
    <AbsoluteFill>
      {beat === 0 ? (
        <Shot key="clean" file={S.clean.file} imgW={shots.viewport.w} imgH={shots.viewport.h} box={L.shot}
          appear={appear} focus={grow(S.clean.summary, 120, 220)} zoom={push * 0.7} focusPad={1.25} tilt={{ x: 2, y: -4 }} dim={0.25}>
          <div style={{
            position: 'absolute', left: S.clean.summary.x - 18, top: S.clean.summary.y - 10, width: S.clean.summary.w + 36, height: S.clean.summary.h + 20,
            borderRadius: 999, border: `3px solid ${C.ok}`, boxShadow: '0 0 34px rgba(52,211,153,0.7)', opacity: push,
          }} />
        </Shot>
      ) : (
        <Shot key="nav" file={nav.file} imgW={navSize.w} imgH={navSize.h} box={navBox}
          focus={grow(nav.tab, vertical ? 60 : 160, vertical ? 120 : 20)} zoom={push} focusPad={1.15} tilt={{ x: 2, y: 3 }} radius={vertical ? 30 : 22}>
          <div style={{
            position: 'absolute', left: nav.tab.x - 12, top: nav.tab.y - 8, width: nav.tab.w + 24, height: nav.tab.h + 16, borderRadius: 18,
            border: `3px solid ${C.accent}`, boxShadow: '0 0 30px rgba(249,115,22,0.6)', opacity: push,
          }} />
        </Shot>
      )}
      {beat === 0 && FW.map((f, i) => {
        const at = Math.round(wordStart(scene.text, scene.seconds, f.word) * fps);
        if (frame < at) return null;
        const s = spring({ frame: frame - at, fps, durationInFrames: 14, config: { damping: 12, stiffness: 140, mass: 0.8 } });
        const cx = interpolate(s, [0, 1], [L.width / 2, slots[i]]);
        const cy = interpolate(s, [0, 1], [L.height / 2, rowY]);
        return (
          <div key={f.label} style={{
            position: 'absolute', left: cx - widths[i] / 2, top: cy - size, width: widths[i], height: size * 2,
            display: 'flex', alignItems: 'center', justifyContent: 'center', borderRadius: 999,
            border: `3px solid ${f.color}`, color: f.color, background: 'rgba(13,13,19,0.9)',
            fontFamily: F.display, fontWeight: 800, fontSize: size, letterSpacing: '-0.01em',
            boxShadow: `0 0 ${40 * (1 - s) + 18}px ${f.color}, 0 14px 40px rgba(0,0,0,0.5)`,
            transform: `scale(${interpolate(s, [0, 0.6, 1], [0.2, 1.25, 1])}) rotate(${(1 - s) * (i % 2 ? 18 : -18)}deg)`, opacity: Math.min(1, s * 3),
          }}>
            {f.label}
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

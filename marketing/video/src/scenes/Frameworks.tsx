import React from 'react';
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT } from '../layout';
import { C, F } from '../theme';
import { Shot, grow, useAppear, usePush } from '../components/Shot';
import { Chip } from '../components/Chip';
import { wordStart } from '../components/words';
import type { SceneProps } from '../Video';

const FW: { word: RegExp; label: string; color: string }[] = [
  { word: /^QBCore/, label: 'QBCore', color: C.fw.qbcore },
  { word: /^ESX/, label: 'ESX', color: C.fw.esx },
  { word: /^Qbox/, label: 'Qbox', color: C.fw.qbox },
  { word: /^standalone/, label: 'Standalone', color: C.fw.standalone },
];

/** Scene 5: a clean result ("No issues found by these checks.") with the
 * four framework names popping in, then the navbar's Script Checker · Free
 * for "No account", then the page's own "Nothing you paste or upload is
 * stored." for the last sentence. */
export const Frameworks: React.FC<SceneProps> = ({ scene, format, shots }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const S = shots.shots;
  const appear = useAppear(0, 8);
  const noAt = Math.round(wordStart(scene.text, scene.seconds, /^No$/) * fps);
  const yourAt = Math.round(wordStart(scene.text, scene.seconds, /^Your/) * fps);
  const beat = frame < noAt ? 0 : frame < yourAt ? 1 : 2;
  const push = usePush([0, noAt, yourAt][beat], 14);
  const pulse = 0.5 + 0.5 * Math.sin(frame / 4);
  const chipSize = format === '9x16' ? 34 : 36;
  const nav = S.navbar;
  const navSize = nav.size ?? shots.viewport;
  const navBox = format === '9x16'
    ? L.shot
    : { x: 160, y: 300, w: 1600, h: Math.round(1600 * (navSize.h / navSize.w)) + 10 };

  return (
    <AbsoluteFill>
      {beat === 0 && (
        <Shot key="clean" file={S.clean.file} imgW={shots.viewport.w} imgH={shots.viewport.h} box={L.shot}
          appear={appear} focus={grow(S.clean.summary, 120, 220)} zoom={push * 0.7} focusPad={1.25} tilt={{ x: 2, y: -4 }}>
          <div style={{
            position: 'absolute', left: S.clean.summary.x - 18, top: S.clean.summary.y - 10, width: S.clean.summary.w + 36, height: S.clean.summary.h + 20,
            borderRadius: 999, border: `3px solid ${C.ok}`, boxShadow: `0 0 ${24 + pulse * 20}px rgba(52,211,153,0.6)`, opacity: push,
          }} />
        </Shot>
      )}
      {beat === 1 && (
        <Shot key="nav" file={nav.file} imgW={navSize.w} imgH={navSize.h} box={navBox}
          focus={grow(nav.tab, format === '9x16' ? 60 : 160, format === '9x16' ? 120 : 20)} zoom={push} focusPad={1.15} tilt={{ x: 2, y: 3 }} radius={format === '9x16' ? 30 : 22}>
          <div style={{
            position: 'absolute', left: nav.tab.x - 12, top: nav.tab.y - 8, width: nav.tab.w + 24, height: nav.tab.h + 16, borderRadius: 18,
            border: `3px solid ${C.accent}`, boxShadow: '0 0 30px rgba(249,115,22,0.55)', opacity: push,
          }} />
        </Shot>
      )}
      {beat === 2 && (
        <Shot key="stored" file={S.results.file} imgW={shots.viewport.w} imgH={shots.viewport.h} box={L.shot}
          focus={grow(S.results.storedNote, 80, 170)} zoom={push} focusPad={1.15} tilt={{ x: 1.5, y: -3 }}>
          <div style={{
            position: 'absolute', left: S.results.storedNote.x, top: S.results.storedNote.y + S.results.storedNote.h + 2, height: 5, borderRadius: 3,
            width: S.results.storedNote.w * push, background: C.accent, boxShadow: '0 0 16px rgba(249,115,22,0.8)',
          }} />
        </Shot>
      )}
      {beat === 0 && (
        <div style={{ position: 'absolute', left: 0, right: 0, top: L.chipsY, display: 'flex', justifyContent: 'center', gap: 18, flexWrap: 'wrap', padding: '0 60px' }}>
          {FW.map((f) => (
            <Chip key={f.label} at={Math.round(wordStart(scene.text, scene.seconds, f.word) * fps)} color={f.color} size={chipSize}>
              {f.label}
            </Chip>
          ))}
        </div>
      )}
    </AbsoluteFill>
  );
};

import React from 'react';
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT } from '../layout';
import { C } from '../theme';
import { Shot, grow, union, useAppear, usePush } from '../components/Shot';
import { wordStart } from '../components/words';
import type { SceneProps } from '../Video';

/** Showreel 3: the result. A scan beam sweeps the card while it pushes onto
 * the findings; each file:line lights up as the line says "points at the line". */
export const Scan: React.FC<SceneProps> = ({ scene, format, shots }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const r = shots.shots.results;
  const appear = useAppear(0, 7);
  const pointsAt = Math.round(wordStart(scene.text, scene.seconds, /^points/) * fps);
  const push = usePush(6, 16);
  const f = r.findings;
  const focus = f.length >= 2 ? grow(union(f[0].box, f[1].box), 30, 40) : grow(f[0].box, 30, 60);
  const step = Math.max(5, Math.round((scene.audioFrames - pointsAt) / Math.max(1, f.length + 1)));
  const sweep = interpolate(frame, [4, 4 + fps * 0.9], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const beamY = L.shot.y + sweep * L.shot.h;

  return (
    <AbsoluteFill>
      <Shot file={r.file} imgW={shots.viewport.w} imgH={shots.viewport.h} box={L.shot}
        appear={appear} focus={focus} zoom={push} focusPad={1.12} tilt={{ x: 2, y: 4 }} drift={40} progress={frame / scene.durationInFrames}>
        {f.map((fd, i) => {
          const at = pointsAt + i * step;
          const s = spring({ frame: frame - at, fps, durationInFrames: 9, config: { damping: 13, stiffness: 220 } });
          if (frame < at) return null;
          const b = grow(fd.whereBox, 14, 8);
          return (
            <div key={fd.rule} style={{
              position: 'absolute', left: b.x, top: b.y, width: b.w, height: b.h, borderRadius: 14,
              border: `3px solid ${C.accent}`, boxShadow: '0 0 30px rgba(249,115,22,0.6), inset 0 0 30px rgba(249,115,22,0.18)',
              transform: `scale(${interpolate(s, [0, 1], [1.4, 1])})`, opacity: s,
            }} />
          );
        })}
      </Shot>
      {sweep > 0 && sweep < 1 && (
        <div style={{
          position: 'absolute', left: L.shot.x - 20, width: L.shot.w + 40, top: beamY - 3, height: 6, borderRadius: 3,
          background: `linear-gradient(90deg, transparent, ${C.accent}, ${C.text}, ${C.accent}, transparent)`,
          boxShadow: '0 0 40px rgba(249,115,22,0.9), 0 0 120px rgba(249,115,22,0.5)', opacity: 0.95,
        }} />
      )}
    </AbsoluteFill>
  );
};

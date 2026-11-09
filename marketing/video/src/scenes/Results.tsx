import React from 'react';
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT } from '../layout';
import { C } from '../theme';
import { Shot, grow, union, useAppear, usePush } from '../components/Shot';
import { wordStart } from '../components/words';
import type { SceneProps } from '../Video';

/** Scene 3: the result. Push onto the findings, then light each file:line
 * up in turn while the line says "with the file and the line". */
export const Results: React.FC<SceneProps> = ({ scene, format, shots }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const r = shots.shots.results;
  const appear = useAppear(0, 8);
  const showsAt = Math.round(wordStart(scene.text, scene.seconds, /^shows/) * fps);
  const withAt = Math.round(wordStart(scene.text, scene.seconds, /^with/) * fps);
  const push = usePush(showsAt, 18);
  const p = interpolate(frame, [0, scene.durationInFrames], [0, 1]);
  const f = r.findings;
  const focus = f.length >= 2 ? grow(union(f[0].box, f[1].box), 30, 40) : grow(f[0].box, 30, 60);
  const step = Math.max(8, Math.round((scene.audioFrames - withAt) / Math.max(1, f.length)));

  return (
    <AbsoluteFill>
      <Shot file={r.file} imgW={shots.viewport.w} imgH={shots.viewport.h} box={L.shot}
        appear={appear} focus={focus} zoom={push} focusPad={1.12} tilt={{ x: 2, y: 4 }} drift={60} progress={p}>
        {f.map((fd, i) => {
          const at = withAt + i * step;
          const s = spring({ frame: frame - at, fps, durationInFrames: 10, config: { damping: 14, stiffness: 200 } });
          if (frame < at) return null;
          const b = grow(fd.whereBox, 14, 8);
          return (
            <div key={fd.rule} style={{
              position: 'absolute', left: b.x, top: b.y, width: b.w, height: b.h, borderRadius: 14,
              border: `3px solid ${C.accent}`, boxShadow: '0 0 30px rgba(249,115,22,0.55), inset 0 0 30px rgba(249,115,22,0.15)',
              transform: `scale(${interpolate(s, [0, 1], [1.25, 1])})`, opacity: s,
            }} />
          );
        })}
      </Shot>
    </AbsoluteFill>
  );
};

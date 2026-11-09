import React from 'react';
import { AbsoluteFill, Audio, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT } from '../layout';
import { C } from '../theme';
import { Shot, grow, useAppear, usePush } from '../components/Shot';
import { wordStart } from '../components/words';
import type { SceneProps } from '../Video';

/** Scene 2: the broken resource pasted in, then the Check button pressed. */
export const Paste: React.FC<SceneProps> = ({ scene, format, shots, sfx }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const appear = useAppear(0, 8);
  // The click lands on "Checker".
  const clickAt = Math.round(wordStart(scene.text, scene.seconds, /^Checker/) * fps);
  const onButton = frame >= clickAt - 10;
  const push = usePush(clickAt - 10, 14);
  const press = spring({ frame: frame - clickAt, fps, durationInFrames: 14, config: { damping: 14, stiffness: 150 } });
  const p = interpolate(frame, [0, scene.durationInFrames], [0, 1]);
  const cb = shots.shots.checkButton;
  const check = cb.check;
  const ring = grow(check, 60, 50);

  return (
    <AbsoluteFill>
      {!onButton ? (
        <Shot file={shots.shots.pasted.file} imgW={shots.viewport.w} imgH={shots.viewport.h} box={L.shot}
          appear={appear} tilt={{ x: 2.5, y: -4.5 }} drift={140} progress={p} />
      ) : (
        <Shot file={cb.file} imgW={shots.viewport.w} imgH={shots.viewport.h} box={L.shot}
          focus={grow(check, check.w * 0.9, check.h * 1.6)} zoom={push} focusPad={1.05} tilt={{ x: 1.5, y: -3 }}>
          {frame >= clickAt && (
            <>
              <div style={{
                position: 'absolute', left: check.x, top: check.y, width: check.w, height: check.h, borderRadius: 24,
                background: `rgba(255,255,255,${interpolate(press, [0, 1], [0.35, 0])})`,
              }} />
              <div style={{
                position: 'absolute', left: ring.x, top: ring.y, width: ring.w, height: ring.h, borderRadius: 999,
                border: `6px solid ${C.accent}`, opacity: interpolate(press, [0, 1], [0.9, 0]),
                transform: `scale(${interpolate(press, [0, 1], [0.7, 1.35])})`,
                boxShadow: '0 0 40px rgba(249,115,22,0.6)',
              }} />
            </>
          )}
        </Shot>
      )}
      {sfx && <Sequence from={clickAt}><Audio src={staticFile('sfx/click.wav')} volume={0.45} /></Sequence>}
    </AbsoluteFill>
  );
};

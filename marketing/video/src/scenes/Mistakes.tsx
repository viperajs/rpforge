import React from 'react';
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT, type Rect } from '../layout';
import { C, F } from '../theme';
import { Shot, grow, usePush } from '../components/Shot';
import { Chip } from '../components/Chip';
import { wordStart } from '../components/words';
import type { SceneProps } from '../Video';

const Underline: React.FC<{ r: Rect; at: number; color?: string }> = ({ r, at, color = C.accent2 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const s = spring({ frame: frame - at, fps, durationInFrames: 9, config: { damping: 20, stiffness: 180 } });
  if (frame < at) return null;
  return (
    <div style={{
      position: 'absolute', left: r.x, top: r.y + r.h - 6, height: 4, width: r.w * s, borderRadius: 3,
      background: color, boxShadow: `0 0 14px ${color}`,
    }} />
  );
};

/** 'gtav' → 'gta5': cover the word with the textarea's own background and
 * fade the last glyph over, then a green check pops. */
const Morph: React.FC<{ r: Rect; at: number; font: SceneProps['shots']['shots']['pasted']['textareaFont']; scale: number }> = ({ r, at, font, scale }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (frame < at) return null;
  const m = spring({ frame: frame - at, fps, durationInFrames: 12, config: { damping: 18, stiffness: 160 } });
  const check = spring({ frame: frame - at - 8, fps, durationInFrames: 10, config: { damping: 11, stiffness: 220, mass: 0.6 } });
  const fs = font.size * scale;
  const text: React.CSSProperties = {
    position: 'absolute', left: 0, top: 0, height: r.h, lineHeight: `${r.h}px`,
    fontFamily: font.family, fontSize: fs, fontWeight: Number(font.weight) || 400, color: font.color, whiteSpace: 'pre',
  };
  return (
    <div style={{ position: 'absolute', left: r.x, top: r.y, width: r.w + 4, height: r.h }}>
      <div style={{ position: 'absolute', inset: 0, background: font.background }} />
      <div style={text}>gta<span style={{ display: 'inline-block', opacity: 1 - m, transform: `translateY(${m * 14}px)`, position: 'absolute' }}>v</span>
        <span style={{ display: 'inline-block', opacity: m, transform: `translateY(${(1 - m) * -14}px)`, color: C.ok, textShadow: `0 0 10px ${C.ok}` }}>5</span>
      </div>
      {frame >= at + 8 && (
        <div style={{
          position: 'absolute', left: r.w + fs * 0.6, top: (r.h - fs * 1.1) / 2, width: fs * 1.1, height: fs * 1.1, borderRadius: 999,
          background: C.ok, color: '#052e1c', display: 'flex', alignItems: 'center', justifyContent: 'center',
          transform: `scale(${interpolate(check, [0, 1], [0.2, 1])})`, boxShadow: `0 0 18px ${C.ok}`,
        }}>
          <svg viewBox="0 0 24 24" width="70%" height="70%" fill="none" stroke="currentColor" strokeWidth={3.5} strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
        </div>
      )}
    </div>
  );
};

/** Scene 4: three push-zooms onto the three mistakes in the pasted code. */
export const Mistakes: React.FC<SceneProps> = ({ scene, format, shots }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const P = shots.shots.pasted;
  const T = shots.shots.pastedTail;
  const ioAt = Math.round(wordStart(scene.text, scene.seconds, /^io/) * fps);
  const boxAt = Math.round(wordStart(scene.text, scene.seconds, /^A$/) * fps);
  const insteadAt = Math.round(wordStart(scene.text, scene.seconds, /^instead/) * fps);
  const gta5At = Math.round(wordStart(scene.text, scene.seconds, /^'gta5'/) * fps);
  const focusAt = Math.round(wordStart(scene.text, scene.seconds, /^no$/) * fps);
  const beat = frame < ioAt ? 0 : frame < boxAt ? 1 : 2;
  const beatStart = [0, ioAt, boxAt][beat];
  const push = usePush(beatStart, 12);
  const common = { file: P.file, imgW: shots.viewport.w, imgH: shots.viewport.h, box: L.shot, focusPad: 1.2 };
  // Zoom factor the Shot lands on, so the morph's type is set at the same size.
  const base = L.shot.w / shots.viewport.w;
  // The word, with enough of its line around it to read: a steady ~2.5× push on every beat.
  const lineFocus = (r: Rect) => grow(r, 330, 160);
  const zoomOf = (r: Rect) => Math.max(1, Math.min(L.shot.w / (1.2 * lineFocus(r).w * base), (L.shot.h * 0.8) / (lineFocus(r).h * base), 7));
  const scaleOnScreen = base * zoomOf(P.gtav);
  const chipY = L.shot.y + 40;

  return (
    <AbsoluteFill>
      {beat === 0 && (
        <Shot key="a" {...common} focus={lineFocus(P.gtav)} zoom={push} tilt={{ x: 1.5, y: -2.5 }}>
          <Underline r={P.gtav} at={10} />
          <Morph r={P.gtav} at={Math.max(gta5At, 18)} font={P.textareaFont} scale={shots.scale} />
        </Shot>
      )}
      {beat === 1 && (
        <Shot key="b" {...common} file={T.file} focus={lineFocus(T.ioOpen)} zoom={push} tilt={{ x: 1.5, y: 2.5 }}>
          <Underline r={T.ioOpen} at={ioAt + 8} />
        </Shot>
      )}
      {beat === 2 && (
        <Shot key="c" {...common} file={T.file} focus={lineFocus(T.inputTag)} zoom={push} tilt={{ x: 2, y: -2 }}>
          <Underline r={T.inputTag} at={boxAt + 8} />
        </Shot>
      )}
      {beat === 2 && (
        <div style={{ position: 'absolute', left: 0, right: 0, top: chipY, display: 'flex', justifyContent: 'center' }}>
          <Chip at={focusAt} color={C.accent2} mono size={format === '9x16' ? 30 : 32}>no SetNuiFocus</Chip>
        </div>
      )}
      {beat === 0 && insteadAt > 0 && scaleOnScreen > 0 && null}
    </AbsoluteFill>
  );
};

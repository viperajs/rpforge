import {AbsoluteFill, useCurrentFrame} from 'remotion';
import excerpts from '../code/excerpts.json';
import {HLJS_CSS, highlightLines} from '../code/highlight';
import {ramp, sceneOpacity} from '../anim';
import {useLayout} from '../layout';
import {C, F} from '../theme';

type Excerpt = {name: string; language: string; from: number; lines: string[]};

const FILES = (excerpts.files as Excerpt[]).map((f) => ({
  ...f,
  html: highlightLines(f.lines, f.language),
  // Cumulative character offsets, so the stream reveals text at a steady rate.
  starts: f.lines.reduce<number[]>((acc, _l, i) => [...acc, i === 0 ? 0 : acc[i - 1] + f.lines[i - 1].length + 1], []),
  total: f.lines.reduce((n, l) => n + l.length + 1, 0),
}));

const TAB_EVERY = 28;
const TAB_START = 2;
const STREAM_FRAMES = 24;

// 180–330: tabs appear one by one, each file streams in like the site's live
// build view (.chat-files card, github-dark highlighting, real line numbers).
export const CodeScene: React.FC<{duration: number}> = ({duration}) => {
  const frame = useCurrentFrame();
  const {top, bottom, side, vertical, innerH} = useLayout();

  const shown = Math.max(1, Math.min(FILES.length, Math.floor((frame - TAB_START) / TAB_EVERY) + 1));
  const activeIdx = shown - 1;
  const file = FILES[activeIdx];
  const tabStart = TAB_START + activeIdx * TAB_EVERY;
  const progress = ramp(frame, tabStart + 2, tabStart + 2 + STREAM_FRAMES);
  const chars = Math.round(progress * file.total);

  // Line the stream is on, and how far into it.
  let cur = 0;
  while (cur + 1 < file.lines.length && file.starts[cur + 1] <= chars) cur++;
  const curChars = Math.min(file.lines[cur].length, chars - file.starts[cur]);
  const done = chars >= file.total;

  const codeSize = vertical ? 28 : 26;
  const lineH = Math.round(codeSize * 1.6);
  const headH = 84;
  const tabsH = 66;
  const codeH = innerH - headH - tabsH;
  const codePad = 22;
  const linePos = cur + (file.lines[cur].length ? curChars / file.lines[cur].length : 1);
  const scroll = Math.max(0, (linePos + 0.6) * lineH + codePad * 2 - codeH);
  const gutter = String(file.from + file.lines.length).length;
  const dotPulse = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin((frame / 36) * Math.PI * 2));

  return (
    <AbsoluteFill style={{opacity: sceneOpacity(frame, duration, 8, 10), padding: `${top}px ${side}px ${bottom}px`}}>
      <style>{HLJS_CSS}</style>
      <div
        style={{
          height: innerH,
          display: 'flex',
          flexDirection: 'column',
          borderRadius: 28,
          border: `2px solid ${C.border}`,
          background: C.surface,
          overflow: 'hidden',
          boxShadow: '0 20px 60px rgba(0,0,0,0.45)',
        }}
      >
        {/* .chat-files-head + .chat-status */}
        <div
          style={{
            height: headH,
            flexShrink: 0,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '0 28px',
            borderBottom: `2px solid ${C.borderSoft}`,
            fontFamily: F.sans,
            fontSize: vertical ? 30 : 28,
          }}
        >
          <div style={{display: 'flex', alignItems: 'center', gap: 16, color: '#f3f4f6', fontWeight: 600}}>
            <span style={{width: 16, height: 16, borderRadius: 99, background: C.accent, opacity: dotPulse}} />
            Building your script…
          </div>
          <div style={{color: C.muted, fontSize: vertical ? 26 : 24}}>
            Writing <span style={{fontFamily: F.mono, color: C.textSoft}}>{file.name}</span>
          </div>
        </div>

        {/* .chat-files-tabs */}
        <div style={{height: tabsH, flexShrink: 0, display: 'flex', alignItems: 'flex-end', gap: 4, padding: '0 14px'}}>
          {FILES.slice(0, shown).map((f, i) => {
            const appear = ramp(frame, TAB_START + i * TAB_EVERY, TAB_START + i * TAB_EVERY + 8);
            const active = i === activeIdx;
            return (
              <div
                key={f.name}
                style={{
                  opacity: appear,
                  transform: `translateY(${(1 - appear) * 10}px)`,
                  padding: vertical ? '12px 14px' : '12px 16px',
                  borderRadius: '14px 14px 0 0',
                  fontFamily: F.mono,
                  fontSize: 22,
                  whiteSpace: 'nowrap',
                  color: active ? C.tabActive : C.muted,
                  background: active ? C.codeBg : 'transparent',
                }}
              >
                {f.name}
              </div>
            );
          })}
        </div>

        {/* .chat-code pre */}
        <div style={{position: 'relative', flex: 1, overflow: 'hidden', background: C.codeBg}}>
          <div
            className="hl"
            style={{
              position: 'absolute',
              left: 0,
              right: 0,
              top: 0,
              padding: codePad,
              transform: `translateY(${-scroll}px)`,
              fontFamily: F.mono,
              fontSize: codeSize,
              fontVariantLigatures: 'none',
              lineHeight: `${lineH}px`,
            }}
          >
            {file.html.slice(0, cur + 1).map((html, i) => {
              const partial = i === cur && !done;
              return (
                <div key={i} style={{display: 'flex', whiteSpace: 'pre', height: lineH}}>
                  <span style={{width: `${gutter + 1.5}ch`, flexShrink: 0, color: '#4b5563', textAlign: 'right', paddingRight: '1.2ch'}}>
                    {file.from + i}
                  </span>
                  <span style={{overflow: 'hidden', maxWidth: partial ? `${curChars}ch` : undefined}} dangerouslySetInnerHTML={{__html: html || ' '}} />
                  {partial && (
                    <span style={{display: 'inline-block', width: '0.6ch', height: lineH * 0.7, alignSelf: 'center', background: C.accent, flexShrink: 0}} />
                  )}
                </div>
              );
            })}
          </div>
          {/* Lines scrolling up under the tabs fade out instead of cutting hard. */}
          <div style={{position: 'absolute', top: 0, left: 0, right: 0, height: 44, background: `linear-gradient(to bottom, ${C.codeBg}, transparent)`}} />
          {/* Long lines run off the edge like in any editor; fade them out. */}
          <div style={{position: 'absolute', top: 0, bottom: 0, right: 0, width: 90, background: `linear-gradient(to right, transparent, ${C.codeBg})`}} />
        </div>
      </div>
    </AbsoluteFill>
  );
};

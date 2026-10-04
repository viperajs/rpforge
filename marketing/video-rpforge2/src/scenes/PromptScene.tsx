import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {ramp, rise, sceneOpacity} from '../anim';
import {useLayout} from '../layout';
import {C, F} from '../theme';

// Matches generated/rpf_bankheist: its README title is the start of this
// request, and its config.lua holds the thermite item and CopsRequired = 4.
export const PROMPT =
  'A Pacific Standard bank heist for QBCore. Players need a thermite item and at least 4 police online.';

const TYPE_START = 16;
const CHARS_PER_FRAME = 1.2;
const typedAt = (frame: number) =>
  Math.max(0, Math.min(PROMPT.length, Math.floor((frame - TYPE_START) * CHARS_PER_FRAME)));
const TYPE_END = TYPE_START + Math.ceil(PROMPT.length / CHARS_PER_FRAME);
const SEND_AT = TYPE_END + 6;

const Select: React.FC<{label: string; value: string; size: number}> = ({label, value, size}) => (
  <div style={{display: 'flex', alignItems: 'center', gap: 12, fontSize: size, color: C.dim}}>
    {label}
    <div
      style={{
        padding: '8px 14px',
        borderRadius: 12,
        border: `1px solid ${C.border}`,
        background: C.select,
        color: '#e5e7eb',
        whiteSpace: 'nowrap',
      }}
    >
      {value} <span style={{color: C.dim, marginLeft: 6}}>▾</span>
    </div>
  </div>
);

// 60–180: the request typed into a box styled like .chat-composer.
export const PromptScene: React.FC<{duration: number}> = ({duration}) => {
  const frame = useCurrentFrame();
  const {top, bottom, side, vertical} = useLayout();
  const typed = PROMPT.slice(0, typedAt(frame));
  const typing = frame < TYPE_END;
  const caretOn = typing || Math.floor(frame / 15) % 2 === 0;
  const press = ramp(frame, SEND_AT, SEND_AT + 6);
  const focus = ramp(frame, 6, 14);
  const barSize = vertical ? 30 : 28;

  return (
    <AbsoluteFill
      style={{
        opacity: sceneOpacity(frame, duration),
        padding: `${top}px ${side}px ${bottom}px`,
        justifyContent: 'center',
      }}
    >
      <div
        style={{
          ...rise(frame, 0, 16, 20),
          fontFamily: F.display,
          fontWeight: 700,
          fontSize: vertical ? 76 : 68,
          lineHeight: 1.1,
          color: C.text,
          marginBottom: vertical ? 56 : 44,
        }}
      >
        Describe the script.
      </div>
      <div
        style={{
          ...rise(frame, 4, 16, 20),
          padding: '26px 28px 22px',
          borderRadius: 32,
          border: `2px solid ${focus > 0 ? `rgba(249,115,22,${0.12 + 0.33 * focus})` : 'rgba(255,255,255,0.1)'}`,
          background: C.composer,
          boxShadow: '0 20px 60px rgba(0,0,0,0.45)',
        }}
      >
        <div
          style={{
            minHeight: vertical ? 272 : 220,
            fontFamily: F.sans,
            fontSize: vertical ? 46 : 42,
            lineHeight: 1.45,
            color: '#f3f4f6',
          }}
        >
          {typed.length === 0 && (
            <span style={{color: C.dim}}>Describe your script or ask for a change…</span>
          )}
          {typed}
          <span
            style={{
              display: 'inline-block',
              width: 3,
              height: '1.1em',
              marginLeft: 3,
              verticalAlign: '-0.18em',
              background: C.accent,
              opacity: caretOn && typed.length > 0 ? 1 : 0,
            }}
          />
        </div>
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 18,
            marginTop: 18,
            fontFamily: F.sans,
          }}
        >
          <div style={{display: 'flex', flexWrap: 'wrap', gap: 22}}>
            <Select label="Framework" value="QBCore" size={barSize} />
            <Select label="Model" value="RPForge 2.0 · 8 credits" size={barSize} />
          </div>
          <div
            style={{
              marginLeft: 'auto',
              padding: '14px 34px',
              borderRadius: 16,
              fontFamily: F.display,
              fontWeight: 700,
              fontSize: barSize + 2,
              color: '#fff',
              background: `linear-gradient(135deg, ${C.accent}, ${C.accentDark})`,
              opacity: typed.length === PROMPT.length ? 1 : 0.5,
              transform: `scale(${1 - 0.05 * Math.sin(press * Math.PI)})`,
              boxShadow: `0 8px 28px rgba(249,115,22,${0.15 + 0.25 * press})`,
            }}
          >
            Send
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {ramp, rise, sceneOpacity} from '../anim';
import {useLayout} from '../layout';
import {C, F} from '../theme';

// Every line is a check backend/script_validator.py and ai_generator.py run on
// a ScriptForge build today. Nothing aspirational: no Lua compiler runs, so
// none is claimed.
export const CHECKS = [
  "fxmanifest declares game 'gta5'",   // validate_script_files #1
  'Every manifest file is present',      // find_missing_manifest_files
  'No file cut off mid-write',           // find_incomplete_files
  'Money and item removals checked',     // find_unchecked_remove_then_add / atomic decrements
  'Auto-fix retry if a check fails',     // ai_generator._complete_validated: one correction retry
];

const FIRST_TICK = 14;
const TICK_EVERY = 20;

const Tick: React.FC<{p: number; size: number}> = ({p, size}) => (
  <div
    style={{
      width: size,
      height: size,
      flexShrink: 0,
      borderRadius: size / 2,
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      border: `3px solid ${p > 0 ? C.accent : 'rgba(255,255,255,0.18)'}`,
      background: `rgba(249,115,22,${0.16 * p})`,
    }}
  >
    <svg width={size * 0.56} height={size * 0.56} viewBox="0 0 24 24" fill="none">
      <path
        d="M4 12.5l5 5L20 6.5"
        stroke={C.accent}
        strokeWidth={3.2}
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeDasharray={24}
        strokeDashoffset={24 * (1 - p)}
      />
    </svg>
  </div>
);

// 330–450: one item ticks every 20 frames.
export const ChecksScene: React.FC<{duration: number}> = ({duration}) => {
  const frame = useCurrentFrame();
  const {top, bottom, side, vertical} = useLayout();
  const size = vertical ? 72 : 62;
  return (
    <AbsoluteFill
      style={{opacity: sceneOpacity(frame, duration, 10, 8), padding: `${top}px ${side}px ${bottom}px`, justifyContent: 'center'}}
    >
      <div
        style={{
          ...rise(frame, 0, 16, 20),
          fontFamily: F.display,
          fontWeight: 700,
          fontSize: vertical ? 76 : 66,
          lineHeight: 1.1,
          color: C.text,
          marginBottom: vertical ? 64 : 48,
        }}
      >
        Checked on every build
      </div>
      <div style={{display: 'flex', flexDirection: 'column', gap: vertical ? 40 : 30}}>
        {CHECKS.map((label, i) => {
          const tickAt = FIRST_TICK + i * TICK_EVERY;
          const p = ramp(frame, tickAt, tickAt + 8);
          return (
            <div key={label} style={{...rise(frame, tickAt - 14, 12, 14), display: 'flex', alignItems: 'center', gap: 30}}>
              <Tick p={p} size={size} />
              <div
                style={{
                  fontFamily: F.sans,
                  fontWeight: 500,
                  fontSize: vertical ? 46 : 42,
                  lineHeight: 1.25,
                  color: p > 0.5 ? C.text : C.muted,
                }}
              >
                {label}
              </div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

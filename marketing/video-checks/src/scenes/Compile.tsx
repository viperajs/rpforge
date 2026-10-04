import {useCurrentFrame} from 'remotion';
import {popIn, ramp, rise} from '../fx';
import {Shell} from '../Stage';
import {C, F} from '../theme';
import {at, EV} from '../time';
import {Headline, Kicker} from '../ui/bits';
import {Icon} from '../ui/Icon';
import type {SceneProps} from './types';

// The files of generated/rpf_bankheist: lua_lint compiles every .lua file,
// fxmanifest.lua included.
const FILES = ['fxmanifest.lua', 'config.lua', 'client.lua', 'server.lua'];
const SYNTAX = ['`hash`', '+=', '?.'];

const Spinner: React.FC<{f: number}> = ({f}) => (
  <svg width={40} height={40} viewBox="0 0 40 40" style={{transform: `rotate(${f * 24}deg)`}}>
    <circle cx="20" cy="20" r="16" fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth="4" />
    <path d="M20 4a16 16 0 0 1 16 16" fill="none" stroke={C.accent} strokeWidth="4" strokeLinecap="round" />
  </svg>
);

// Beats 8-11: each file compiles on an off-beat, then the CfxLua syntax chips.
export const Compile: React.FC<SceneProps> = (p) => {
  const f = useCurrentFrame();
  return (
    <Shell {...p}>
      <Kicker style={rise(f, 0)}>01 · Compile check</Kicker>
      <Headline size={80} style={{...rise(f, 2), marginTop: 14}}>Real Lua 5.4 compiler</Headline>
      <div style={{...rise(f, 4), marginTop: 34, padding: '26px 30px', borderRadius: 26, border: `2px solid ${C.border}`,
        background: C.surface, boxShadow: '0 24px 70px rgba(0,0,0,0.5)'}}>
        {FILES.map((name, i) => {
          const t = at('compile', EV.compileTicks[i]);
          const ok = f >= t;
          return (
            <div key={name} style={{display: 'flex', alignItems: 'center', gap: 22, height: 64}}>
              <div style={{width: 40, height: 40, position: 'relative'}}>
                {ok ? (
                  <div style={{...popIn(f, t), width: 40, height: 40, borderRadius: 20, background: 'rgba(16,185,129,0.16)',
                    border: '2px solid rgba(16,185,129,0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
                    <Icon name="check" size={26} color={C.green} stroke={2.6} />
                  </div>
                ) : <Spinner f={f} />}
              </div>
              <span style={{fontFamily: F.mono, fontSize: 34, color: ok ? C.text : C.muted}}>{name}</span>
              <span style={{marginLeft: 'auto', fontFamily: F.sans, fontWeight: 600, fontSize: 26, color: ok ? C.green : C.dim,
                opacity: ok ? ramp(f, t, t + 4) : 1}}>
                {ok ? 'compiles' : 'checking…'}
              </span>
            </div>
          );
        })}
        <div style={{display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 14, marginTop: 18, paddingTop: 22,
          borderTop: `2px solid ${C.borderSoft}`}}>
          <span style={{...rise(f, at('compile', EV.compileChips[0]) - 2, 8, 10), fontFamily: F.sans, fontSize: 26, color: C.muted, marginRight: 4}}>
            FiveM syntax handled
          </span>
          {SYNTAX.map((s, i) => (
            <span key={s} style={{...popIn(f, at('compile', EV.compileChips[i])), padding: '6px 18px', borderRadius: 12,
              background: 'rgba(249,115,22,0.12)', border: '2px solid rgba(249,115,22,0.35)', fontFamily: F.mono, fontSize: 28, color: '#fdba74'}}>
              {s}
            </span>
          ))}
        </div>
      </div>
    </Shell>
  );
};

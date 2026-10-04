import {useCurrentFrame} from 'remotion';
import {ramp, whip} from '../fx';
import {Shell} from '../Stage';
import {C, F} from '../theme';
import {at, EV} from '../time';
import {Icon, type IconName} from '../ui/Icon';
import type {SceneProps} from './types';

const ROWS: Array<[IconName, string]> = [
  ['code', 'Lua compile check'],
  ['shield', '18 security rules'],
  ['files', 'Manifest + framework checks'],
];

// Beats 4-7 (the drop): the three checks land one per beat, then each icon
// turns into a green tick.
export const Pillars: React.FC<SceneProps> = (p) => {
  const f = useCurrentFrame();
  const done = at('pillars', 7);
  return (
    <Shell {...p}>
      <div style={{display: 'flex', flexDirection: 'column', gap: 40}}>
        {ROWS.map(([icon, label], i) => {
          const g = ramp(f, done + i * 3, done + i * 3 + 6);
          return (
            <div key={label} style={{...whip(f, at('pillars', EV.pillars[i]), 200), display: 'flex', alignItems: 'center', gap: 30}}>
              <div style={{position: 'relative', width: 108, height: 108, flexShrink: 0, borderRadius: 28,
                background: `rgba(${g > 0.5 ? '16,185,129' : '249,115,22'},${0.12 + 0.02 * g})`,
                border: `2px solid ${g > 0.5 ? 'rgba(16,185,129,0.45)' : 'rgba(249,115,22,0.42)'}`,
                display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
                <Icon name={icon} size={56} color={C.accent} style={{position: 'absolute', opacity: 1 - g, transform: `scale(${1 - 0.4 * g})`}} />
                <Icon name="check" size={60} color={C.green} stroke={2.4} style={{position: 'absolute', opacity: g, transform: `scale(${0.5 + 0.5 * g})`}} />
              </div>
              <div style={{fontFamily: F.display, fontWeight: 700, fontSize: 56, lineHeight: 1.1, color: C.text, whiteSpace: 'nowrap'}}>
                {label}
              </div>
            </div>
          );
        })}
      </div>
    </Shell>
  );
};

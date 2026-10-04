import {useCurrentFrame} from 'remotion';
import data from '../data.json';
import {ramp, rise, slam} from '../fx';
import {Shell} from '../Stage';
import {C, F, type Sev} from '../theme';
import {at, EV} from '../time';
import {Headline, Kicker} from '../ui/bits';
import {ChecksPanel, FindingRow, type Finding} from '../ui/ChecksPanel';
import {Icon} from '../ui/Icon';
import type {SceneProps} from './types';

// Beats 24-27 (breakdown): the real first draft of a benchmark build — one high
// finding — goes back to the model for the single correction retry.
const first = data.retry.first;

export const Send: React.FC<SceneProps> = (p) => {
  const f = useCurrentFrame();
  const back = at('send', EV.sendBack);
  const fixing = at('send', EV.fixing);
  const tilt = ramp(f, back, back + 10);
  const progress = ramp(f, fixing, p.dur - 2);
  return (
    <Shell {...p}>
      <Kicker style={rise(f, 0)}>03 · Auto-fix</Kicker>
      <Headline size={78} style={{...slam(f, 0), marginTop: 12}}>Critical or high?</Headline>
      <div style={{...rise(f, back, 10, 14), marginTop: 16, fontFamily: F.sans, fontWeight: 500, fontSize: 38, lineHeight: 1.3, color: C.textSoft}}>
        It goes back to the model for one automatic fix.
      </div>
      <div style={{...rise(f, 3), marginTop: 30, perspective: 1400}}>
        <div style={{fontFamily: F.sans, fontWeight: 600, fontSize: 22, letterSpacing: '0.12em', color: C.dim, marginBottom: 12}}>FIRST DRAFT</div>
        <div style={{transformOrigin: '50% 0%', transform: `rotateX(${10 * tilt}deg) scale(${1 - 0.04 * tilt})`, opacity: 1 - 0.25 * tilt}}>
          <ChecksPanel counts={first.counts as Record<Sev, number>} toggle="Hide">
            <FindingRow f={first.findings[0] as Finding} />
          </ChecksPanel>
        </div>
      </div>
      <div style={{...rise(f, back, 8, 10), display: 'flex', alignItems: 'center', gap: 18, marginTop: 26}}>
        <Icon name="history" size={40} color={C.accent} style={{transform: `rotate(${-f * 14}deg)`}} />
        <span style={{fontFamily: F.sans, fontWeight: 600, fontSize: 30, color: C.text, minWidth: 210}}>
          {f < fixing ? 'Sending back…' : 'Fixing…'}
        </span>
        <div style={{flex: 1, height: 10, borderRadius: 99, background: 'rgba(255,255,255,0.08)', overflow: 'hidden'}}>
          <div style={{width: `${progress * 100}%`, height: '100%', borderRadius: 99, background: `linear-gradient(90deg, ${C.accent}, ${C.accent2})`}} />
        </div>
      </div>
    </Shell>
  );
};

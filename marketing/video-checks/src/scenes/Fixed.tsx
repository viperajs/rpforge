import {useCurrentFrame} from 'remotion';
import data from '../data.json';
import {rise, slam} from '../fx';
import {Shell} from '../Stage';
import {C, F, type Sev} from '../theme';
import {at, EV} from '../time';
import {Headline, Kicker} from '../ui/bits';
import {ChecksPanel, StageRow} from '../ui/ChecksPanel';
import type {SceneProps} from './types';

// Beats 28-31 (second drop): the same build as delivered — every stage passed —
// with the panel's own retry note (verify.retried in the site's i18n).
const final = data.retry.final;
const firstFindings = Object.values(data.retry.first.counts).reduce((a, b) => a + b, 0);
const firstWorst = (['critical', 'high', 'medium', 'low'] as const).find((s) => data.retry.first.counts[s] > 0);

export const Fixed: React.FC<SceneProps> = (p) => {
  const f = useCurrentFrame();
  return (
    <Shell {...p}>
      <Kicker style={rise(f, 0)}>03 · Auto-fix</Kicker>
      <Headline size={80} style={{...slam(f, 0), marginTop: 12}}>Fixed before delivery.</Headline>
      <div style={{...rise(f, 3), marginTop: 30}}>
        <div style={{fontFamily: F.sans, fontWeight: 600, fontSize: 22, letterSpacing: '0.12em', color: C.green, marginBottom: 12}}>DELIVERED</div>
        <ChecksPanel counts={final.counts as Record<Sev, number>} toggle="Hide"
          style={{boxShadow: `0 24px 70px rgba(0,0,0,0.5), 0 0 ${70 * Math.exp(-f / 14) + 18}px rgba(16,185,129,${0.55 * Math.exp(-f / 14) + 0.12})`,
            borderColor: `rgba(16,185,129,${0.2 + 0.4 * Math.exp(-f / 14)})`}}>
          {final.stages.map((s, i) => <StageRow key={s.id} status={s.status} label={s.label} style={rise(f, 4 + i * 2, 8, 10)} />)}
          <div style={{fontSize: 22, color: C.dim, marginTop: 4}}>The first draft was sent back once for automatic correction.</div>
        </ChecksPanel>
      </div>
      <div style={{...rise(f, at('fixed', EV.fixedSub), 8, 14), marginTop: 28, fontFamily: F.display, fontWeight: 700, fontSize: 46, color: C.text}}>
        No extra cost. No second charge.
      </div>
      <div style={{...rise(f, at('fixed', EV.fixedNote), 8, 10), marginTop: 12, fontFamily: F.sans, fontSize: 24, color: C.dim}}>
        Real run: first draft had {firstFindings} {firstWorst} finding{firstFindings === 1 ? '' : 's'}, delivered with none.
      </div>
    </Shell>
  );
};

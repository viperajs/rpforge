import {useCurrentFrame} from 'remotion';
import data from '../data.json';
import {popIn, rise} from '../fx';
import {Shell} from '../Stage';
import {C, F, type Sev} from '../theme';
import {at, EV} from '../time';
import {Headline, Kicker} from '../ui/bits';
import {ChecksPanel, FindingRow, StageRow, type Finding} from '../ui/ChecksPanel';
import {Icon, type IconName} from '../ui/Icon';
import type {SceneProps} from './types';

// Beats 32-35: the real report on generated/rpf_bankheist, then where it shows up.
const report = data.report;
const PLACES: Array<[IconName, string]> = [
  ['code', 'In the chat'],
  ['history', 'Dashboard history'],
  ['files', 'README in your download'],
];

export const Report: React.FC<SceneProps> = (p) => {
  const f = useCurrentFrame();
  return (
    <Shell {...p}>
      <Kicker style={rise(f, 0)}>04 · Your report</Kicker>
      <Headline size={72} style={{...rise(f, 2), marginTop: 12}}>Every result, by severity</Headline>
      <div style={{...rise(f, 4), marginTop: 28}}>
        <ChecksPanel counts={report.counts as Record<Sev, number>} toggle="Hide">
          {report.stages.map((s, i) => <StageRow key={s.id} status={s.status} label={s.label} style={rise(f, 5 + i * 2, 8, 10)} />)}
          {report.findings.slice(0, 1).map((fd) => <FindingRow key={fd.rule} f={fd as Finding} style={rise(f, 12, 8, 10)} />)}
        </ChecksPanel>
      </div>
      <div style={{display: 'flex', flexWrap: 'wrap', gap: 14, marginTop: 26}}>
        {PLACES.map(([icon, label], i) => (
          <span key={label} style={{...popIn(f, at('report', EV.reportPlaces[i])), display: 'inline-flex', alignItems: 'center', gap: 12,
            padding: '12px 24px', borderRadius: 999, border: '2px solid rgba(255,255,255,0.12)', background: C.surface2,
            fontFamily: F.sans, fontWeight: 600, fontSize: 28, color: C.text}}>
            <Icon name={icon} size={30} color={C.accent} />
            {label}
          </span>
        ))}
      </div>
    </Shell>
  );
};

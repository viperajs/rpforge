import {AbsoluteFill, Easing, useCurrentFrame} from 'remotion';
import data from '../data.json';
import {ramp, rise, shake, slam} from '../fx';
import {useLayout} from '../layout';
import {Shell} from '../Stage';
import type {Sev} from '../theme';
import {at, EV} from '../time';
import {Headline, Kicker} from '../ui/bits';
import {ChecksPanel, FindingRow, type Finding} from '../ui/ChecksPanel';
import {CodeCard} from '../ui/CodeCard';
import type {SceneProps} from './types';

// Beats 12-15: the client-trusted-value fixture (backend/tests/fixtures/
// security/...) and the finding the real scanner reports on it.
const code = data.scan.code;
const finding = data.scan.finding as Finding;
const argLine = code.from + code.lines.findIndex((l) => l.includes('function('));
const payLine = finding.line;
const argCol = code.lines[argLine - code.from].lastIndexOf('price');
const payCol = code.lines[payLine - code.from].indexOf('price');

export const Scan: React.FC<SceneProps> = (p) => {
  const f = useCurrentFrame();
  const {innerW} = useLayout();
  const size = 24;
  const cols = Math.floor((innerW - 4) / (size * 0.6)) - 8;
  const hit = at('scan', EV.scanFinding);
  const red = f >= hit ? Math.exp(-(f - hit) / 7) : 0;
  return (
    <>
      <Shell {...p} transform={shake(f, hit, 14, 12)}>
        <Kicker style={rise(f, 0)}>02 · Security scan</Kicker>
        <Headline size={72} style={{...rise(f, 2), marginTop: 12}}>Client picks the price?</Headline>
        <div style={{position: 'relative', marginTop: 28}}>
        <CodeCard
          file={code.file} tag="example" from={code.from} lines={code.lines} cols={cols} size={size} frame={f}
          style={rise(f, 4)}
          marks={[
            {line: argLine, col: argCol, len: 5, tone: 'orange', at: at('scan', EV.scanSource), note: 'sent by the client'},
            {line: payLine, col: payCol, len: 5, tone: 'red', at: at('scan', EV.scanFlag)},
          ]}
          flag={{line: payLine, at: at('scan', EV.scanFlag)}}
        />
        {(() => {
          // Scanner beam: sweeps the code top to bottom before the flag lands.
          const a = at('scan', EV.scanSource) - 3, b = at('scan', EV.scanFlag);
          if (f < a || f > b + 2) return null;
          const t = ramp(f, a, b, Easing.inOut(Easing.quad));
          return (
            <div style={{position: 'absolute', left: 0, right: 0, top: 0, bottom: 0, overflow: 'hidden', borderRadius: 24, pointerEvents: 'none',
              opacity: f > b ? 1 - (f - b) / 2 : 1}}>
              <div style={{position: 'absolute', left: 0, right: 0, top: `${t * 100}%`, height: 140, transform: 'translateY(-100%)',
                background: 'linear-gradient(180deg, transparent, rgba(249,115,22,0.18))'}} />
              <div style={{position: 'absolute', left: 0, right: 0, top: `${t * 100}%`, height: 4, background: '#fdba74',
                boxShadow: '0 0 18px 6px rgba(249,115,22,0.75)'}} />
            </div>
          );
        })()}
        </div>
        <div style={{...slam(f, hit), marginTop: 22, opacity: ramp(f, hit, hit + 2)}}>
          <ChecksPanel counts={data.scan.counts as Record<Sev, number>} toggle="Hide">
            <FindingRow f={finding} />
          </ChecksPanel>
        </div>
      </Shell>
      {red > 0.01 && <AbsoluteFill style={{background: 'radial-gradient(ellipse at center, transparent 45%, rgba(239,68,68,0.5) 100%)', opacity: red}} />}
    </>
  );
};
